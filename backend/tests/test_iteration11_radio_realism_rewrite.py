"""Iteration 11 — Rewritten Radio Realism (numpy FFT-based spectral matching).

Verifies:
  1. POST /api/atc/simulate radio_realism=true  -> valid MP3, duration > 1s, non-null base64
  2. POST /api/atc/simulate radio_realism=false -> valid MP3 (clean bypass), non-null base64
  3. Bytes differ between the two responses (radio effect actually applied)
  4. Backend logs contain no 'Radio effect failed' entries
  5. Regression: GET /api/atc/scenarios, GET /api/atc/initial-contact/takeoff still work
  6. Regression: POST /api/atc/evaluate still works (1 LLM call)
  7. Regression: GET /api/videos still works, video stream endpoint responds
LLM budget: 2 simulate + 1 evaluate = 3 calls (matches prior iteration budget).
"""
import base64
import math
import os
import subprocess
import tempfile
import wave

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
TIMEOUT = 90

SIM_RESULTS: dict = {}


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- helpers ----------
def _is_valid_mp3_prefix(b: bytes) -> bool:
    return b[:3] == b"ID3" or b[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")


def _decode_mp3(mp3_bytes: bytes):
    """Decode mp3 -> WAV via imageio_ffmpeg (system ffprobe not available).
    Returns (duration_ms, rms_dbfs, framerate).
    """
    from imageio_ffmpeg import get_ffmpeg_exe
    import audioop

    ffmpeg = get_ffmpeg_exe()
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3_bytes)
        in_path = f.name
    out_path = in_path + ".wav"
    try:
        subprocess.run(
            [ffmpeg, "-v", "error", "-i", in_path, "-acodec", "pcm_s16le", "-y", out_path],
            check=True, capture_output=True,
        )
        with wave.open(out_path, "rb") as w:
            frames = w.readframes(w.getnframes())
            sw = w.getsampwidth()
            fr = w.getframerate()
            ch = w.getnchannels()
        if ch == 2:
            frames = audioop.tomono(frames, sw, 1, 1)
        rms = audioop.rms(frames, sw)
        max_val = float(1 << (8 * sw - 1))
        dbfs = 20 * math.log10(rms / max_val) if rms > 0 else -120.0
        duration_ms = int((len(frames) / sw / fr) * 1000)
        return duration_ms, dbfs, fr
    finally:
        for p in (in_path, out_path):
            if os.path.exists(p):
                os.remove(p)


# ---------- ATC regression (no LLM) ----------
class TestATCRegressionNoLLM:
    def test_scenarios(self, api):
        r = api.get(f"{BASE_URL}/api/atc/scenarios", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list) and len(data) > 0
        ids = [s["id"] for s in data]
        assert "takeoff" in ids, f"'takeoff' scenario missing, got: {ids}"

    def test_initial_contact_takeoff(self, api):
        r = api.get(f"{BASE_URL}/api/atc/initial-contact/takeoff", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        # Structural checks (no LLM call — this is template-based)
        assert data.get("initial_message"), "initial_message missing"
        assert data.get("callsign"), "callsign missing"
        assert data.get("atc_facility"), "atc_facility missing"


# ---------- radio_realism=true (LLM call #1) ----------
class TestRadioRealismOn:
    def test_simulate_true(self, api):
        payload = {
            "scenario_id": "takeoff",
            "pilot_message": "Tower, N12345 ready for departure runway 27",
            "session_id": "iter11-radio-on",
            "radio_realism": True,
        }
        r = api.post(f"{BASE_URL}/api/atc/simulate", json=payload, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("audio_base64"), "audio_base64 is null/missing"
        audio = base64.b64decode(data["audio_base64"])
        assert _is_valid_mp3_prefix(audio), f"Not a valid MP3 header, got: {audio[:4].hex()}"
        assert len(audio) > 5000, f"Audio too small: {len(audio)} bytes"

        # Decode and check duration > 1s (spec) and RMS reasonable
        duration_ms, dbfs, fr = _decode_mp3(audio)
        assert duration_ms > 1000, f"Duration {duration_ms}ms not > 1000ms"
        # Calibration target -11 dBFS in code, ±7 dB slack (mp3 encode + static overlay)
        assert -20.0 <= dbfs <= -4.0, f"radio_realism=true dBFS={dbfs:.2f} out of expected range"
        SIM_RESULTS["on"] = {"bytes": audio, "size": len(audio), "duration_ms": duration_ms, "dbfs": dbfs, "fr": fr}


# ---------- radio_realism=false (LLM call #2) ----------
class TestRadioRealismOff:
    def test_simulate_false(self, api):
        payload = {
            "scenario_id": "takeoff",
            "pilot_message": "Tower, N12345 ready for departure runway 27",
            "session_id": "iter11-radio-off",
            "radio_realism": False,
        }
        r = api.post(f"{BASE_URL}/api/atc/simulate", json=payload, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("audio_base64"), "audio_base64 is null/missing"
        audio = base64.b64decode(data["audio_base64"])
        assert _is_valid_mp3_prefix(audio), f"Not a valid MP3 header, got: {audio[:4].hex()}"
        assert len(audio) > 5000, f"Audio too small: {len(audio)} bytes"

        duration_ms, dbfs, fr = _decode_mp3(audio)
        assert duration_ms > 1000, f"Duration {duration_ms}ms not > 1000ms"
        SIM_RESULTS["off"] = {"bytes": audio, "size": len(audio), "duration_ms": duration_ms, "dbfs": dbfs, "fr": fr}


# ---------- compare on vs off (no LLM) ----------
class TestAudioDiffersAndProcessed:
    def test_bytes_differ(self):
        assert "on" in SIM_RESULTS and "off" in SIM_RESULTS
        assert SIM_RESULTS["on"]["bytes"] != SIM_RESULTS["off"]["bytes"], (
            "Byte-identical audio between radio_realism=true and false — "
            "possible silent-fail returning original bytes"
        )

    def test_radio_is_narrowband_vs_clean(self):
        """Clean voice keeps full-band spectral energy; radio filter cuts >2.5 kHz.
        Verify by comparing max magnitude above 3 kHz between the two decoded PCMs.
        """
        # Decode both to raw PCM at same sample rate for direct comparison
        from imageio_ffmpeg import get_ffmpeg_exe
        import numpy as np
        ffmpeg = get_ffmpeg_exe()

        def decode_to_np(mp3):
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                f.write(mp3); in_path = f.name
            out_path = in_path + ".wav"
            try:
                subprocess.run(
                    [ffmpeg, "-v", "error", "-i", in_path, "-ac", "1", "-ar", "16000",
                     "-acodec", "pcm_s16le", "-y", out_path],
                    check=True, capture_output=True,
                )
                with wave.open(out_path, "rb") as w:
                    frames = w.readframes(w.getnframes())
                    fr = w.getframerate()
                arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                return arr, fr
            finally:
                for p in (in_path, out_path):
                    if os.path.exists(p):
                        os.remove(p)

        on_arr, fr = decode_to_np(SIM_RESULTS["on"]["bytes"])
        off_arr, _ = decode_to_np(SIM_RESULTS["off"]["bytes"])

        # Trim to common length
        n = min(len(on_arr), len(off_arr))
        n = min(n, 16000 * 3)  # up to 3 seconds
        on_arr = on_arr[:n]
        off_arr = off_arr[:n]

        # FFT magnitude above 3 kHz
        def hi_energy(x, fr):
            spec = np.abs(np.fft.rfft(x))
            freqs = np.fft.rfftfreq(len(x), 1.0 / fr)
            mask = freqs >= 3000
            return float(spec[mask].mean())

        on_hi = hi_energy(on_arr, fr)
        off_hi = hi_energy(off_arr, fr)
        print(f"[radio_realism] >3kHz mean magnitude ON={on_hi:.4f} OFF={off_hi:.4f} ratio={on_hi/max(off_hi,1e-9):.3f}")
        # ON (filtered) should have noticeably less high-frequency energy than OFF (clean).
        # Allow generous margin because different TTS outputs are different sentences.
        assert on_hi < off_hi * 0.9, (
            f"Radio effect did not attenuate high frequencies (on={on_hi:.4f} off={off_hi:.4f}) — "
            "possible silent-fail bypass"
        )


# ---------- backend logs: no radio errors ----------
class TestBackendLogs:
    def test_no_radio_effect_failed(self):
        result = subprocess.run(
            ["bash", "-lc",
             "grep -h 'Radio effect failed' /var/log/supervisor/backend.*.log || true"],
            capture_output=True, text=True, timeout=10,
        )
        assert result.stdout.strip() == "", f"Found 'Radio effect failed':\n{result.stdout}"

    def test_no_radio_traceback_recent(self):
        # Look for any traceback near apply_radio_effect in recent logs
        result = subprocess.run(
            ["bash", "-lc",
             "grep -h -A2 'apply_radio_effect' /var/log/supervisor/backend.*.log | grep -i 'error\\|traceback' || true"],
            capture_output=True, text=True, timeout=10,
        )
        assert result.stdout.strip() == "", f"Found apply_radio_effect errors:\n{result.stdout}"


# ---------- evaluate regression (LLM call #3) ----------
class TestEvaluateRegression:
    def test_evaluate_ok(self, api):
        payload = {
            "pilot_message": "Tower, N12345 ready for departure runway 27",
            "scenario_id": "takeoff",
        }
        r = api.post(f"{BASE_URL}/api/atc/evaluate", json=payload, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        # Response shape (allow either total_score or score key variants)
        assert isinstance(data, dict)
        # At minimum feedback string should be present
        assert data.get("feedback") or data.get("total_score") is not None, (
            f"Evaluate response missing expected fields: keys={list(data.keys())}"
        )


# ---------- videos regression (no LLM) ----------
class TestVideosRegression:
    def test_list_videos(self, api):
        r = api.get(f"{BASE_URL}/api/videos", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        # Not asserting non-empty (env-dependent); just persist first id if any
        if data:
            self.__class__.first_video_id = data[0].get("id")
        else:
            self.__class__.first_video_id = None
        print(f"[videos] count={len(data)} first_id={getattr(self.__class__, 'first_video_id', None)}")

    def test_video_stream_endpoint(self, api):
        vid = getattr(self.__class__, "first_video_id", None)
        if not vid:
            pytest.skip("No videos available in library")
        # Use GET with Range to avoid downloading the full stream; endpoint may not support HEAD
        headers = {"Range": "bytes=0-1023"}
        r = api.get(f"{BASE_URL}/api/videos/{vid}/stream", headers=headers,
                    timeout=TIMEOUT, allow_redirects=True, stream=True)
        try:
            assert r.status_code in (200, 206, 302, 307), f"Unexpected status: {r.status_code}"
            # Read a small chunk to prove the stream is actually serving bytes
            chunk = next(r.iter_content(chunk_size=256), b"")
            assert len(chunk) > 0, "Stream returned no bytes"
        finally:
            r.close()
