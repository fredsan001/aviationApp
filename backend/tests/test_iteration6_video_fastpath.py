"""
Iteration 6 backend tests:
- MP4 upload fast path (should process in ~2s if fast path exists, or under ~20s with veryfast transcode).
- resolve_video_file self-heal for stream + thumbnail endpoints when DB references a stale extension.
- Regression: the 5 pre-existing videos still stream (200/206) with duration > 0.

Cleanup: every video uploaded by these tests is DELETEd. Existing 5 real videos are never touched
(except for read-only GETs).
"""
import os
import time
import io
import subprocess
import pytest
import requests
import imageio_ffmpeg
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "test_database")
UPLOADS_DIR = "/app/backend/uploads"


@pytest.fixture(scope="module")
def mongo():
    client = MongoClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


@pytest.fixture(scope="module")
def sample_mp4(tmp_path_factory):
    """Generate a 3-second 320x240 MP4 with H.264+AAC using ffmpeg lavfi sources."""
    out = tmp_path_factory.mktemp("vids") / "TEST_sample.mp4"
    cmd = [
        FFMPEG, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-c:a", "aac", "-shortest",
        "-movflags", "+faststart",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True)
    assert proc.returncode == 0, f"ffmpeg failed: {proc.stderr.decode()[:400]}"
    assert out.exists() and out.stat().st_size > 0
    return str(out)


def _wait_processing(video_id, timeout=60):
    """Poll GET /api/videos/{id} until is_processing is false, or timeout."""
    start = time.time()
    while time.time() - start < timeout:
        r = requests.get(f"{API}/videos/{video_id}")
        if r.status_code == 200:
            v = r.json()
            if not v.get("is_processing", True):
                return v, time.time() - start
        time.sleep(0.5)
    return None, timeout


# --- FEATURE: MP4 fast path upload ---

class TestMp4FastPath:
    def test_upload_mp4_processes_fast_and_streams(self, sample_mp4):
        with open(sample_mp4, "rb") as f:
            files = {"file": ("TEST_sample.mp4", f, "video/mp4")}
            data = {"title": "TEST_iter6_fastpath", "description": "", "category": "General",
                    "categories": "[]", "auto_transcribe": "false"}
            t0 = time.time()
            r = requests.post(f"{API}/videos", files=files, data=data, timeout=60)
        upload_secs = time.time() - t0
        assert r.status_code == 200, r.text
        video_id = r.json()["id"]

        try:
            video, proc_secs = _wait_processing(video_id, timeout=60)
            assert video is not None, "video processing timed out"
            print(f"[fastpath] upload={upload_secs:.2f}s processing={proc_secs:.2f}s")
            # Not strictly < 10s since network overhead varies; assert < 30s and log.
            assert proc_secs < 30, f"Processing took too long: {proc_secs}s"
            assert video.get("duration", 0) > 0, f"duration not detected: {video}"

            # Stream
            s = requests.get(f"{API}/videos/{video_id}/stream", stream=True, timeout=30)
            assert s.status_code in (200, 206), s.status_code
            assert "video/mp4" in s.headers.get("content-type", "")

            # Range request 206
            s2 = requests.get(f"{API}/videos/{video_id}/stream",
                              headers={"Range": "bytes=0-1023"}, timeout=30)
            assert s2.status_code == 206
        finally:
            requests.delete(f"{API}/videos/{video_id}")


# --- FEATURE: stream + thumbnail self-heal ---

class TestSelfHeal:
    def test_stream_self_heals_stale_mov_filename(self, sample_mp4, mongo):
        with open(sample_mp4, "rb") as f:
            files = {"file": ("TEST_selfheal.mp4", f, "video/mp4")}
            data = {"title": "TEST_iter6_selfheal_stream", "description": "", "category": "General",
                    "categories": "[]", "auto_transcribe": "false"}
            r = requests.post(f"{API}/videos", files=files, data=data, timeout=60)
        assert r.status_code == 200, r.text
        video_id = r.json()["id"]

        try:
            video, _ = _wait_processing(video_id, timeout=60)
            assert video is not None
            real_name = video["video_filename"]
            assert real_name.endswith(".mp4")
            stale_name = real_name.rsplit(".", 1)[0] + ".mov"

            # File on disk with the stale .mov name must NOT exist
            assert not os.path.exists(os.path.join(UPLOADS_DIR, stale_name))

            # Point DB at the stale filename
            mongo.videos.update_one({"id": video_id}, {"$set": {"video_filename": stale_name}})

            # Stream must still return 200/206 video/mp4 (self-heal)
            s = requests.get(f"{API}/videos/{video_id}/stream", stream=True, timeout=30)
            assert s.status_code in (200, 206), f"self-heal failed: {s.status_code} {s.text[:200]}"
            assert "video/mp4" in s.headers.get("content-type", ""), s.headers.get("content-type")

            # DB doc must have been auto-corrected back to the real .mp4 filename
            doc = mongo.videos.find_one({"id": video_id})
            assert doc["video_filename"] == real_name, \
                f"DB not auto-corrected. got={doc['video_filename']} expected={real_name}"
        finally:
            requests.delete(f"{API}/videos/{video_id}")

    def test_thumbnail_self_heals_stale_mov_filename(self, sample_mp4, mongo):
        with open(sample_mp4, "rb") as f:
            files = {"file": ("TEST_selfheal_thumb.mp4", f, "video/mp4")}
            data = {"title": "TEST_iter6_selfheal_thumb", "description": "", "category": "General",
                    "categories": "[]", "auto_transcribe": "false"}
            r = requests.post(f"{API}/videos", files=files, data=data, timeout=60)
        assert r.status_code == 200, r.text
        video_id = r.json()["id"]

        try:
            video, _ = _wait_processing(video_id, timeout=60)
            assert video is not None
            real_name = video["video_filename"]
            stale_name = real_name.rsplit(".", 1)[0] + ".mov"

            # Nuke any pre-existing cached thumbnail so generation must happen from resolved file
            thumb_path = os.path.join(UPLOADS_DIR, f"{video_id}_thumb.jpg")
            if os.path.exists(thumb_path):
                os.remove(thumb_path)

            # Point DB at stale filename
            mongo.videos.update_one({"id": video_id}, {"$set": {"video_filename": stale_name}})

            t = requests.get(f"{API}/videos/{video_id}/thumbnail", timeout=30)
            assert t.status_code == 200, f"thumbnail self-heal failed: {t.status_code} {t.text[:200]}"
            ctype = t.headers.get("content-type", "")
            assert ctype.startswith("image/"), ctype
            assert len(t.content) > 0
        finally:
            requests.delete(f"{API}/videos/{video_id}")


# --- REGRESSION: existing 5 videos still stream ---

class TestExistingVideosRegression:
    def test_existing_videos_stream_with_duration(self):
        r = requests.get(f"{API}/videos", timeout=30)
        assert r.status_code == 200
        videos = r.json()
        # We care about non-processing, non-test videos. Filter out any TEST_ leftovers.
        real = [v for v in videos if not v.get("is_processing") and not v["title"].startswith("TEST_")]
        assert len(real) >= 5, f"expected >=5 real videos, got {len(real)}"

        failures = []
        for v in real[:10]:
            vid = v["id"]
            if not (v.get("duration", 0) > 0):
                failures.append((vid, v["title"], "duration<=0"))
                continue
            s = requests.get(f"{API}/videos/{vid}/stream",
                             headers={"Range": "bytes=0-1023"},
                             stream=True, timeout=30)
            if s.status_code not in (200, 206):
                failures.append((vid, v["title"], f"stream={s.status_code}"))
                continue
            if "video/" not in s.headers.get("content-type", ""):
                failures.append((vid, v["title"], f"ctype={s.headers.get('content-type')}"))
        assert not failures, f"regression failures: {failures}"
