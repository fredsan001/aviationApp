"""One-off: reprocess existing .mov videos -> compressed .mp4, fix durations, regenerate thumbnails."""
import os, re, asyncio, subprocess
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
import imageio_ffmpeg

load_dotenv('/app/backend/.env')
FF = imageio_ffmpeg.get_ffmpeg_exe()
UP = '/app/backend/uploads'

def get_duration(path):
    r = subprocess.run([FF, '-i', path], capture_output=True, text=True)
    m = re.search(r'Duration:\s*(\d+):(\d+):(\d+\.?\d*)', r.stderr)
    return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3)) if m else 0

async def main():
    db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
    async for v in db.videos.find({}):
        fn = v.get('video_filename', '')
        path = os.path.join(UP, fn)
        if not os.path.exists(path):
            print(f"SKIP {v['title']}: file missing")
            continue
        updates = {}
        if fn.lower().endswith(('.mov', '.avi')):
            new_fn = os.path.splitext(fn)[0] + '.mp4'
            new_path = os.path.join(UP, new_fn)
            print(f"Converting {v['title']} ({fn}) ...")
            r = subprocess.run([FF, '-i', path, '-vf', 'scale=-2:720', '-c:v', 'libx264',
                                '-crf', '23', '-preset', 'fast', '-c:a', 'aac', '-b:a', '128k',
                                '-movflags', '+faststart', '-y', new_path],
                               capture_output=True, timeout=600)
            if r.returncode == 0 and os.path.exists(new_path) and os.path.getsize(new_path) > 1000:
                updates['video_filename'] = new_fn
                os.remove(path)
                path = new_path
                print(f"  -> {new_fn} ({os.path.getsize(new_path)//1024}KB)")
            else:
                print(f"  !! conversion FAILED: {r.stderr[-300:]}")
                continue
        dur = get_duration(path)
        if dur and abs(dur - (v.get('duration') or 0)) > 0.5:
            updates['duration'] = dur
            print(f"  duration: {dur:.1f}s")
        # Regenerate thumbnail
        thumb = os.path.join(UP, f"{v['id']}_thumb.jpg")
        subprocess.run([FF, '-i', path, '-ss', '00:00:01', '-vframes', '1',
                        '-vf', 'scale=320:-1', '-y', thumb], capture_output=True, timeout=60)
        if updates:
            await db.videos.update_one({'id': v['id']}, {'$set': updates})
            print(f"  DB updated: {list(updates.keys())}")
        else:
            print(f"OK {v['title']}: no changes needed")

asyncio.run(main())
