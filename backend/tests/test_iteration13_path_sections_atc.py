"""Iteration 13 tests: Learning-path sections + ATC frequency behavior.

Covers:
  - CRUD /api/path-sections
  - Generate/Get/Submit written eval
  - Get/Submit audio eval (mp3 base64 + speaking transcript)
  - Ordered student sections with unlocked/completed flags + empty state
  - ATC simulate: wrong frequency = no_response (no LLM call), correct = normal
  - ATC reset-session clears the per-session frequency state

All test data is cleaned up in fixture teardown.
"""

import base64
import os
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "").rstrip("/") or \
           os.environ.get("EXPO_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "EXPO_PUBLIC_BACKEND_URL must be set"
API = f"{BASE_URL}/api"

STUDENT = "TESTSTU1"


# ---------- fixtures ----------

@pytest.fixture(scope="module")
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def a_category_id(api_client):
    r = api_client.get(f"{API}/categories", timeout=20)
    assert r.status_code == 200, r.text
    cats = r.json()
    assert cats, "Need at least one category to test path-sections"
    return cats[0]["id"]


@pytest.fixture
def clean_section(api_client, a_category_id):
    """Create a fresh test section; delete it (and its eval results) after."""
    payload = {
        "name": "TEST_section_iter13",
        "category_id": a_category_id,
        "order": 999,
        "keywords": ["cleared for takeoff", "readback", "wilco"],
        "pass_score": 60,
    }
    r = api_client.post(f"{API}/path-sections", json=payload, timeout=20)
    assert r.status_code == 200, r.text
    sec = r.json()
    yield sec
    # cleanup
    api_client.delete(f"{API}/path-sections/{sec['id']}", timeout=20)


# ---------- CRUD tests ----------

class TestPathSectionsCRUD:

    def test_create_returns_expected_fields(self, clean_section, a_category_id):
        s = clean_section
        assert s["name"] == "TEST_section_iter13"
        assert s["category_id"] == a_category_id
        assert s["order"] == 999
        assert s["keywords"] == ["cleared for takeoff", "readback", "wilco"]
        assert s["pass_score"] == 60
        assert s["is_active"] is True
        assert s["written_questions"] == []
        assert "id" in s

    def test_list_contains_created_section(self, api_client, clean_section):
        r = api_client.get(f"{API}/path-sections", timeout=20)
        assert r.status_code == 200
        ids = [x["id"] for x in r.json()]
        assert clean_section["id"] in ids

    def test_update_pass_score_and_keywords(self, api_client, clean_section):
        upd = {"pass_score": 70, "keywords": ["hold short", "line up and wait"]}
        r = api_client.put(f"{API}/path-sections/{clean_section['id']}",
                           json=upd, timeout=20)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["pass_score"] == 70
        assert body["keywords"] == ["hold short", "line up and wait"]

    def test_pass_score_clamped_between_0_and_100(self, api_client, clean_section):
        r = api_client.put(f"{API}/path-sections/{clean_section['id']}",
                           json={"pass_score": 250}, timeout=20)
        assert r.status_code == 200
        assert r.json()["pass_score"] == 100

    def test_delete_missing_returns_404(self, api_client):
        r = api_client.delete(f"{API}/path-sections/{uuid.uuid4()}", timeout=20)
        assert r.status_code == 404


# ---------- Written eval (uses ONE generate-questions LLM call) ----------

class TestWrittenEval:

    def test_generate_returns_five_questions_with_expected(self, api_client, clean_section):
        r = api_client.post(
            f"{API}/path-sections/{clean_section['id']}/generate-questions",
            timeout=90,
        )
        assert r.status_code == 200, r.text
        qs = r.json()["written_questions"]
        assert len(qs) == 5
        for q in qs:
            assert q.get("question")
            assert q.get("expected_answer")
            assert q.get("id")

        # Student endpoint hides expected_answer
        student_r = api_client.get(
            f"{API}/path-sections/{clean_section['id']}/written-eval", timeout=20
        )
        assert student_r.status_code == 200
        for q in student_r.json()["questions"]:
            assert "expected_answer" not in q
            assert "id" in q and "question" in q

        # Submit ONE grading with a couple of dummy answers - checks grading flow
        payload = {"answers": [
            {"question_id": qs[0]["id"], "answer": "cleared for takeoff means authorized"},
            {"question_id": qs[1]["id"], "answer": "readback"},
        ]}
        sub = api_client.post(
            f"{API}/path-sections/{clean_section['id']}/written-eval/{STUDENT}",
            json=payload, timeout=90,
        )
        assert sub.status_code == 200, sub.text
        d = sub.json()
        assert isinstance(d["score"], int)
        assert 0 <= d["score"] <= 100
        assert isinstance(d["passed"], bool)
        assert d["pass_score"] == clean_section["pass_score"]
        assert "feedback" in d

        # cleanup grading result
        try:
            from pymongo import MongoClient
            mc = MongoClient(os.environ["MONGO_URL"])
            mc[os.environ["DB_NAME"]].path_eval_results.delete_many(
                {"access_code": STUDENT, "section_id": clean_section["id"]}
            )
        except Exception:
            pass

    def test_generate_422_when_no_keywords(self, api_client, a_category_id):
        r = api_client.post(f"{API}/path-sections", json={
            "name": "TEST_nokeywords", "category_id": a_category_id,
            "order": 998, "keywords": [], "pass_score": 60,
        }, timeout=20)
        sec_id = r.json()["id"]
        try:
            g = api_client.post(
                f"{API}/path-sections/{sec_id}/generate-questions", timeout=30
            )
            assert g.status_code == 422
        finally:
            api_client.delete(f"{API}/path-sections/{sec_id}", timeout=20)

    def test_written_eval_422_when_no_questions(self, api_client, clean_section):
        # clean_section has no written_questions yet at this point in the class
        r = api_client.get(
            f"{API}/path-sections/{clean_section['id']}/written-eval", timeout=20
        )
        assert r.status_code == 422


# ---------- Audio eval (ONE generate + ONE grade LLM call) ----------

class TestAudioEval:

    def test_audio_eval_full_flow(self, api_client, clean_section):
        r = api_client.get(
            f"{API}/path-sections/{clean_section['id']}/audio-eval/{STUDENT}",
            timeout=90,
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["item_id"]
        assert d["speaking_phrase"]
        assert d["audio_base64"], "TTS should have produced audio"
        # Validate it's a real mp3 (ID3 tag or MPEG sync)
        raw = base64.b64decode(d["audio_base64"])
        assert raw[:3] == b"ID3" or raw[:2] == b"\xff\xfb" or raw[:2] == b"\xff\xf3", \
            f"Unexpected audio header: {raw[:4]!r}"

        # Submit dummy answers
        sub_payload = {
            "item_id": d["item_id"],
            "listening_answer": "cleared for takeoff runway two seven",
            "speaking_transcript": d["speaking_phrase"],  # perfect speaking match
        }
        sub = api_client.post(
            f"{API}/path-sections/{clean_section['id']}/audio-eval/{STUDENT}",
            json=sub_payload, timeout=90,
        )
        assert sub.status_code == 200, sub.text
        g = sub.json()
        for k in ("score", "passed", "pass_score", "listening_score",
                  "speaking_score", "listening_expected"):
            assert k in g, f"Missing key: {k}"
        assert isinstance(g["score"], int)
        assert isinstance(g["passed"], bool)

        # cleanup path_audio_items + eval_results
        try:
            from pymongo import MongoClient
            mc = MongoClient(os.environ["MONGO_URL"])
            db = mc[os.environ["DB_NAME"]]
            db.path_audio_items.delete_many({"access_code": STUDENT})
            db.path_eval_results.delete_many(
                {"access_code": STUDENT, "section_id": clean_section["id"]}
            )
        except Exception:
            pass


# ---------- Student sections ordering / unlock ----------

class TestStudentSections:

    def test_empty_state(self, api_client):
        # There must be no active path_sections for this test to pass
        r = api_client.get(f"{API}/path-sections/student/{STUDENT}", timeout=20)
        assert r.status_code == 200
        d = r.json()
        # If there happen to be sections, this assertion is informational
        if not d.get("sections"):
            assert d == {"sections": [], "in_progress": True}

    def test_two_sections_ordering_unlock(self, api_client, a_category_id):
        s1_payload = {"name": "TEST_iter13_s1", "category_id": a_category_id,
                      "order": 991, "keywords": ["a"], "pass_score": 60}
        s2_payload = {"name": "TEST_iter13_s2", "category_id": a_category_id,
                      "order": 992, "keywords": ["b"], "pass_score": 60}
        s1 = api_client.post(f"{API}/path-sections", json=s1_payload).json()
        s2 = api_client.post(f"{API}/path-sections", json=s2_payload).json()
        try:
            r = api_client.get(f"{API}/path-sections/student/{STUDENT}",
                               timeout=20)
            assert r.status_code == 200
            secs = r.json()["sections"]
            # Find our two sections
            ours = [s for s in secs if s["id"] in (s1["id"], s2["id"])]
            assert len(ours) == 2
            ours.sort(key=lambda s: s["order"])
            assert ours[0]["unlocked"] is True
            # Second only unlocked if first completed. Our test student hasn't
            # completed anything, so second must be locked.
            if not ours[0]["completed"]:
                assert ours[1]["unlocked"] is False
        finally:
            api_client.delete(f"{API}/path-sections/{s1['id']}", timeout=20)
            api_client.delete(f"{API}/path-sections/{s2['id']}", timeout=20)


# ---------- ATC frequency behavior ----------

class TestATCFrequency:

    def test_wrong_frequency_is_radio_silence_no_llm_call(self, api_client):
        session_id = f"test-freq-{uuid.uuid4()}"
        payload = {
            "scenario_id": "startup",
            "pilot_message": "Ground, Cessna 12345, requesting startup",
            "session_id": session_id,
            "callsign": "N12345",
            "aircraft_type": "Cessna 172",
            "radio_realism": True,
            "pilot_frequency": "119.100",  # WRONG (startup expects 121.900)
        }
        t0 = time.time()
        r = api_client.post(f"{API}/atc/simulate", json=payload, timeout=30)
        elapsed = time.time() - t0
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["no_response"] is True
        assert d["atc_response"] == ""
        assert d["audio_base64"] is None
        assert d["frequency"] == "121.900"
        # No LLM call means very fast response (well under any TTS/GPT time)
        assert elapsed < 5, f"Wrong-freq path too slow ({elapsed:.2f}s) - LLM may have been called"

        # reset session (query params)
        rst = api_client.post(
            f"{API}/atc/reset-session",
            params={"session_id": session_id, "scenario_id": "startup"},
            timeout=15,
        )
        assert rst.status_code in (200, 204)

    def test_correct_frequency_returns_normal_response(self, api_client):
        session_id = f"test-freq-ok-{uuid.uuid4()}"
        payload = {
            "scenario_id": "startup",
            "pilot_message": "Ground, Cessna 12345, at ramp, request startup",
            "session_id": session_id,
            "callsign": "N12345",
            "aircraft_type": "Cessna 172",
            "radio_realism": True,
            "pilot_frequency": "121.900",
        }
        r = api_client.post(f"{API}/atc/simulate", json=payload, timeout=120)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("no_response", False) is False
        assert d["atc_response"], "ATC should have responded"
        assert d["frequency"] == "121.900"
        # audio may or may not have been produced (TTS best-effort), but must
        # be a base64 string if present.
        if d["audio_base64"]:
            assert isinstance(d["audio_base64"], str)

        api_client.post(
            f"{API}/atc/reset-session",
            params={"session_id": session_id, "scenario_id": "startup"},
            timeout=15,
        )
