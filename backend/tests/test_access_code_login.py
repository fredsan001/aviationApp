"""Student login with an access code, end to end against the real FastAPI app and an in-memory
MongoDB (no network, no real database).

Covers the App Review 2.1(a) report: a code created by the instructor must work on any keyboard
(lower case, spaces, iPad hardware keyboard), and every failure must come back with a clear reason.

Run:  pip install mongomock-motor httpx pytest  &&  pytest backend/tests/test_access_code_login.py
"""
import os
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

mongomock_motor = pytest.importorskip("mongomock_motor")
from fastapi.testclient import TestClient  # noqa: E402

ADMIN_PW = "test-admin-password"


def _stub_emergent_integrations():
    """The LLM/TTS SDK is only needed by voice features; stub it so the app imports offline."""
    if "emergentintegrations" in sys.modules:
        return
    names = ["emergentintegrations", "emergentintegrations.llm", "emergentintegrations.llm.chat",
             "emergentintegrations.llm.openai"]
    for n in names:
        sys.modules[n] = types.ModuleType(n)
    dummy = type("Dummy", (), {"__init__": lambda self, *a, **k: None})
    for attr in ("LlmChat", "UserMessage"):
        setattr(sys.modules["emergentintegrations.llm.chat"], attr, dummy)
    for attr in ("OpenAITextToSpeech", "OpenAIChat", "OpenAIModel", "OpenAISpeechToText"):
        setattr(sys.modules["emergentintegrations.llm.openai"], attr, dummy)


@pytest.fixture(scope="module")
def app_client():
    os.environ.update({"MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "test_aeroenglish",
                       "ADMIN_PASSWORD": ADMIN_PW})
    os.environ.pop("REVIEW_ADMIN_PASSWORD", None)
    _stub_emergent_integrations()
    import motor.motor_asyncio
    motor.motor_asyncio.AsyncIOMotorClient = mongomock_motor.AsyncMongoMockClient
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import server  # noqa: E402
    client = TestClient(server.app)  # no context manager: skip startup (object storage warm-up)
    yield client, server


def _admin_headers(client):
    r = client.post("/api/admin/login", json={"password": ADMIN_PW})
    assert r.status_code == 200, r.text
    token = r.json().get("token")
    return {"X-Admin-Token": token} if token else {}


def test_instructor_code_works_with_any_case_and_spaces(app_client):
    client, _ = app_client
    h = _admin_headers(client)
    r = client.post("/api/access-codes", json={"client_name": "Apple Reviewer", "code": " apple Test1 "}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "APPLETEST1"  # stored normalised

    for typed in ("APPLETEST1", "appletest1", " Apple Test1 ", "apple\ttest1\n"):
        r = client.post("/api/access-codes/verify", json={"code": typed, "device_id": "ipad-air-m3"})
        assert r.status_code == 200, (typed, r.text)
        body = r.json()
        assert body["valid"] is True and body["code"] == "APPLETEST1"


def test_generated_code_logs_in(app_client):
    client, _ = app_client
    h = _admin_headers(client)
    r = client.post("/api/access-codes", json={"client_name": "Generated"}, headers=h)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert len(code) == 8 and code.isalnum() and code.upper() == code
    r = client.post("/api/access-codes/verify", json={"code": code.lower(), "device_id": "dev-a"})
    assert r.status_code == 200, r.text


def test_legacy_lowercase_code_still_works(app_client):
    """Codes saved before normalisation (e.g. 'review demo') keep working and the server answers
    with the stored spelling, which the app then uses for every progress call."""
    client, server = app_client
    import asyncio
    doc = server.AccessCode(code="review demo", client_name="Legacy").dict()
    asyncio.run(server.db.access_codes.insert_one(doc))
    r = client.post("/api/access-codes/verify", json={"code": "REVIEWDEMO", "device_id": "dev-l"})
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "review demo"


def test_failures_have_clear_reasons(app_client):
    client, server = app_client
    h = _admin_headers(client)
    r = client.post("/api/access-codes/verify", json={"code": "NOPE1234", "device_id": "x"})
    assert r.status_code == 401 and r.json()["detail"].startswith("INVALID_CODE")

    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    r = client.post("/api/access-codes", json={"client_name": "Old", "code": "EXPIRED1", "expires_at": past}, headers=h)
    assert r.status_code == 200, r.text
    r = client.post("/api/access-codes/verify", json={"code": "expired1", "device_id": "x"})
    assert r.status_code == 403 and r.json()["detail"].startswith("CODE_EXPIRED")

    r = client.post("/api/access-codes", json={"client_name": "Bad", "code": "a b"}, headers=h)
    assert r.status_code == 422


def test_device_lock_still_applies_to_normal_codes(app_client):
    client, _ = app_client
    h = _admin_headers(client)
    client.post("/api/access-codes", json={"client_name": "Locked", "code": "LOCKED01"}, headers=h)
    assert client.post("/api/access-codes/verify", json={"code": "LOCKED01", "device_id": "phone-1"}).status_code == 200
    r = client.post("/api/access-codes/verify", json={"code": "locked01", "device_id": "phone-2"})
    assert r.status_code == 403 and "DEVICE_BLOCKED" in r.json()["detail"]
