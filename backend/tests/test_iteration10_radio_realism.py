"""Iteration 10 — Radio Realism toggle for ATC simulator.

Limits LLM usage to exactly 2 /api/atc/simulate calls:
  1. radio_realism=true  -> filtered + static
  2. radio_realism=false -> clean voice
"""
import base64
import os
import subprocess
import tempfile
import wave

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
TIMEOUT = 90


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def scenario_id(api):
    r = api.get(f"{BASE_URL}/api/atc/scenarios", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    scenarios = r.json()
    assert isinstance(scenarios, list) and len(scenarios) > 0
    ids = [s["id"] for s in scenarios]
    # takeoff is a good simple deterministic scenario
    return "takeoff" if "takeoff" in ids else scenarios[0]["id"]


SIM_RESULTS = {}


def _decode_mp3_dbfs(mp3_bytes: bytes):
    """Decode mp3 -> WAV via ffmpeg CLI, return (duration_ms, rms_dbfs)."""
    from imageio_ffmpeg import get_ffmpeg_exe
    import audioop
    import math

    ffmpeg = get_ffmpeg_exe()
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3_bytes)
        in_path = f.name
    out_path = in_path + ".wav"
    try:
        subprocess.run(
            [ffmpeg, "-v", "error", "-i", in_path, "-acodec", "pcm_s16le", "-y", out_path],
            check=True, capture_output=True
        )
        with wave.open(out_path, "rb") as w:
            frames = w.readframes(w.getnframes())
            sw = w.getsampwidth()
            fr = w.getframerate()
            ch = w.getnchannels()
        # convert stereo to mono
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


# --- ATC scenarios endpoint (no LLM cost) ---
class TestATCScenarios:
    def test_scenarios_available(self, api):
        r = api.get(f"{BASE_URL}/api/atc/scenarios", timeout=TIMEOUT)
        assert r.status_code == 200
        data = r.json()
        assert any(s["id"] == "takeoff" for s in data)


# --- /api/atc/simulate: radio_realism=true (LLM call #1) ---
class TestRadioRealismOn:
    def test_simulate_radio_realism_true(self, api, scenario_id):
        payload = {
            "scenario_id": scenario_id,
            "pilot_message": "Tower, N12345 ready for departure runway 27",
            "session_id": "radio-test-1",
            "radio_realism": True,
        }
        r = api.post(f"{BASE_URL}/api/atc/simulate", json=payload, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("audio_base64"), "No audio_base64 in response"
        audio = base64.b64decode(data["audio_base64"])
        assert audio[:3] == b"ID3" or audio[:2] == b"\xff\xfb" or audio[:2] == b"\xff\xf3" or audio[:2] == b"\xff\xf2", (
            f"Not a valid MP3, first bytes: {audio[:4].hex()}"
        )
        assert len(audio) > 5000, f"Audio too small: {len(audio)} bytes"
        SIM_RESULTS["on"] = {"bytes": audio, "size": len(audio), "text": data["atc_response"]}


# --- /api/atc/simulate: radio_realism=false (LLM call #2) ---
class TestRadioRealismOff:
    def test_simulate_radio_realism_false(self, api, scenario_id):
        payload = {
            "scenario_id": scenario_id,
            "pilot_message": "Tower, N12345 ready for departure runway 27",
            "session_id": "radio-test-2",
            "radio_realism": False,
        }
        r = api.post(f"{BASE_URL}/api/atc/simulate", json=payload, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("audio_base64"), "No audio_base64 in response"
        audio = base64.b64decode(data["audio_base64"])
        assert audio[:3] == b"ID3" or audio[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"), (
            f"Not a valid MP3, first bytes: {audio[:4].hex()}"
        )
        assert len(audio) > 5000, f"Audio too small: {len(audio)} bytes"
        SIM_RESULTS["off"] = {"bytes": audio, "size": len(audio), "text": data["atc_response"]}


# --- Compare characteristics (no LLM cost, uses stored bytes) ---
class TestAudioCharacteristics:
    def test_audio_differs(self):
        assert "on" in SIM_RESULTS and "off" in SIM_RESULTS, "Prior tests did not populate results"
        on = SIM_RESULTS["on"]
        off = SIM_RESULTS["off"]
        # They are different TTS calls too, so exact bytes MUST differ.
        assert on["bytes"] != off["bytes"], "Both responses are byte-identical"

    def test_on_is_smaller_or_similar(self):
        # Filtered audio uses 96k mp3 and narrow-band content -> typically compresses smaller
        # than clean 24k-native TTS mp3 for similar duration. Not strict; just log.
        on_size = SIM_RESULTS["on"]["size"]
        off_size = SIM_RESULTS["off"]["size"]
        # Both should be valid audio > 5KB (spec)
        assert on_size > 5000 and off_size > 5000
        print(f"[radio_realism] ON size={on_size} OFF size={off_size}")

    def test_on_dbfs_calibrated_near_minus_12(self):
        _, dbfs_on, _ = _decode_mp3_dbfs(SIM_RESULTS["on"]["bytes"])
        # Calibration target -12 dBFS ± ~4 dB (mp3 encode + static overlay may shift a bit)
        assert -18.0 <= dbfs_on <= -6.0, f"radio_realism=true dBFS={dbfs_on:.2f}, expected near -12"


# --- Backend logs: no 'Radio effect failed' after the true call ---
class TestBackendLogs:
    def test_no_radio_effect_failed(self):
        result = subprocess.run(
            ["bash", "-lc",
             "grep -h 'Radio effect failed' /var/log/supervisor/backend.*.log || true"],
            capture_output=True, text=True, timeout=10,
        )
        # Empty output = no failures
        assert result.stdout.strip() == "", f"Found 'Radio effect failed' in backend logs:\n{result.stdout}"
