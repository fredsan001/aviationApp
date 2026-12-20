"""The real FastAPI app on an in-memory MongoDB, for tests that must not touch the network or a
real database. Needs: pip install mongomock-motor httpx pytest"""
import os
import sys
import types
from pathlib import Path

import pytest

ADMIN_PW = "test-admin-password"
REVIEW_PW = "test-review-password"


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


@pytest.fixture(scope="session")
def app_client():
    mongomock_motor = pytest.importorskip("mongomock_motor")
    from fastapi.testclient import TestClient

    os.environ.update({"MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "test_aeroenglish",
                       "ADMIN_PASSWORD": ADMIN_PW, "REVIEW_ADMIN_PASSWORD": REVIEW_PW})
    _stub_emergent_integrations()
    import motor.motor_asyncio
    motor.motor_asyncio.AsyncIOMotorClient = mongomock_motor.AsyncMongoMockClient
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import server  # noqa: E402
    client = TestClient(server.app)  # no context manager: skip startup (object storage warm-up)
    yield client, server


def login(client, password):
    r = client.post("/api/admin/login", json={"password": password})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}
