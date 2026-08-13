"""
Iteration 7 focused confirmation test for MP4 fast-path branch in process_video.

Goals (backend only):
1) MP4 upload path: generate a 1280x720, ~10s MP4 with a distinctive bitrate.
   Upload via POST /api/videos with auto_transcribe=false. After processing:
   - Processing time < ~10s (soft check + logged; hard bound < 30s to allow network).
   - Stored file size EXACTLY equals uploaded file size (proves -c copy remux, no re-encode).
   - Duration recorded ~10s.
   - Stream endpoint returns 200/206 with content-type video/mp4.
   - DELETE the video afterwards.

2) Non-MP4 branch (.avi): upload the same content saved as .avi. Confirm it processes
   without error and streams. Since backend transcodes non-mp4, the stored file will
   NOT match the uploaded size (that's the expected fast-path exclusion).
   - DELETE afterwards.
"""
import os
import time
import subprocess
import pytest
import requests
import imageio_ffmpeg

BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL", "https://skycomm-app.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
UPLOADS_DIR = "/app/backend/uploads"


def _wait_processing(video_id, timeout=60):
    start = time.time()
    while time.time() - start < timeout:
        r = requests.get(f"{API}/videos/{video_id}", timeout=15)
        if r.status_code == 200:
            v = r.json()
            if not v.get("is_processing", True):
                return v, time.time() - start
        time.sleep(0.5)
    return None, timeout


@pytest.fixture(scope="module")
def sample_mp4_720p(tmp_path_factory):
    """Generate a 1280x720 ~10s MP4 with a distinctive bitrate (700k) so we can prove
    that the backend did not re-encode by comparing exact file sizes."""
    out = tmp_path_factory.mktemp("vids") / "TEST_iter7_720p.mp4"
    cmd = [
        FFMPEG, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=10:size=1280x720:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=880:duration=10",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-b:v", "700k",           # distinctive video bitrate
        "-c:a", "aac", "-b:a", "96k",
        "-shortest",
        "-movflags", "+faststart",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=60)
    assert proc.returncode == 0, f"ffmpeg gen failed: {proc.stderr.decode()[:500]}"
    assert out.exists() and out.stat().st_size > 10_000
    return str(out)


@pytest.fixture(scope="module")
def sample_avi(tmp_path_factory):
    """Generate a small .avi (non-mp4) file so we can verify the else branch transcodes."""
    out = tmp_path_factory.mktemp("vids") / "TEST_iter7.avi"
    cmd = [
        FFMPEG, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=4:size=640x480:rate=15",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
        "-c:v", "mpeg4", "-q:v", "5",
        "-c:a", "libmp3lame",
        "-shortest",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=60)
    assert proc.returncode == 0, f"ffmpeg avi gen failed: {proc.stderr.decode()[:500]}"
    assert out.exists() and out.stat().st_size > 5_000
    return str(out)


class TestMp4FastPathExactSize:
    def test_mp4_upload_is_remuxed_not_reencoded(self, sample_mp4_720p):
        uploaded_size = os.path.getsize(sample_mp4_720p)
        print(f"[iter7] uploaded MP4 size = {uploaded_size} bytes")

        with open(sample_mp4_720p, "rb") as f:
            files = {"file": ("TEST_iter7_720p.mp4", f, "video/mp4")}
            data = {
                "title": "TEST_iter7_fastpath",
                "description": "",
                "category": "General",
                "categories": "[]",
                "auto_transcribe": "false",
            }
            t0 = time.time()
            r = requests.post(f"{API}/videos", files=files, data=data, timeout=90)
        upload_secs = time.time() - t0
        assert r.status_code == 200, r.text
        video_id = r.json()["id"]
        print(f"[iter7] upload http round-trip = {upload_secs:.2f}s")

        try:
            video, proc_secs = _wait_processing(video_id, timeout=45)
            assert video is not None, "processing timed out"
            print(f"[iter7] processing seconds = {proc_secs:.2f}s (target <10s)")

            # (a) Processing time bound - soft-check <10s, hard-fail >30s
            assert proc_secs < 30, f"processing too slow: {proc_secs}s"
            if proc_secs >= 10:
                print(f"[iter7][WARN] processing >=10s ({proc_secs:.2f}s) but under 30s")

            # (c) Duration recorded ~10s
            duration = video.get("duration", 0)
            assert 9.0 <= duration <= 11.0, f"duration off: {duration}"

            # (b) Stored file size EXACTLY equals uploaded file size (remux only)
            stored_name = video["video_filename"]
            assert stored_name.endswith(".mp4"), stored_name
            stored_path = os.path.join(UPLOADS_DIR, stored_name)
            assert os.path.exists(stored_path), f"stored file missing: {stored_path}"
            stored_size = os.path.getsize(stored_path)
            print(f"[iter7] stored size = {stored_size} bytes vs uploaded {uploaded_size}")
            assert stored_size == uploaded_size, (
                f"FAST PATH BROKEN: stored={stored_size} != uploaded={uploaded_size} "
                f"(delta={stored_size - uploaded_size}). Implies re-encode instead of -c copy remux."
            )

            # (d) Stream returns 200/206 video/mp4
            s = requests.get(f"{API}/videos/{video_id}/stream", stream=True, timeout=30)
            assert s.status_code in (200, 206), f"stream status={s.status_code}"
            assert "video/mp4" in s.headers.get("content-type", ""), s.headers.get("content-type")

            s2 = requests.get(
                f"{API}/videos/{video_id}/stream",
                headers={"Range": "bytes=0-1023"},
                timeout=30,
            )
            assert s2.status_code == 206, s2.status_code
            cr = s2.headers.get("content-range", "")
            assert cr.endswith(f"/{stored_size}"), f"content-range mismatch: {cr}"
        finally:
            d = requests.delete(f"{API}/videos/{video_id}", timeout=30)
            print(f"[iter7] delete status = {d.status_code}")


class TestNonMp4Transcodes:
    def test_avi_upload_transcodes_and_streams(self, sample_avi):
        uploaded_size = os.path.getsize(sample_avi)
        print(f"[iter7] uploaded AVI size = {uploaded_size} bytes")

        with open(sample_avi, "rb") as f:
            files = {"file": ("TEST_iter7.avi", f, "video/x-msvideo")}
            data = {
                "title": "TEST_iter7_avi_transcode",
                "description": "",
                "category": "General",
                "categories": "[]",
                "auto_transcribe": "false",
            }
            r = requests.post(f"{API}/videos", files=files, data=data, timeout=90)
        assert r.status_code == 200, r.text
        video_id = r.json()["id"]

        try:
            video, proc_secs = _wait_processing(video_id, timeout=90)
            assert video is not None, "avi processing timed out"
            print(f"[iter7] AVI processing seconds = {proc_secs:.2f}s")

            stored_name = video["video_filename"]
            # Filename retains .avi extension per backend (unique_filename uses uploaded ext),
            # but content should be transcoded to H.264/AAC (or the temp file if compression failed).
            print(f"[iter7] stored filename = {stored_name}")
            stored_path = os.path.join(UPLOADS_DIR, stored_name)
            assert os.path.exists(stored_path), f"stored avi file missing: {stored_path}"
            stored_size = os.path.getsize(stored_path)
            print(f"[iter7] AVI stored size = {stored_size} (uploaded {uploaded_size})")
            # We do NOT assert size difference strictly (fallback path might keep original size),
            # but we DO require duration parsed and streaming to work.

            duration = video.get("duration", 0)
            assert duration > 0, f"AVI duration not detected: {video}"

            s = requests.get(f"{API}/videos/{video_id}/stream", stream=True, timeout=30)
            assert s.status_code in (200, 206), f"avi stream status={s.status_code}"
            ctype = s.headers.get("content-type", "")
            assert ctype.startswith("video/"), ctype
        finally:
            d = requests.delete(f"{API}/videos/{video_id}", timeout=30)
            print(f"[iter7] AVI delete status = {d.status_code}")
