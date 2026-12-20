"""The App Review seed creates working demo accounts with progress (offline, in-memory MongoDB)."""
import asyncio

from .offline_app import REVIEW_PW, app_client, login  # noqa: F401


def test_seed_creates_demo_accounts_with_progress(app_client):
    client, server = app_client
    import seed_review_demo
    s1 = asyncio.run(seed_review_demo.seed(server.db, "review-7kq4", log=lambda *_: None))
    s2 = asyncio.run(seed_review_demo.seed(server.db, "REVIEW-7KQ4", log=lambda *_: None))  # idempotent
    assert s1["student_code"] == s2["student_code"] == "REVIEW-7KQ4"
    assert s1["fresh_student_code"] == "REVIEW-7KQ4-0"
    assert s1["path_levels"] >= 1

    # both codes log in on several devices and never expire
    for code in ("REVIEW-7KQ4", "review-7kq4-0"):
        for dev in ("ipad-air", "iphone"):
            r = client.post("/api/access-codes/verify", json={"code": code, "device_id": dev})
            assert r.status_code == 200, r.text
            assert r.json()["days_remaining"] is None

    # the main code shows progress on the path, the fresh one does not
    lvl = client.get("/api/path-sections/student/REVIEW-7KQ4").json()["sections"][0]
    assert lvl["learned"] and lvl["quiz_best"] == 85 and lvl["pron"]
    lvl0 = client.get("/api/path-sections/student/REVIEW-7KQ4-0").json()["sections"][0]
    assert not lvl0["learned"] and lvl0["quiz_best"] == 0

    # the review admin sees both demo codes
    codes = [c["code"] for c in client.get("/api/access-codes", headers=login(client, REVIEW_PW)).json()]
    assert "REVIEW-7KQ4" in codes and "REVIEW-7KQ4-0" in codes
    assert sum(1 for c in codes if c == "REVIEW-7KQ4") == 1
