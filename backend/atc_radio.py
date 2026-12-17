"""ATC Trainer radio audio: ElevenLabs TTS + VHF radio chain + ambient traffic clips.

Chain (trainer only, classic simulator untouched): transmitter saturation ->
narrow VHF band-pass (~350-2700 Hz) -> carrier flutter -> level -> continuous
static + low hum -> squelch/mic clicks at key-up and key-release.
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
}
MODEL = "eleven_multilingual_v2"
SPEED = {"atc": 1.60, "pilot": 1.30, "atis": 0.95,
         "p1": 1.25, "p2": 1.35, "p3": 1.45, "p4": 1.30, "p5": 1.40}
TTS_MAX_SPEED = 1.2  # ElevenLabs limit; the rest is applied with ffmpeg atempo


def eleven_key() -> Optional[str]:
    k = os.getenv("ELEVENLABS_API_KEY", "").strip()
    return k or None


def voice_for_facility(facility: str) -> str:
    f = (facility or "").lower()
    if "ground" in f:
        return VOICES["ground"]
    if "atis" in f or "asos" in f or "awos" in f:
        return VOICES["atis"]
    if "approach" in f or "departure" in f:
        return VOICES["approach"]
    return VOICES["tower"]


# ---------------------------------------------------------------- codec
def _decode(mp3: bytes, tempo: float = 1.0) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3)
        src = f.name
    dst = src + ".wav"
    try:
        af = ["-filter:a", f"atempo={tempo:.3f}"] if abs(tempo - 1) > 0.01 else []
        subprocess.run([FFMPEG, "-v", "error", "-i", src, *af, "-ac", "1", "-ar", str(SR), "-acodec", "pcm_s16le", "-y", dst],
                       check=True, capture_output=True)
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


def radioize(voice: np.ndarray, rng=None) -> np.ndarray:
    """Return one keyed transmission: click + static + VHF voice + squelch tail."""
    rng = rng or np.random.default_rng()
    if len(voice) < SR // 10:
        return voice
    v = voice / (np.max(np.abs(voice)) + 1e-9)
    v = np.tanh(v * 3.2) / np.tanh(3.2)                       # transmitter saturation
    v = _bandpass(v)                                           # narrow VHF band
    t = np.arange(len(v)) / SR
    v *= 1 + 0.2 * np.sin(2 * np.pi * 1.1 * t + rng.uniform(0, 6)) * np.sin(2 * np.pi * 3.1 * t)
    v *= 10 ** (-12 / 20) / (np.sqrt(np.mean(v ** 2)) + 1e-12)
    pre, post = int(SR * 0.08), int(SR * 0.06)
    out = np.concatenate([np.zeros(pre), v, np.zeros(post)])
    out += _noise(len(out), rng, -12 - 16)                     # static ~16 dB under speech
    out += 10 ** (-40 / 20) * np.sin(2 * np.pi * 120 * np.arange(len(out)) / SR)  # faint hum
    ck = _click(rng)
    out[:len(ck)] += ck
    tail = _noise(int(SR * 0.06), rng, -10) * np.hanning(int(SR * 0.06))
    out[-len(tail):] += tail
    out[-len(ck):] += ck
    return np.tanh(out * 1.2) / np.tanh(1.2)


def bed(seconds: float, rng=None) -> np.ndarray:
    """Quiet receiver hiss between transmissions."""
    rng = rng or np.random.default_rng()
    return _noise(int(SR * seconds), rng, -40)


# ---------------------------------------------------------------- TTS
def _tts(text: str, voice_id: str, speed: float) -> Optional[bytes]:
    key = eleven_key()
    if not key or not text.strip():
        return None
    from elevenlabs import ElevenLabs, VoiceSettings
    client = ElevenLabs(api_key=key)
    kwargs = dict(stability=0.5, similarity_boost=0.8, style=0.0, use_speaker_boost=True)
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
        data = _decode(raw, sp / min(sp, TTS_MAX_SPEED))
        if radio:
            data = radioize(data)
        return base64.b64encode(_encode(data)).decode(), int(len(data) / SR * 1000)
    except Exception as e:
        logger.error(f"ATC speak failed: {e}")
        return None, 0


def exchange(lines: List[Tuple[str, str]], facility: str, voice: str = "p1") -> Tuple[Optional[str], int]:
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
            parts.append(radioize(_decode(raw, sp / min(sp, TTS_MAX_SPEED)), rng))
            parts.append(bed(0.35, rng))
        return _encode(np.concatenate(parts[:-1]))
    try:
        mp3 = _cached("v3|" + voice + "|" + facility + "|" + "||".join(f"{w}:{t}" for w, t in lines), build)
        if not mp3:
            return None, 0
        return base64.b64encode(mp3).decode(), int(len(_decode(mp3)) / SR * 1000)
    except Exception as e:
        logger.error(f"ATC exchange audio failed: {e}")
        return None, 0


def estimate_ms(lines: List[Tuple[str, str]]) -> int:
    words = sum(len(t.split()) for _, t in lines)
    return int(words / 3.0 * 1000) + 800 * len(lines)
