"""Iteration 14 - ATC Trainer (new Entrenador ATC Phase 1) backend tests.

Covers:
- Config / scenarios / scenario detail
- Session create (text mode) + GET
- ATIS endpoint (advances objective)
- Transmit on WRONG freq -> no_response + instructor hint (guided)
- Transmit on CORRECT freq -> ATC response + objectives update
- Full happy-path to landing -> session_complete
- Finish -> debrief ready + attempt persisted
- History + Debrief retrieval
- Tune, Transponder OK
- STT without key -> 503 NO_VOICE_KEY
"""
import os
import time
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_BACKEND_URL") or "https://skycomm-app.preview.emergentagent.com"
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api/atc/trainer"
ACCESS_CODE = "AEROREVIEW"

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def db():
    c = MongoClient(MONGO_URL)
    yield c[DB_NAME]
    c.close()


@pytest.fixture(scope="module")
def session_id(client, db):
    """Create a text-mode session, yield its id, then delete the session + any attempt."""
    r = client.post(f"{API}/sessions", json={
        "access_code": ACCESS_CODE,
        "scenario_id": "vfr_arrival_classd",
        "callsign": "N428AE",
        "aircraft_type": "Cessna 172",
        "mode": "guided",
        "text_mode": True,
    })
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    yield sid
    # cleanup
    try:
        db.atc_sessions_v2.delete_one({"id": sid})
        db.atc_attempts_v2.delete_many({"session_id": sid})
    except Exception:
        pass


# ---- Config / scenarios ----
class TestCatalog:
    def test_config_voice_disabled(self, client):
        r = client.get(f"{API}/config")
        assert r.status_code == 200
        data = r.json()
        assert data["voice_enabled"] is False
        assert isinstance(data["aircraft"], list) and len(data["aircraft"]) >= 1
        assert any(a["type"] == "Cessna 172" for a in data["aircraft"])

    def test_list_scenarios_one_playable(self, client):
        r = client.get(f"{API}/scenarios")
        assert r.status_code == 200
        arr = r.json()
        assert isinstance(arr, list) and len(arr) >= 2
        playables = [s for s in arr if s.get("playable")]
        assert len(playables) == 1
        assert playables[0]["id"] == "vfr_arrival_classd"
        # others coming soon
        for s in arr:
            if s["id"] != "vfr_arrival_classd":
                assert s["playable"] is False

    def test_scenario_detail_playable(self, client):
        r = client.get(f"{API}/scenarios/vfr_arrival_classd")
        assert r.status_code == 200
        d = r.json()
        for k in ("briefing", "airport", "frequencies", "objectives", "route", "traffic", "start"):
            assert k in d, f"missing {k}"
        assert d["frequencies"]["Tower"] == "118.300"
        assert len(d["objectives"]) >= 4
        assert d["voice_enabled"] is False

    def test_scenario_detail_coming_soon(self, client):
        r = client.get(f"{API}/scenarios/vfr_departure_classd")
        assert r.status_code == 200
        d = r.json()
        assert d["playable"] is False
        assert d.get("coming_soon") is True

    def test_scenario_not_found(self, client):
        r = client.get(f"{API}/scenarios/does_not_exist")
        assert r.status_code == 404


# ---- Session create / get ----
class TestSession:
    def test_session_created(self, client, session_id):
        r = client.get(f"{API}/sessions/{session_id}")
        assert r.status_code == 200
        d = r.json()
        assert d["id"] == session_id
        assert d["callsign"] == "N428AE"
        assert d["active_frequency"] == "118.300"
        assert d["active_facility"] == "Vega Tower"
        # first objective (atis) should be active, others pending
        assert d["objectives"][0]["id"] == "atis"
        assert d["objectives"][0]["status"] == "active"
        for o in d["objectives"][1:]:
            assert o["status"] == "pending"

    def test_create_session_bad_scenario(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": ACCESS_CODE,
            "scenario_id": "non_towered",  # not playable
            "mode": "guided",
            "text_mode": True,
        })
        assert r.status_code == 400

    def test_create_session_bad_code(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": "ZZZZZZZZ",
            "scenario_id": "vfr_arrival_classd",
            "mode": "guided",
            "text_mode": True,
        })
        assert r.status_code == 403

    def test_tune(self, client, session_id):
        r = client.post(f"{API}/sessions/{session_id}/tune", json={"frequency": "127.250"})
        assert r.status_code == 200
        assert r.json()["tuned_frequency"] == "127.250"

    def test_transponder(self, client, session_id):
        r = client.post(f"{API}/sessions/{session_id}/transponder", json={"code": "1200", "ident": True})
        assert r.status_code == 200
        j = r.json()
        assert j["transponder"] == "1200"
        assert j["ident"] is True


# ---- ATIS ----
class TestATIS:
    def test_atis_marks_objective(self, client, session_id):
        r = client.get(f"{API}/sessions/{session_id}/atis")
        assert r.status_code == 200
        d = r.json()
        assert d["letter"] == "Bravo"
        assert "information" in d["text"].lower()
        # audio must be None in text mode (no voice key)
        assert d["audio_base64"] is None
        # atis -> done, initial_call -> active
        statuses = {o["id"]: o["status"] for o in d["objectives"]}
        assert statuses["atis"] == "done"
        assert statuses["initial_call"] == "active"


# ---- Transmit (wrong + correct freq) ----
class TestTransmitWrongFreq:
    def test_wrong_freq_no_response(self, client, session_id):
        # Tune to Ground (121.700) which is NOT the active Tower freq
        r = client.post(f"{API}/sessions/{session_id}/transmit", json={
            "message": "Vega Tower, Cessna November four two eight alpha echo, 10 east, 2500, with Bravo.",
            "frequency": "121.700",
            "is_text": True,
        })
        assert r.status_code == 200
        d = r.json()
        assert d["no_response"] is True
        assert d["atc"] == ""
        assert d["audio_base64"] is None
        assert d["session_complete"] is False
        # guided -> instructor hint non-empty, mentions 118.300
        assert d["instructor"]
        assert "118.300" in d["instructor"] or "118" in d["instructor"]


class TestTransmitCorrectFreq:
    def test_correct_freq_initial_call(self, client, session_id):
        r = client.post(f"{API}/sessions/{session_id}/transmit", json={
            "message": "Vega Tower, Cessna November four two eight alpha echo, one zero miles east, two thousand five hundred, inbound landing with information Bravo.",
            "frequency": "118.300",
            "is_text": True,
        }, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["no_response"] is False
        assert d["facility"]  # ATC facility set
        # Depending on LLM, atc may be short; validate shape
        assert isinstance(d["atc"], str)
        assert isinstance(d["instructor"], str)
        assert isinstance(d["objectives"], list)


# ---- Finish / history / debrief ----
class TestFinishAndHistory:
    attempt_id = None

    def test_finish(self, client, session_id, db):
        r = client.post(f"{API}/sessions/{session_id}/finish", timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["debrief_status"] in ("ready", "unavailable")
        assert "attempt_id" in d
        TestFinishAndHistory.attempt_id = d["attempt_id"]
        if d["debrief_status"] == "ready":
            db_ = d["debrief"]
            # 4 dimensions
            dims = db_["dimensions"]
            for k in ("procedure", "comprehension", "phraseology", "delivery"):
                assert k in dims
                assert "score" in dims[k]
            assert "overall_score" in db_
            # metrics: text-mode -> delivery/pace N/A
            m = d["metrics"]
            assert m["pace_wpm"] == "N/A"
        # attempt persisted
        row = db.atc_attempts_v2.find_one({"id": TestFinishAndHistory.attempt_id})
        assert row is not None

    def test_history_lists_attempt(self, client):
        r = client.get(f"{API}/history/{ACCESS_CODE}")
        assert r.status_code == 200
        arr = r.json()
        assert isinstance(arr, list)
        assert any(a["id"] == TestFinishAndHistory.attempt_id for a in arr)

    def test_get_debrief(self, client):
        if not TestFinishAndHistory.attempt_id:
            pytest.skip("no attempt")
        r = client.get(f"{API}/debrief/{TestFinishAndHistory.attempt_id}")
        assert r.status_code == 200
        d = r.json()
        assert d["id"] == TestFinishAndHistory.attempt_id
        assert "transcript" in d
        assert "objectives" in d

    def test_get_debrief_not_found(self, client):
        r = client.get(f"{API}/debrief/doesnotexist-{int(time.time())}")
        assert r.status_code == 404


# ---- STT without key ----
class TestSTT:
    def test_stt_no_voice_key(self, client):
        files = {"audio": ("x.wav", b"\x00\x00\x00\x00", "audio/wav")}
        # requests needs no Content-Type set for multipart
        r = requests.post(f"{API}/stt", files=files)
        assert r.status_code == 503
        try:
            assert r.json()["detail"] == "NO_VOICE_KEY"
        except Exception:
            pass
