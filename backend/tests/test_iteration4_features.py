"""
Iteration 4 backend tests for AeroEnglish:
- Video publish/toggle-publish (is_published/published_at)
- Access-code expiry PUT + days_remaining in verify
- ACCOUNT_INACTIVE error path in /access-codes/verify
- Video stream endpoint: 200/206 video/mp4 + all durations > 0
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get(
    "EXPO_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com"
).rstrip("/")

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
DEMO_CODE = "AEROREVIEW"
REGULAR_CODE = "TESTSTU1"


@pytest.fixture(scope="module")
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# --------- Videos: toggle-publish + list fields ---------

class TestVideoPublish:
    def test_get_videos_includes_is_published_and_published_at(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/videos", timeout=20)
        assert r.status_code == 200, r.text
        videos = r.json()
        assert isinstance(videos, list) and len(videos) > 0, "No videos to test against"
        # Each video should expose is_published (published_at may be None for older records)
        for v in videos:
            assert "is_published" in v, f"is_published missing on video {v.get('id')}"
            assert "published_at" in v, f"published_at missing on video {v.get('id')}"

    def test_toggle_publish_flips_state_and_stamps_published_at(self, api_client):
        # Pick first video
        r = api_client.get(f"{BASE_URL}/api/videos", timeout=20)
        videos = r.json()
        target = videos[0]
        vid = target["id"]
        original_state = target.get("is_published", True)

        # Toggle -> should become opposite
        r1 = api_client.put(f"{BASE_URL}/api/videos/{vid}/toggle-publish", timeout=15)
        assert r1.status_code == 200, r1.text
        state1 = r1.json().get("is_published")
        assert state1 == (not original_state)

        # Toggle again -> should restore + when it becomes True, published_at should get stamped
        r2 = api_client.put(f"{BASE_URL}/api/videos/{vid}/toggle-publish", timeout=15)
        assert r2.status_code == 200, r2.text
        state2 = r2.json().get("is_published")
        assert state2 == original_state, "Video not restored to original publish state"

        # Verify final state exists in list
        r3 = api_client.get(f"{BASE_URL}/api/videos", timeout=20)
        found = next((x for x in r3.json() if x["id"] == vid), None)
        assert found is not None
        assert found.get("is_published") == original_state

        # If we ended in True state, published_at should not be None
        if original_state is True:
            assert found.get("published_at") is not None, "published_at not stamped on publish"


# --------- Access codes: expiry + days_remaining + inactive path ---------

class TestAccessCodeExpiry:
    """Set expiry on TESTSTU1, verify days_remaining, then remove."""

    def _find_code_id(self, api_client, code_value):
        r = api_client.get(f"{BASE_URL}/api/access-codes", timeout=15)
        assert r.status_code == 200, r.text
        for c in r.json():
            if c.get("code") == code_value:
                return c["id"]
        pytest.skip(f"Code {code_value} not found; skipping expiry test")

    def test_set_expiry_30_days_and_verify_days_remaining(self, api_client):
        code_id = self._find_code_id(api_client, REGULAR_CODE)

        try:
            # Set 30-day expiry
            r = api_client.put(
                f"{BASE_URL}/api/access-codes/{code_id}/expiry",
                json={"days": 30},
                timeout=15,
            )
            assert r.status_code == 200, r.text
            assert r.json().get("expires_at") is not None

            # Release device so verify doesn't fail on DEVICE_BLOCKED
            api_client.put(f"{BASE_URL}/api/access-codes/{code_id}/release-device", timeout=15)

            # Verify returns days_remaining ~30
            v = api_client.post(
                f"{BASE_URL}/api/access-codes/verify",
                json={"code": REGULAR_CODE, "device_id": f"expiry-test-{uuid.uuid4()}"},
                timeout=15,
            )
            assert v.status_code == 200, v.text
            data = v.json()
            assert data.get("valid") is True
            days = data.get("days_remaining")
            assert isinstance(days, int), f"days_remaining not int: {days}"
            assert 28 <= days <= 30, f"days_remaining out of expected window: {days}"
        finally:
            # Cleanup: remove expiry (restore)
            api_client.put(
                f"{BASE_URL}/api/access-codes/{code_id}/expiry",
                json={"days": None},
                timeout=15,
            )
            # Release device again to leave in clean state
            api_client.put(f"{BASE_URL}/api/access-codes/{code_id}/release-device", timeout=15)

    def test_verify_after_expiry_removed_returns_null_days_remaining(self, api_client):
        code_id = self._find_code_id(api_client, REGULAR_CODE)
        # Ensure removed
        api_client.put(
            f"{BASE_URL}/api/access-codes/{code_id}/expiry",
            json={"days": None},
            timeout=15,
        )
        api_client.put(f"{BASE_URL}/api/access-codes/{code_id}/release-device", timeout=15)

        v = api_client.post(
            f"{BASE_URL}/api/access-codes/verify",
            json={"code": REGULAR_CODE, "device_id": f"expiry-null-{uuid.uuid4()}"},
            timeout=15,
        )
        assert v.status_code == 200, v.text
        assert v.json().get("days_remaining") is None

        # Cleanup: release device again
        api_client.put(f"{BASE_URL}/api/access-codes/{code_id}/release-device", timeout=15)


class TestAccountInactive:
    def test_inactive_code_returns_403_with_account_inactive(self, api_client):
        # Create a temp code
        create_payload = {
            "code": f"TEST_TMP_{uuid.uuid4().hex[:6].upper()}",
            "client_name": "TEST_ tmp inactive",
        }
        r = api_client.post(f"{BASE_URL}/api/access-codes", json=create_payload, timeout=15)
        assert r.status_code in (200, 201), r.text
        created = r.json()
        code_id = created["id"]

        try:
            # Toggle -> inactive
            tog = api_client.put(f"{BASE_URL}/api/access-codes/{code_id}/toggle", timeout=15)
            assert tog.status_code == 200, tog.text
            assert tog.json().get("is_active") is False

            # Verify -> 403 ACCOUNT_INACTIVE
            v = api_client.post(
                f"{BASE_URL}/api/access-codes/verify",
                json={"code": create_payload["code"], "device_id": "inactive-test-device"},
                timeout=15,
            )
            assert v.status_code == 403, v.text
            assert "ACCOUNT_INACTIVE" in (v.json().get("detail") or ""), v.text
        finally:
            # Delete temp code
            api_client.delete(f"{BASE_URL}/api/access-codes/{code_id}", timeout=15)

    def test_invalid_nonexistent_code_returns_401(self, api_client):
        v = api_client.post(
            f"{BASE_URL}/api/access-codes/verify",
            json={"code": f"NON_EXIST_{uuid.uuid4().hex[:8]}", "device_id": "x"},
            timeout=15,
        )
        assert v.status_code == 401, v.text


# --------- Video stream endpoint + durations > 0 ---------

class TestVideoStreamAndDurations:
    def test_all_videos_have_duration_greater_than_zero(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/videos", timeout=20)
        assert r.status_code == 200
        videos = r.json()
        # Only assert on videos that are done processing
        ready = [v for v in videos if not v.get("is_processing", False)]
        assert ready, "No ready videos found"
        zero_dur = [v["id"] for v in ready if not v.get("duration") or v["duration"] <= 0]
        assert not zero_dur, f"Videos with 0 duration: {zero_dur}"

    def test_stream_returns_video_mp4_and_206_on_range(self, api_client):
        r = api_client.get(f"{BASE_URL}/api/videos", timeout=20)
        videos = [v for v in r.json() if not v.get("is_processing", False)]
        assert videos
        vid = videos[0]["id"]

        # HEAD-like: request with Range
        s = requests.Session()
        r1 = s.get(
            f"{BASE_URL}/api/videos/{vid}/stream",
            headers={"Range": "bytes=0-1023"},
            timeout=20,
            stream=True,
        )
        try:
            assert r1.status_code in (200, 206), f"unexpected {r1.status_code}"
            ct = r1.headers.get("content-type", "")
            assert "video/mp4" in ct.lower() or "video" in ct.lower(), f"content-type={ct}"
            # Ensure some bytes come back
            chunk = next(r1.iter_content(chunk_size=512), b"")
            assert len(chunk) > 0
        finally:
            r1.close()
