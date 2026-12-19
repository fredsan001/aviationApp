"""ATC Trainer radio audio: ElevenLabs TTS + VHF radio chain + ambient traffic clips.

Chain (trainer only, classic simulator untouched): deep, fast, steady TTS voice (per-facility /
per-aircraft voices) -> hard transmitter saturation -> narrow VHF band-pass (~380-2450 Hz) ->
low-rate codec grit -> carrier flutter -> crackle -> receiver hiss -> squelch bursts at key-up/release.
"""
import base64
import hashlib
import logging
import os
import subprocess
import tempfile
import wave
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
}
# Controllers: one voice per facility (stable hash), so every position sounds like a different person
CONTROLLERS = {
    "ground": ["TxGEqnHWrfWFTfGW9XjX", "nPczCjzI2devNBz1zQrb", "cjVigY5qzO86Huf0OWal", "XrExE9yKIg1WjnnlVkGX"],  # Josh, Brian, Eric, Matilda
    "tower": ["pNInz6obpgDQGcFmaJgB", "pqHfZKP75CvOlQylNhV4", "iP95p4xoKVk53GoZ742B", "XrExE9yKIg1WjnnlVkGX"],    # Adam, Bill, Chris, Matilda
    "approach": ["onwK4e9ZLuTAKqWW03F9", "nPczCjzI2devNBz1zQrb", "cjVigY5qzO86Huf0OWal", "bIHbv24MWmeRgasZH58o"],  # Daniel, Brian, Eric, Will
}
# Pitch factor applied after TTS (lower = deeper). Default controller 0.86, pilot 0.88
PITCH = {"XrExE9yKIg1WjnnlVkGX": 0.95, "EXAVITQu4vr4xnSDxMaL": 0.95, "nPczCjzI2devNBz1zQrb": 0.93,
         "pqHfZKP75CvOlQylNhV4": 0.92, "bIHbv24MWmeRgasZH58o": 0.90}
MODEL = "eleven_multilingual_v2"
SPEED = {"atc": 1.50, "pilot": 1.45, "atis": 0.95,
         "p1": 1.40, "p2": 1.50, "p3": 1.50, "p4": 1.45, "p5": 1.50,
         "p6": 1.45, "p7": 1.50, "p8": 1.40, "p9": 1.50, "p10": 1.45}
TTS_MAX_SPEED = 1.2  # ElevenLabs limit; the rest is applied with ffmpeg atempo
TTS_STABILITY = 0.85  # steadier, flatter delivery like a real controller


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


def pitch_for(voice_id: str, controller: bool) -> float:
    return PITCH.get(voice_id, 0.86 if controller else 0.88)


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


HISS_DB = -36.0  # receiver hiss; identical inside transmissions and in the gaps of an exchange


def _crush(v: np.ndarray, hz: float) -> np.ndarray:
    step = max(1, int(SR / hz))
    return np.repeat(v[::step], step)[:len(v)]


def radioize(voice: np.ndarray, rng=None, dist_nm: Optional[float] = None, controller: bool = False) -> np.ndarray:
    """One keyed transmission, heavily-compressed VHF: hard saturation, narrow band, low-rate codec grit,
    carrier flutter, crackle, constant hiss under the whole transmission and squelch bursts at key-up/release.
    Far aircraft are weaker, noisier and crackle more; the controller is louder and steadier."""
    rng = rng or np.random.default_rng()
    if len(voice) < SR // 10:
        return voice
    d = 2.0 if dist_nm is None else max(0.0, min(12.0, dist_nm))
    v = voice / (np.max(np.abs(voice)) + 1e-9)
    drive = 4.5 + (0 if controller else 0.3 * d)
    v = np.tanh(v * drive) / np.tanh(drive)                    # transmitter saturation
    v = _bandpass(v, 380, 2450)                                # narrow VHF band
    v = 0.6 * v + 0.4 * _crush(v, 7000)                        # low-rate codec grit
    t = np.arange(len(v)) / SR
    v *= 1 + (0.12 + (0 if controller else 0.01 * d)) * np.sin(2 * np.pi * rng.uniform(5, 9) * t + rng.uniform(0, 6))
    v *= 10 ** ((-10 if controller else -11.5 - 0.5 * d) / 20) / (np.sqrt(np.mean(v ** 2)) + 1e-12)
    if not controller and d > 4:                               # brief fades on weak signals
        for _ in range(int(rng.integers(1, 2 + int(d // 4)))):
            c = int(rng.integers(0, max(1, len(v) - SR // 8)))
            w = int(SR * rng.uniform(0.05, 0.12))
            v[c:c + w] *= np.linspace(1, 0.15, w // 2).tolist() + np.linspace(0.15, 1, w - w // 2).tolist()
    out = np.concatenate([np.zeros(int(SR * 0.10)), v, np.zeros(int(SR * 0.09))])
    for i in rng.integers(0, max(1, len(out) - 40), int(len(out) * (0.8 + (0 if controller else 0.15 * d)) / 1000)):
        out[i:i + int(rng.integers(3, 25))] += rng.uniform(-0.5, 0.5)          # crackle
    sq = _noise(int(SR * 0.06), rng, -9) * np.hanning(int(SR * 0.06))          # squelch 'chhk'
    out[:len(sq)] += sq
    out[-len(sq):] += sq
    out += _noise(len(out), rng, HISS_DB + (0 if controller else 0.9 * d))     # receiver hiss
    return np.tanh(out * 1.4) / np.tanh(1.4)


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
            vid = voice_for_facility(facility) if who == "atc" else VOICES.get(voice, VOICES["p1"])
            sp = SPEED.get(key, 1.0)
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
        mp3 = _cached(f"v6|{db}|{int(cross)}|" + voice + "|" + facility + "|" + "||".join(f"{w}:{t}" for w, t in lines), build)
        if not mp3:
            return None, 0
        return base64.b64encode(mp3).decode(), int(len(_decode(mp3)) / SR * 1000)
    except Exception as e:
        logger.error(f"ATC exchange audio failed: {e}")
        return None, 0


def estimate_ms(lines: List[Tuple[str, str]]) -> int:
    words = sum(len(t.split()) for _, t in lines)
    return int(words / 3.0 * 1000) + 800 * len(lines)
