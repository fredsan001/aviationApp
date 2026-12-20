"""
Regression tests for AeroEnglish deployment-readiness fixes (Iteration 3):
1. Strict ADMIN_PASSWORD env var (no default fallback) - backend must not crash
2. New GET /health and GET /api/health endpoints
3. Admin login regression with password from env (ADMIN_PASSWORD)
4. Demo access code AEROREVIEW bypass regression
5. Smoke test core endpoints (categories, videos)
"""
import os
import pytest
import requests

BASE_URL = os.environ.get("EXPO_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
DEMO_CODE = "AEROREVIEW"


@pytest.fixture(scope="module")
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# -------- Health --------

class TestHealth:
    def test_api_health_returns_200_ok(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/health", timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("status") == "ok", data

    def test_root_health_local_only(self):
        # Root /health is not routed through ingress; test via localhost
        try:
            r = requests.get("http://localhost:8001/health", timeout=5)
            assert r.status_code == 200
            assert r.json().get("status") == "ok"
        except requests.exceptions.RequestException as e:
            pytest.skip(f"localhost:8001 not reachable: {e}")


# -------- Admin login (strict env regression) --------

class TestAdminLogin:
    def test_admin_login_correct_password(self, api_client):
        r = api_client.post(
            f"{BASE_URL}/api/admin/login",
            json={"password": ADMIN_PASSWORD},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("success") is True

    def test_admin_login_wrong_password_401(self, api_client):
        r = api_client.post(
            f"{BASE_URL}/api/admin/login",
            json={"password": "wrong_password_xyz"},
            timeout=15,
        )
        assert r.status_code == 401, r.text


# -------- Demo code bypass regression --------

class TestDemoAccessCode:
    def test_aeroreview_demo_code_verifies_true(self, api_client):
        r = api_client.post(
            f"{BASE_URL}/api/access-codes/verify",
            json={"code": DEMO_CODE, "device_id": "regression-device-1"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("valid") is True, data

    def test_aeroreview_demo_code_different_device_still_valid(self, api_client):
        # Demo bypass: should still work on a different device_id
        r = api_client.post(
            f"{BASE_URL}/api/access-codes/verify",
            json={"code": DEMO_CODE, "device_id": "regression-device-2"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("valid") is True, data


# -------- Smoke test core endpoints --------

class TestCoreEndpointsSmoke:
    def test_get_categories_200(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/categories", timeout=15)
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)

    def test_get_videos_200(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/videos", timeout=15)
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)
