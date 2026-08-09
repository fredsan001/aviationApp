"""Regression tests for the expo-av -> expo-audio/expo-video migration iteration:
- AEROREVIEW demo code bypasses single-device lock (is_demo=True)
- Regular codes (TESTSTU1) still enforce device lock
- Device release endpoint restores usability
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


def _find_code_doc(api_client, code):
    r = api_client.get(f"{API}/access-codes")
    assert r.status_code == 200, r.text
    return next((c for c in r.json() if c["code"] == code), None)


# ---------- AEROREVIEW demo bypass ----------
class TestAeroReviewDemoBypass:
    """AEROREVIEW is created with is_demo=True and must accept unlimited devices."""

    def test_aeroreview_exists_and_is_demo(self, api_client):
        doc = _find_code_doc(api_client, "AEROREVIEW")
        assert doc is not None, "AEROREVIEW access code must exist"
        assert doc["is_active"] is True
        assert doc.get("is_demo") is True, f"AEROREVIEW must be is_demo=True, got: {doc.get('is_demo')}"

    def test_aeroreview_verify_device1(self, api_client):
        r = api_client.post(f"{API}/access-codes/verify",
                            json={"code": "AEROREVIEW", "device_id": "dev1"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("valid") is True
        assert body.get("client_name")

    def test_aeroreview_verify_device2_no_block(self, api_client):
        """Second/third device MUST also succeed (demo bypass)."""
        r = api_client.post(f"{API}/access-codes/verify",
                            json={"code": "AEROREVIEW", "device_id": "dev2"})
        assert r.status_code == 200, r.text
        assert r.json().get("valid") is True

        # third device just to be extra sure
        r3 = api_client.post(f"{API}/access-codes/verify",
                             json={"code": "AEROREVIEW", "device_id": f"dev3-{uuid.uuid4().hex[:6]}"})
        assert r3.status_code == 200, r3.text
        assert r3.json().get("valid") is True

    def test_aeroreview_did_not_register_device_lock(self, api_client):
        """Because is_demo bypasses the register block, registered_device_id should stay empty."""
        doc = _find_code_doc(api_client, "AEROREVIEW")
        assert doc is not None
        assert not doc.get("registered_device_id"), (
            f"AEROREVIEW should not lock to a device, but registered_device_id={doc.get('registered_device_id')}"
        )


# ---------- Regular device-lock enforcement ----------
class TestRegularCodeDeviceLock:
    """TESTSTU1 must still enforce single-device (non-demo)."""

    _teststu1_id = None

    @classmethod
    def _release(cls, api_client):
        if cls._teststu1_id:
            try:
                api_client.put(f"{API}/access-codes/{cls._teststu1_id}/release-device")
            except Exception:
                pass

    def test_teststu1_exists_and_not_demo(self, api_client):
        doc = _find_code_doc(api_client, "TESTSTU1")
        assert doc is not None, "TESTSTU1 must exist"
        assert doc["is_active"] is True
        assert not doc.get("is_demo"), "TESTSTU1 should NOT be a demo code"
        TestRegularCodeDeviceLock._teststu1_id = doc["id"]
        # Ensure clean baseline: release any pre-registered device
        self._release(api_client)

    def test_teststu1_devA_success_devB_blocked_then_release(self, api_client):
        # release first to ensure clean state
        assert TestRegularCodeDeviceLock._teststu1_id, "must run after previous test"
        api_client.put(f"{API}/access-codes/{TestRegularCodeDeviceLock._teststu1_id}/release-device")

        # devA verifies OK and registers
        rA = api_client.post(f"{API}/access-codes/verify",
                             json={"code": "TESTSTU1", "device_id": "devA"})
        assert rA.status_code == 200, rA.text
        assert rA.json().get("valid") is True

        # devB blocked
        rB = api_client.post(f"{API}/access-codes/verify",
                             json={"code": "TESTSTU1", "device_id": "devB"})
        assert rB.status_code == 403, rB.text
        assert "DEVICE_BLOCKED" in rB.text, rB.text

        # Release so TESTSTU1 stays usable for next iterations
        rel = api_client.put(f"{API}/access-codes/{TestRegularCodeDeviceLock._teststu1_id}/release-device")
        assert rel.status_code == 200, rel.text

        # After release, devB should now succeed
        rB2 = api_client.post(f"{API}/access-codes/verify",
                              json={"code": "TESTSTU1", "device_id": "devB"})
        assert rB2.status_code == 200, rB2.text

        # Final cleanup: release again so no device is locked
        api_client.put(f"{API}/access-codes/{TestRegularCodeDeviceLock._teststu1_id}/release-device")

    @classmethod
    def teardown_class(cls):
        try:
            requests.put(f"{API}/access-codes/{cls._teststu1_id}/release-device", timeout=10)
        except Exception:
            pass
