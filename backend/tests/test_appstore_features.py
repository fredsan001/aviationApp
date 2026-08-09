"""Backend tests for App Store submission features:
- Public privacy policy page
- Public support page
- Student account deletion (App Store 5.1.1v)
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- Public legal pages ----------
class TestPublicLegalPages:
    def test_privacy_policy_returns_html(self, api_client):
        r = api_client.get(f"{API}/privacy-policy")
        assert r.status_code == 200, r.text
        ct = r.headers.get("content-type", "")
        assert "text/html" in ct, f"Expected HTML content-type, got {ct}"
        body = r.text
        assert "<html" in body.lower()
        assert "Privacy Policy" in body
        assert "AeroEnglish" in body

    def test_support_returns_html(self, api_client):
        r = api_client.get(f"{API}/support")
        assert r.status_code == 200, r.text
        ct = r.headers.get("content-type", "")
        assert "text/html" in ct
        body = r.text
        assert "<html" in body.lower()
        assert "Support" in body
        assert "AeroEnglish" in body


# ---------- Student account deletion flow ----------
class TestStudentAccountDeletion:
    """End-to-end flow: create code -> verify -> delete -> confirm wipe."""

    _created_ids: list = []

    @classmethod
    def teardown_class(cls):
        # Cleanup: try to delete any codes that survived
        for cid in cls._created_ids:
            try:
                requests.delete(f"{API}/access-codes/{cid}", timeout=10)
            except Exception:
                pass

    def _create_code(self, api_client, code=None):
        payload = {"client_name": "TEST_DeleteFlow", "code": code or f"DEL{uuid.uuid4().hex[:5].upper()}"}
        r = api_client.post(f"{API}/access-codes", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["code"] == payload["code"]
        assert data["is_active"] is True
        TestStudentAccountDeletion._created_ids.append(data["id"])
        return data

    def test_delete_nonexistent_code_returns_404(self, api_client):
        r = api_client.delete(f"{API}/student/NOSUCHCODE_{uuid.uuid4().hex[:4]}/account")
        assert r.status_code == 404, r.text

    def test_full_delete_flow(self, api_client):
        # 1. Create code
        code_doc = self._create_code(api_client)
        code = code_doc["code"]
        code_id = code_doc["id"]

        # 2. Verify code with a device_id (registers the device)
        device_id = f"test-device-{uuid.uuid4().hex[:10]}"
        r = api_client.post(f"{API}/access-codes/verify", json={"code": code, "device_id": device_id})
        assert r.status_code == 200, r.text
        assert r.json().get("valid") is True

        # 3. Add profile data + progress (best-effort)
        api_client.put(
            f"{API}/access-codes/{code_id}/student-info",
            json={"email": "test_delete@example.com", "phone": "1234567890", "notes": "TEST", "full_name": "TEST Student"},
        )

        # try to add progress if any video exists
        videos = api_client.get(f"{API}/videos")
        if videos.status_code == 200 and videos.json():
            vid = videos.json()[0]["id"]
            api_client.post(f"{API}/progress/{code}/{vid}", json={"completed": True, "score": 90})

        # 4. Confirm progress is retrievable (baseline)
        r_prog_before = api_client.get(f"{API}/progress/{code}")
        assert r_prog_before.status_code == 200

        # 5. Delete account
        r_del = api_client.delete(f"{API}/student/{code}/account")
        assert r_del.status_code == 200, r_del.text
        assert "deleted" in r_del.json().get("message", "").lower()

        # 6. Subsequent verify should fail (code inactive => 401 per current impl)
        r_verify = api_client.post(
            f"{API}/access-codes/verify",
            json={"code": code, "device_id": device_id},
        )
        assert r_verify.status_code in (401, 403, 400), (
            f"Expected auth failure after deletion, got {r_verify.status_code}: {r_verify.text}"
        )

        # 7. Progress should be empty
        r_prog = api_client.get(f"{API}/progress/{code}")
        assert r_prog.status_code == 200, r_prog.text
        assert r_prog.json() == [], f"Expected empty progress, got {r_prog.json()}"

        # 8. Access code doc: is_active False + profile fields removed
        r_list = api_client.get(f"{API}/access-codes")
        assert r_list.status_code == 200
        this_code = next((c for c in r_list.json() if c["code"] == code), None)
        assert this_code is not None
        assert this_code["is_active"] is False
        for field in ("student_email", "student_phone", "student_notes", "student_full_name",
                      "registered_device_id", "device_name"):
            # AccessCode model: fields may be present as None (Pydantic default). Ensure not populated.
            assert not this_code.get(field), f"Field {field} should be removed but is: {this_code.get(field)}"
