"""Iteration 12 tests — POST /api/access-codes/change-own

Covers:
- Happy path: change TESTSTU1 to a unique code, verify old code no longer works, new does, then RESTORE.
- Validations: CODES_MISMATCH, INVALID_FORMAT, SAME_CODE, CODE_TAKEN, wrong current (401).

IMPORTANT: at end of the happy-path test the code is always restored to TESTSTU1
to keep /app/memory/test_credentials.md valid.
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
ORIGINAL_CODE = "TESTSTU1"
TEMP_CODE = f"TESTTMP{int(time.time()) % 10000}"  # 4-12 alnum/dash
DEMO_CODE = "AEROREVIEW"
DEVICE_ID = "test-device-iter12"


@pytest.fixture(scope="module")
def s():
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


# ---------- Validations (no state change) ----------

class TestChangeOwnValidations:
    def test_wrong_current_code_401(self, s):
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": "NOSUCHCODE",
            "new_code": "NEWCODE1",
            "confirm_new_code": "NEWCODE1",
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 401, r.text

    def test_mismatched_confirm_422(self, s):
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": ORIGINAL_CODE,
            "new_code": "NEWCODE1",
            "confirm_new_code": "NEWCODE2",
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 422, r.text
        assert "CODES_MISMATCH" in r.text

    def test_invalid_format_422(self, s):
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": ORIGINAL_CODE,
            "new_code": "XX",
            "confirm_new_code": "XX",
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 422, r.text
        assert "INVALID_FORMAT" in r.text

    def test_same_code_422(self, s):
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": ORIGINAL_CODE,
            "new_code": ORIGINAL_CODE,
            "confirm_new_code": ORIGINAL_CODE,
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 422, r.text
        assert "SAME_CODE" in r.text

    def test_taken_code_409(self, s):
        # AEROREVIEW is guaranteed to exist (demo)
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": ORIGINAL_CODE,
            "new_code": DEMO_CODE,
            "confirm_new_code": DEMO_CODE,
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 409, r.text
        assert "CODE_TAKEN" in r.text


# ---------- Happy path with mandatory restore ----------

class TestChangeOwnHappyPath:
    """Change TESTSTU1 → TEMP → back to TESTSTU1. Restore is guaranteed via finalizer."""

    @pytest.fixture(autouse=True)
    def _restore(self, s):
        """Ensure that TESTSTU1 is restored no matter what happens."""
        yield
        # Try to restore: check which code currently exists among expected values
        for candidate in (TEMP_CODE, ORIGINAL_CODE):
            v = s.post(f"{BASE_URL}/api/access-codes/verify", json={"code": candidate, "device_id": DEVICE_ID})
            if v.status_code == 200 and v.json().get("valid"):
                if candidate != ORIGINAL_CODE:
                    # restore
                    s.post(f"{BASE_URL}/api/access-codes/change-own", json={
                        "current_code": candidate,
                        "new_code": ORIGINAL_CODE,
                        "confirm_new_code": ORIGINAL_CODE,
                        "device_id": DEVICE_ID,
                    })
                break

    def test_change_and_restore(self, s):
        # 0. Baseline: TESTSTU1 verifies
        v0 = s.post(f"{BASE_URL}/api/access-codes/verify", json={"code": ORIGINAL_CODE, "device_id": DEVICE_ID})
        assert v0.status_code == 200, v0.text
        assert v0.json().get("valid") is True

        # 1. Change TESTSTU1 -> TEMP_CODE
        r = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": ORIGINAL_CODE,
            "new_code": TEMP_CODE,
            "confirm_new_code": TEMP_CODE,
            "device_id": DEVICE_ID,
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("ok") is True
        assert body.get("access_code") == TEMP_CODE

        # 2. Old code no longer verifies (401)
        v_old = s.post(f"{BASE_URL}/api/access-codes/verify", json={"code": ORIGINAL_CODE, "device_id": DEVICE_ID})
        assert v_old.status_code == 401, v_old.text

        # 3. New code verifies (200 valid true)
        v_new = s.post(f"{BASE_URL}/api/access-codes/verify", json={"code": TEMP_CODE, "device_id": DEVICE_ID})
        assert v_new.status_code == 200, v_new.text
        assert v_new.json().get("valid") is True

        # 4. Restore: TEMP_CODE -> TESTSTU1
        r2 = s.post(f"{BASE_URL}/api/access-codes/change-own", json={
            "current_code": TEMP_CODE,
            "new_code": ORIGINAL_CODE,
            "confirm_new_code": ORIGINAL_CODE,
            "device_id": DEVICE_ID,
        })
        assert r2.status_code == 200, r2.text
        assert r2.json().get("access_code") == ORIGINAL_CODE

        # 5. Final: ORIGINAL_CODE verifies again
        v_final = s.post(f"{BASE_URL}/api/access-codes/verify", json={"code": ORIGINAL_CODE, "device_id": DEVICE_ID})
        assert v_final.status_code == 200, v_final.text
        assert v_final.json().get("valid") is True
