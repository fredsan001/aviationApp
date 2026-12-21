"""Usage limits (login brute force, paid AI/voice endpoints) and CORS. Offline: real app + in-memory MongoDB."""
from .offline_app import app_client  # noqa: F401


def test_code_login_is_rate_limited_per_ip(app_client):
    client, server = app_client
    server._rate_hits.clear()
    h = {"X-Forwarded-For": "203.0.113.7"}
    codes = [client.post("/api/access-codes/verify", json={"code": f"GUESS{i:03d}"}, headers=h).status_code
             for i in range(31)]
    assert codes[:30] == [401] * 30 and codes[30] == 429
    # another client is not affected
    r = client.post("/api/access-codes/verify", json={"code": "GUESS999"}, headers={"X-Forwarded-For": "198.51.100.2"})
    assert r.status_code == 401
    server._rate_hits.clear()


def test_ai_limit_is_per_student_code_not_per_wifi(app_client):
    client, server = app_client
    server._rate_hits.clear()
    took = [server._rate_take("ai|STUDENT1", 120, 600, 1000.0 + i) for i in range(121)]
    assert all(took[:120]) and not took[120]
    assert server._rate_take("ai|STUDENT2", 120, 600, 1200.0)  # classmate on the same Wi-Fi
    server._rate_hits.clear()


def test_phrase_audio_rejects_long_text(app_client):
    client, _ = app_client
    assert client.get("/api/path/phrase-audio", params={"text": "x" * 301}).status_code == 422


def test_cors_only_for_known_web_origins(app_client):
    client, _ = app_client
    ok = client.get("/api/", headers={"Origin": "https://skycomm-app.preview.emergentagent.com"})
    assert ok.headers.get("access-control-allow-origin") == "https://skycomm-app.preview.emergentagent.com"
    bad = client.get("/api/", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in bad.headers
    native = client.get("/api/")  # the mobile app sends no Origin: unaffected
    assert native.status_code == 200
