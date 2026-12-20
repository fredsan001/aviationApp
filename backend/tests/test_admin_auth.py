"""Admin endpoints need a signed admin session; the review account (App Review) only sees demo
data and cannot change content. Offline: real app + in-memory MongoDB."""
from .offline_app import ADMIN_PW, REVIEW_PW, app_client, login  # noqa: F401


def test_admin_endpoints_reject_anonymous_calls(app_client):
    client, _ = app_client
    for method, path in [("get", "/api/access-codes"), ("post", "/api/categories"), ("get", "/api/admin/students"),
                         ("get", "/api/admin/login-history"), ("put", "/api/settings"), ("delete", "/api/videos/x")]:
        r = client.request(method.upper(), path, json={})
        assert r.status_code == 401, (method, path, r.status_code, r.text)
    r = client.get("/api/access-codes", headers={"X-Admin-Token": "admin.9999999999.forged"})
    assert r.status_code == 401


def test_wrong_password_and_public_endpoints(app_client):
    client, _ = app_client
    assert client.post("/api/admin/login", json={"password": "nope"}).status_code == 401
    # Student-side endpoints stay public
    assert client.get("/api/categories").status_code == 200
    assert client.get("/api/support").status_code == 200


def test_full_admin_can_manage(app_client):
    client, _ = app_client
    h = login(client, ADMIN_PW)
    r = client.post("/api/categories", json={"name": "Tower"}, headers=h)
    assert r.status_code == 200, r.text
    assert client.post("/api/access-codes", json={"client_name": "Real student", "code": "REAL0001"}, headers=h).status_code == 200
    assert any(c["code"] == "REAL0001" for c in client.get("/api/access-codes", headers=h).json())


def test_review_account_sees_only_demo_data(app_client):
    client, _ = app_client
    admin = login(client, ADMIN_PW)
    client.post("/api/access-codes", json={"client_name": "Real student", "code": "REAL0002"}, headers=admin)
    h = login(client, REVIEW_PW)
    assert client.get("/api/admin/session", headers=h).json()["role"] == "review"

    r = client.post("/api/access-codes", json={"client_name": "Apple test", "code": "APPLE002"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["is_demo"] is True
    codes = [c["code"] for c in client.get("/api/access-codes", headers=h).json()]
    assert "APPLE002" in codes and "REAL0002" not in codes and "REAL0001" not in codes

    real = next(c for c in client.get("/api/access-codes", headers=admin).json() if c["code"] == "REAL0002")
    assert client.delete(f"/api/access-codes/{real['id']}", headers=h).status_code == 404
    assert client.get(f"/api/access-codes/{real['id']}/details", headers=h).status_code == 404
    # content is read-only
    r = client.post("/api/categories", json={"name": "Nope"}, headers=h)
    assert r.status_code == 403 and r.json()["detail"].startswith("REVIEW_READONLY")
    # the code it created logs in on any device
    for dev in ("ipad", "iphone"):
        assert client.post("/api/access-codes/verify", json={"code": "apple002", "device_id": dev}).status_code == 200
