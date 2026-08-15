"""Iteration 8 backend tests: Emergent Object Storage restore + upload persistence + multi-category filter.

Covers:
- Object Storage restore path in resolve_video_file (rename local file, hit /stream, expect restore).
- Small MP4 upload writes storage_path to DB doc (auto_transcribe=false).
- GET /api/videos returns subtitle_count for the 5 real videos (13/3/9/6/12).
- Multi-category filter (?category=APP matches 'TWR comm' secondary; ?category=TWR returns 4).
"""
import os
import io
import time
import shutil
import subprocess
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("EXPO_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
UPLOADS_DIR = Path("/app/backend/uploads")

EXPECTED_SUB_COUNTS = {
    "TWR La Guardia": 13,
    "TWR Miami exe": 3,
    "IFR clearance GND Houston": 9,
    "TWR comm": 6,
    "TWR CTAF declaration": 12,
}


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Accept": "application/json"})
    return s


@pytest.fixture(scope="module")
def all_videos(api):
    r = api.get(f"{API}/videos", timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


# --------- Subtitle counts ---------
def test_get_videos_returns_expected_subtitle_counts(all_videos):
    assert len(all_videos) == 5, f"Expected 5 real videos, got {len(all_videos)}"
    got = {v["title"]: v.get("subtitle_count") for v in all_videos}
    for title, expected in EXPECTED_SUB_COUNTS.items():
        assert got.get(title) == expected, f"{title}: expected {expected}, got {got.get(title)}"


# --------- Multi-category filter ---------
def test_category_APP_matches_secondary_category(api):
    r = api.get(f"{API}/videos", params={"category": "APP"}, timeout=30)
    assert r.status_code == 200
    data = r.json()
    titles = [v["title"] for v in data]
    assert "TWR comm" in titles, f"Expected 'TWR comm' via secondary category APP, got {titles}"


def test_category_TWR_returns_four_videos(api):
    r = api.get(f"{API}/videos", params={"category": "TWR"}, timeout=30)
    assert r.status_code == 200
    titles = [v["title"] for v in r.json()]
    assert len(titles) == 4, f"Expected 4 videos for TWR, got {len(titles)}: {titles}"
    assert "TWR La Guardia" in titles, f"Expected 'TWR La Guardia' (primary=ADNORMAL SITUATIONS, secondary=TWR)"


# --------- Object Storage restore ---------
def test_object_storage_restore_on_missing_local_file(api, all_videos):
    """Rename local file so it 'disappears', hit /stream, verify 200/206 + local file restored."""
    # Pick first video that has storage_path AND an existing local file.
    target = None
    for v in all_videos:
        # Need full doc to see storage_path (not in listing projection). Fetch it.
        full = api.get(f"{API}/videos/{v['id']}", timeout=15).json()
        if full.get("storage_path"):
            local = UPLOADS_DIR / full["video_filename"]
            if local.exists():
                target = full
                break
    assert target is not None, "No video with storage_path AND local file found; migration incomplete."

    local = UPLOADS_DIR / target["video_filename"]
    backup = local.with_suffix(local.suffix + ".bak_test")
    original_size = local.stat().st_size

    # Move the local file away so the server thinks it's missing.
    shutil.move(str(local), str(backup))
    assert not local.exists()
    # Also make sure no self-heal fallback (same-stem different ext) is possible; remove any siblings.
    stem = local.stem
    siblings = [p for p in UPLOADS_DIR.glob(f"{stem}.*") if p != backup and p.suffix.lower() in {".mp4", ".mov", ".webm", ".avi"}]
    stashed = []
    for s in siblings:
        b = s.with_suffix(s.suffix + ".bak_test")
        shutil.move(str(s), str(b))
        stashed.append((s, b))

    try:
        # Trigger restore via /stream. Use a small Range to avoid downloading the whole file.
        r = api.get(f"{API}/videos/{target['id']}/stream",
                    headers={"Range": "bytes=0-1023"}, timeout=120)
        assert r.status_code in (200, 206), f"Expected 200/206, got {r.status_code}: {r.text[:200]}"
        assert r.headers.get("content-type", "").startswith("video/"), r.headers

        # Give server a beat to finish writing the restored file on disk.
        for _ in range(20):
            if local.exists() or any((UPLOADS_DIR / Path(target["storage_path"]).name).exists() for _ in [0]):
                break
            time.sleep(0.25)

        restored_expected_name = Path(target["storage_path"]).name
        restored_path = UPLOADS_DIR / restored_expected_name
        assert restored_path.exists(), f"Restored file not found at {restored_path}"
        assert restored_path.stat().st_size > 1000, "Restored file too small"

        # Confirm DB video_filename got updated to the restored name.
        after = api.get(f"{API}/videos/{target['id']}", timeout=15).json()
        assert after["video_filename"] == restored_expected_name, after["video_filename"]
    finally:
        # Restore original state:
        # - If restore succeeded and restored_path == backup target path, remove restored (we'll put backup back).
        try:
            if restored_path.exists() and restored_path.resolve() != backup.resolve():
                # Only remove restored if backup differs; otherwise keep backup and drop restored
                restored_path.unlink()
        except Exception:
            pass
        if backup.exists():
            shutil.move(str(backup), str(local))
        for s, b in stashed:
            if b.exists():
                shutil.move(str(b), str(s))
        # Ensure DB filename matches on-disk again
        current = api.get(f"{API}/videos/{target['id']}", timeout=15).json()
        if current["video_filename"] != local.name:
            # Restore DB pointer via PUT (video_filename isn't in VideoUpdate) — call the internal update by
            # letting resolve_video_file self-heal on next stream. Trigger it:
            api.get(f"{API}/videos/{target['id']}/stream", headers={"Range": "bytes=0-10"}, timeout=30)


# --------- Small MP4 upload -> storage_path in DB ---------
def _make_small_mp4(dest: Path):
    """Create a ~2s 160x120 MP4 with imageio_ffmpeg's lavfi testsrc."""
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ff, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=160x120:rate=15",
        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
        "-movflags", "+faststart",
        str(dest),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def test_upload_small_mp4_persists_storage_path(api, tmp_path):
    mp4 = tmp_path / "TEST_iter8_smoke.mp4"
    _make_small_mp4(mp4)
    assert mp4.stat().st_size > 1000

    with open(mp4, "rb") as f:
        files = {"file": ("TEST_iter8_smoke.mp4", f, "video/mp4")}
        data = {
            "title": "TEST_iter8_storage_path",
            "description": "iteration8 test upload",
            "category": "General",
            "auto_transcribe": "false",
        }
        r = api.post(f"{API}/videos", files=files, data=data, timeout=180)
    assert r.status_code in (200, 201), r.text
    vid = r.json()["id"]

    # Wait for processing (fast-path for MP4 should be <5s).
    storage_path = None
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            g = api.get(f"{API}/videos/{vid}", timeout=15).json()
            if not g.get("is_processing", False) and g.get("storage_path"):
                storage_path = g["storage_path"]
                break
            time.sleep(1)

        assert storage_path, f"storage_path not set on video {vid} after processing"
        assert storage_path.startswith("aeroenglish/videos/"), f"Unexpected storage_path: {storage_path}"
    finally:
        d = api.delete(f"{API}/videos/{vid}", timeout=30)
        assert d.status_code in (200, 204), f"cleanup failed: {d.text}"
