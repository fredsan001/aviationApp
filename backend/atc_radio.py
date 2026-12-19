"""ATC Trainer radio audio: ElevenLabs TTS + VHF radio chain + ambient traffic clips.

Chain (trainer only, classic simulator untouched): natural TTS voice (per-facility / per-aircraft
voices, ~1.5x) -> soft transmitter saturation -> EQ matched to a reference radio recording ->
light codec grit -> carrier flutter -> crackle -> receiver hiss -> squelch bursts at key-up/release.
"""
import base64
import hashlib
import logging
import os
import random
import re
import subprocess
import tempfile
import wave
from datetime import datetime
from typing import List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:  # noqa
    FFMPEG = "ffmpeg"

SR = 22050
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atc_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

VOICES = {
    "ground": "TxGEqnHWrfWFTfGW9XjX",    # Josh
    "tower": "pNInz6obpgDQGcFmaJgB",     # Adam
    "approach": "onwK4e9ZLuTAKqWW03F9",  # Daniel
    "atis": "21m00Tcm4TlvDq8ikWAM",      # Rachel
    "p1": "ErXwobaYiN019PkySvjV",        # Antoni
    "p2": "VR6AewLTigWG4xSOukaG",        # Arnold
    "p3": "yoZ06aMxZJJ28mfd3POQ",        # Sam
    "p4": "TX3LPaxmHKxFdv7VOQHJ",        # Liam
    "p5": "pqHfZKP75CvOlQylNhV4",        # Bill
    "p6": "CwhRBWXzGAHq8TQ4Fs17",        # Roger
    "p7": "bIHbv24MWmeRgasZH58o",        # Will
    "p8": "N2lVS1w4EtoT3dr4eOWO",        # Callum
    "p9": "iP95p4xoKVk53GoZ742B",        # Chris
    "p10": "EXAVITQu4vr4xnSDxMaL",       # Sarah (female pilot)
    "p11": "SOYHLrjzK2X1ezoPC6cr",       # Harry
    "p12": "cjVigY5qzO86Huf0OWal",       # Eric
    "p13": "SAz9YHcvj6GT2YYXdXww",       # River
    "p14": "hpp4J3VqNfWAUOO0d1Us",       # Bella (female pilot)
    "p15": "TxGEqnHWrfWFTfGW9XjX",       # Josh
}
# Controllers: one voice per facility (stable hash), so every position sounds like a different person
CONTROLLERS = {
    "ground": ["nPczCjzI2devNBz1zQrb", "cjVigY5qzO86Huf0OWal", "XrExE9yKIg1WjnnlVkGX", "cgSgspJ2msm6clMCkdW9"],    # Brian, Eric, Matilda, Jessica
    "tower": ["nPczCjzI2devNBz1zQrb", "pNInz6obpgDQGcFmaJgB", "iP95p4xoKVk53GoZ742B", "XrExE9yKIg1WjnnlVkGX"],      # Brian, Adam, Chris, Matilda
    "approach": ["nPczCjzI2devNBz1zQrb", "cjVigY5qzO86Huf0OWal", "bIHbv24MWmeRgasZH58o", "cgSgspJ2msm6clMCkdW9"],  # Brian, Eric, Will, Jessica
}
# Optional pitch factor after TTS (1.0 = untouched; shifting the pitch made voices sound artificial)
PITCH = {}
MODEL = "eleven_multilingual_v2"
SPEED = {"atc": 1.55, "pilot": 1.50, "atis": 0.95,
         "p1": 1.50, "p2": 1.50, "p3": 1.50, "p4": 1.50, "p5": 1.50,
         "p6": 1.50, "p7": 1.50, "p8": 1.50, "p9": 1.50, "p10": 1.50,
         "p11": 1.50, "p12": 1.50, "p13": 1.50, "p14": 1.50, "p15": 1.50}
TTS_MAX_SPEED = 1.2  # ElevenLabs limit; the rest is applied with ffmpeg atempo
TTS_STABILITY = 0.5  # natural intonation (higher values sounded flat / robotic)


def eleven_key() -> Optional[str]:
    k = os.getenv("ELEVENLABS_API_KEY", "").strip()
    return k or None


def voice_for_facility(facility: str) -> str:
    f = (facility or "").lower()
    if "atis" in f or "asos" in f or "awos" in f:
        return VOICES["atis"]
    role = "ground" if "ground" in f else "approach" if ("approach" in f or "departure" in f) else "tower"
    pool = CONTROLLERS[role]
    return pool[int(hashlib.sha1(f.encode()).hexdigest(), 16) % len(pool)]


PILOT_KEYS = [f"p{i}" for i in range(1, 16)]


def pilot_voice_id(key: str) -> str:
    """Voice of an aircraft. The 15 pilot voices are re-shuffled between aircraft each (UTC) day, so the same
    aircraft doesn't always sound like the same person, but it stays consistent through a whole day."""
    if key not in PILOT_KEYS:
        return VOICES.get(key, VOICES["p1"])
    order = PILOT_KEYS[:]
    random.Random(datetime.utcnow().date().toordinal()).shuffle(order)
    return VOICES[order[PILOT_KEYS.index(key)]]


def pitch_for(voice_id: str, controller: bool) -> float:
    return PITCH.get(voice_id, 1.0)


# ---------------------------------------------------------------- codec
def _decode(mp3: bytes, tempo: float = 1.0, pitch: float = 1.0) -> np.ndarray:
    """mp3 -> float mono @SR. tempo = speed-up on top of TTS; pitch < 1 lowers the voice (ElevenLabs mp3 is 44.1 kHz)."""
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3)
        src = f.name
    dst = src + ".wav"
    try:
        tt = tempo / pitch if abs(pitch - 1) > 0.001 else tempo
        steps = []
        while tt > 1.95:
            steps.append("atempo=1.95")
            tt /= 1.95
        if abs(tt - 1) > 0.01:
            steps.append(f"atempo={tt:.4f}")
        pre = f"asetrate={int(44100 * pitch)},aresample={SR}" if abs(pitch - 1) > 0.001 else ""
        af = ",".join(x for x in [pre, *steps] if x)
        cmd = [FFMPEG, "-v", "error", "-i", src] + (["-filter:a", af] if af else []) + ["-ac", "1", "-ar", str(SR), "-acodec", "pcm_s16le", "-y", dst]
        subprocess.run(cmd, check=True, capture_output=True)
        with wave.open(dst, "rb") as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
    finally:
        for p in (src, dst):
            if os.path.exists(p):
                os.remove(p)


def _encode(data: np.ndarray) -> bytes:
    pcm = (np.clip(data, -1, 1) * 32767).astype(np.int16)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        src = f.name
    dst = src + ".mp3"
    try:
        with wave.open(src, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        subprocess.run([FFMPEG, "-v", "error", "-i", src, "-codec:a", "libmp3lame", "-b:a", "64k", "-y", dst],
                       check=True, capture_output=True)
        with open(dst, "rb") as f:
            return f.read()
    finally:
        for p in (src, dst):
            if os.path.exists(p):
                os.remove(p)


# ---------------------------------------------------------------- radio chain
def _bandpass(x: np.ndarray, lo=350.0, hi=2700.0) -> np.ndarray:
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    mask = np.ones_like(freqs)
    mask[freqs < lo] = (freqs[freqs < lo] / lo) ** 4
    mask[freqs > hi] = (hi / np.maximum(freqs[freqs > hi], 1)) ** 6
    # slight mid presence peak (~1.2 kHz) like a cheap speaker/headset
    mask *= 1 + 0.6 * np.exp(-((freqs - 1200) / 500) ** 2)
    return np.fft.irfft(spec * mask, n=len(x))


def _noise(n, rng, level_db):
    z = _bandpass(rng.standard_normal(n), 250, 3500)
    z /= np.sqrt(np.mean(z ** 2)) + 1e-12
    return z * 10 ** (level_db / 20)


def _click(rng, level_db=-6.0) -> np.ndarray:
    n = int(SR * 0.012)
    c = np.zeros(n)
    c[:int(SR * 0.002)] = 1.0
    c = _bandpass(c + 0.3 * rng.standard_normal(n), 300, 3500)
    c /= np.max(np.abs(c)) + 1e-9
    return c * 10 ** (level_db / 20)


def radioize_atis(voice: np.ndarray, rng=None, dist_nm: Optional[float] = None, controller: bool = False) -> np.ndarray:
    """(ATIS only, gentler) One keyed transmission, LiveATC-like: squelch 'chhk' + muffled narrow VHF voice + hiss.
    Far aircraft are weaker, noisier and drop out briefly; the controller is louder and steadier."""
    rng = rng or np.random.default_rng()
    if len(voice) < SR // 10:
        return voice
    d = 2.0 if dist_nm is None else max(0.0, min(12.0, dist_nm))
    v = voice / (np.max(np.abs(voice)) + 1e-9)
    v = np.tanh(v * 3.0) / np.tanh(3.0)                        # transmitter saturation
    v = _bandpass(v, 320, 2400)                                # muffled narrow band
    t = np.arange(len(v)) / SR
    depth = 0.08 if controller else 0.15 + 0.03 * d
    v *= 1 + depth * np.sin(2 * np.pi * 1.1 * t + rng.uniform(0, 6)) * np.sin(2 * np.pi * 3.1 * t)
    level_db = -11 if controller else -13 - 0.6 * d
    v *= 10 ** (level_db / 20) / (np.sqrt(np.mean(v ** 2)) + 1e-12)
    if not controller and d > 4:                               # brief fades on weak signals
        for _ in range(int(rng.integers(1, 2 + int(d // 4)))):
            c = int(rng.integers(0, max(1, len(v) - SR // 8)))
            w = int(SR * rng.uniform(0.05, 0.12))
            v[c:c + w] *= np.linspace(1, 0.15, w // 2).tolist() + np.linspace(0.15, 1, w - w // 2).tolist()
    pre, post = int(SR * 0.08), int(SR * 0.06)
    out = np.concatenate([np.zeros(pre), v, np.zeros(post)])
    noise_db = (-34 if controller else -31 + 0.9 * d)
    out += _noise(len(out), rng, noise_db)                     # carrier hiss under the voice
    out += 10 ** (-42 / 20) * np.sin(2 * np.pi * 120 * np.arange(len(out)) / SR)
    sq = _noise(int(SR * 0.05), rng, -9) * np.hanning(int(SR * 0.05))   # squelch 'chhk'
    out[:len(sq)] += sq
    out[-len(sq):] += sq
    return np.tanh(out * 1.3) / np.tanh(1.3)


HISS_DB = -38.5  # receiver hiss under every transmission
# Long-term spectrum (dB per 1/3-octave band, 0 = loudest) of the reference radio recording, bands in Hz
_EQ_BANDS = np.array([200, 300, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000], float)
_EQ_TARGET = np.array([-10.8, -9.7, -5.9, 0.0, -0.6, -8.2, -9.8, -7.5, -5.1, -9.7, -10.1, -13.0, -28.1, -31.8])


def _band_levels(x: np.ndarray) -> np.ndarray:
    fl = 2048
    n = len(x) // fl
    if n < 2:
        return _EQ_TARGET.copy()
    fr = x[:n * fl].reshape(n, fl)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    act = db > np.percentile(db, 95) - 25
    p = (np.abs(np.fft.rfft(fr[act] * np.hanning(fl), axis=1)) ** 2).mean(0)
    fq = np.fft.rfftfreq(fl, 1 / SR)
    out = np.array([10 * np.log10(p[(fq >= c / 2 ** (1 / 6)) & (fq < c * 2 ** (1 / 6))].sum() + 1e-12) for c in _EQ_BANDS])
    return out - out.max()


def _eq_to_reference(x: np.ndarray) -> np.ndarray:
    """Shape the voice so its long-term spectrum matches the reference radio (adaptive per voice)."""
    g = np.clip(_EQ_TARGET - _band_levels(x), -14, 12)
    fq = np.fft.rfftfreq(len(x), 1 / SR)
    gi = np.interp(np.log(np.maximum(fq, 1)), np.log(_EQ_BANDS), g)
    gi[fq < 150] -= np.clip((150 - fq[fq < 150]) / 150 * 18, 0, 18)
    gi[fq > 4500] -= np.clip((fq[fq > 4500] - 4500) / 1000 * 10, 0, 30)
    return np.fft.irfft(np.fft.rfft(x) * 10 ** (gi / 20), n=len(x))


def _crush(v: np.ndarray, hz: float) -> np.ndarray:
    step = max(1, int(SR / hz))
    return np.repeat(v[::step], step)[:len(v)]


def radioize(voice: np.ndarray, rng=None, dist_nm: Optional[float] = None, controller: bool = False) -> np.ndarray:
    """One keyed transmission: natural voice + moderate VHF character (soft saturation, reference-matched
    spectrum, light codec grit, flutter, crackle, constant hiss, squelch bursts at key-up/release).
    Far aircraft are weaker and noisier; the controller is louder and steadier."""
    rng = rng or np.random.default_rng()
    if len(voice) < SR // 10:
        return voice
    d = 2.0 if dist_nm is None else max(0.0, min(12.0, dist_nm))
    v = voice / (np.max(np.abs(voice)) + 1e-9)
    drive = 4.0 + (0 if controller else 0.1 * d)
    v = np.tanh(v * drive) / np.tanh(drive)                    # transmitter saturation
    v = _eq_to_reference(v)
    v = 0.78 * v + 0.22 * _crush(v, 7000)                      # light codec grit
    t = np.arange(len(v)) / SR
    v *= 1 + 0.10 * np.sin(2 * np.pi * rng.uniform(5, 9) * t + rng.uniform(0, 6))
    v *= 10 ** ((-10 if controller else -11.5 - 0.5 * d) / 20) / (np.sqrt(np.mean(v ** 2)) + 1e-12)
    if not controller and d > 4:                               # brief fades on weak signals
        for _ in range(int(rng.integers(1, 2 + int(d // 4)))):
            c = int(rng.integers(0, max(1, len(v) - SR // 8)))
            w = int(SR * rng.uniform(0.05, 0.12))
            v[c:c + w] *= np.linspace(1, 0.15, w // 2).tolist() + np.linspace(0.15, 1, w - w // 2).tolist()
    out = np.concatenate([np.zeros(int(SR * 0.10)), v, np.zeros(int(SR * 0.09))])
    for i in rng.integers(0, max(1, len(out) - 40), int(len(out) * (0.7 + (0 if controller else 0.1 * d)) / 1000)):
        out[i:i + int(rng.integers(3, 25))] += rng.uniform(-0.5, 0.5)          # crackle
    sq = _noise(int(SR * 0.06), rng, -10) * np.hanning(int(SR * 0.06))         # squelch 'chhk'
    out[:len(sq)] += sq
    out[-len(sq):] += sq
    out += _noise(len(out), rng, HISS_DB + (0 if controller else 0.9 * d))     # receiver hiss
    out = np.tanh(out * 1.4) / np.tanh(1.4)
    fq = np.fft.rfftfreq(len(out), 1 / SR)
    return np.fft.irfft(np.fft.rfft(out) * np.where(fq > 3600, (3600 / np.maximum(fq, 1)) ** 6, 1), n=len(out))


def heterodyne(rng=None) -> np.ndarray:
    """Two stations keying at once: short squeal + garble."""
    rng = rng or np.random.default_rng()
    n = int(SR * 0.7)
    t = np.arange(n) / SR
    f = 900 + 400 * np.sin(2 * np.pi * 3 * t)
    sq = 0.35 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.hanning(n)
    return np.tanh((sq + _noise(n, rng, -12)) * 1.5)


def static_loop(kind: str) -> bytes:
    """Seamless background loop: station = soft receiver hiss, atis = very light, empty = open-squelch hiss."""
    rng = np.random.default_rng(7)
    n = SR * 6
    lvl = {"station": -36, "atis": -46, "empty": -27}.get(kind, -36)
    z = _noise(n, rng, lvl)
    fade = int(SR * 0.3)
    z[:fade] = z[:fade] * np.linspace(0, 1, fade) + z[-fade:] * np.linspace(1, 0, fade)
    return _encode(z[:-fade])


def bed(seconds: float, rng=None) -> np.ndarray:
    """Receiver hiss between transmissions of one exchange (same level as under the voices, so no audible step)."""
    rng = rng or np.random.default_rng()
    return _noise(int(SR * seconds), rng, HISS_DB)


# ---------------------------------------------------------------- TTS
SPEED_JITTER = 0.15   # each transmission is spoken up to +-15% faster/slower
PAUSE_PROB = 0.5      # chance of an extra pause after a comma
FILLER_PROB = 0.35    # chance of an "uh" in a pilot call (controllers: half)


def humanize(text: str, controller: bool, rng: Optional[random.Random] = None) -> str:
    """Audio-only: extra pauses after some commas and an occasional 'uh'. The displayed text is untouched."""
    rng = rng or random.Random()
    parts = re.split(r"(?<=,)\s+", text.strip())
    if len(parts) > 1:
        out = []
        for i, p in enumerate(parts):
            out.append(p)
            if i < len(parts) - 1 and p.endswith(",") and rng.random() < PAUSE_PROB:
                out.append(f'<break time="{rng.choice([0.15, 0.25, 0.35]):.2f}s" />')
        parts = out
    if len(parts) > 2 and rng.random() < (FILLER_PROB * 0.5 if controller else FILLER_PROB):
        parts.insert(rng.choice([1, 2]), rng.choice(["uh,", "ehh,", "uh,"]))
    return " ".join(parts)


def _jitter(sp: float, rng: random.Random) -> float:
    return sp * (1 + rng.uniform(-SPEED_JITTER, SPEED_JITTER))


def _tts(text: str, voice_id: str, speed: float) -> Optional[bytes]:
    key = eleven_key()
    if not key or not text.strip():
        return None
    from elevenlabs import ElevenLabs, VoiceSettings
    client = ElevenLabs(api_key=key)
    kwargs = dict(stability=TTS_STABILITY, similarity_boost=0.8, style=0.0, use_speaker_boost=True)
    try:
        it = client.text_to_speech.convert(text=text, voice_id=voice_id, model_id=MODEL,
                                           voice_settings=VoiceSettings(speed=min(speed, TTS_MAX_SPEED), **kwargs))
        return b"".join(it)
    except Exception as e:  # speed unsupported -> plain voice
        logger.warning(f"TTS with speed failed ({e}); retrying without speed")
        it = client.text_to_speech.convert(text=text, voice_id=voice_id, model_id=MODEL,
                                           voice_settings=VoiceSettings(**kwargs))
        return b"".join(it)


def _cached(key: str, fn):
    path = os.path.join(CACHE_DIR, hashlib.sha1(key.encode()).hexdigest() + ".mp3")
    if os.path.isfile(path):
        with open(path, "rb") as f:
            return f.read()
    data = fn()
    if data:
        with open(path, "wb") as f:
            f.write(data)
    return data


def speak(text: str, facility: str, role: str = "atc", radio: bool = True) -> Tuple[Optional[str], int]:
    """Single transmission -> (base64 mp3, duration ms)."""
    try:
        vid = VOICES["atis"] if role == "atis" else voice_for_facility(facility)
        sp = SPEED.get(role, 1.0)
        if role != "atis":
            rng_h = random.Random()
            text, sp = humanize(text, True, rng_h), _jitter(sp, rng_h)
        raw = _tts(text, vid, sp)
        if not raw:
            return None, 0
        data = _decode(raw, sp / min(sp, TTS_MAX_SPEED), 1.0 if role == "atis" else pitch_for(vid, True))
        if radio:
            data = radioize_atis(data) if role == "atis" else radioize(data, controller=True)
        if role == "atis":
            data = np.concatenate([data, np.zeros(int(SR * 2.0))])  # silence between ATIS repetitions
        return base64.b64encode(_encode(data)).decode(), int(len(data) / SR * 1000)
    except Exception as e:
        logger.error(f"ATC speak failed: {e}")
        return None, 0


def exchange(lines: List[Tuple[str, str]], facility: str, voice: str = "p1", dist_nm: Optional[float] = None,
             cross: bool = False) -> Tuple[Optional[str], int]:
    """Ambient exchange (several keyed transmissions). Cached on disk by content."""
    def build():
        rng = np.random.default_rng()
        parts = []
        for who, text in lines:
            key = "atc" if who == "atc" else voice
            vid = voice_for_facility(facility) if who == "atc" else pilot_voice_id(voice)
            sp = SPEED.get(key, 1.0)
            rng_h = random.Random()
            text, sp = humanize(text, who == "atc", rng_h), _jitter(sp, rng_h)
            raw = _tts(text, vid, sp)
            if not raw:
                return None
            parts.append(radioize(_decode(raw, sp / min(sp, TTS_MAX_SPEED), pitch_for(vid, who == "atc")), rng, None if who == "atc" else dist_nm, who == "atc"))
            parts.append(np.zeros(int(SR * 0.3)))  # silence between transmissions
        if cross and len(parts) > 2:
            parts.insert(1, heterodyne(rng))
        return _encode(np.concatenate(parts[:-1]))
    try:
        db = "x" if dist_nm is None else str(min(3, int(dist_nm // 3)))
        mp3 = _cached(f"v8|{db}|{int(cross)}|" + voice + "|" + facility + "|" + "||".join(f"{w}:{t}" for w, t in lines) + "|" + pilot_voice_id(voice), build)
        if not mp3:
            return None, 0
        return base64.b64encode(mp3).decode(), int(len(_decode(mp3)) / SR * 1000)
    except Exception as e:
        logger.error(f"ATC exchange audio failed: {e}")
        return None, 0


def estimate_ms(lines: List[Tuple[str, str]]) -> int:
    words = sum(len(t.split()) for _, t in lines)
    return int(words / 3.0 * 1000) + 800 * len(lines)
