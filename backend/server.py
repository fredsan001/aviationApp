from fastapi import FastAPI, APIRouter, HTTPException, UploadFile, File, Form, BackgroundTasks, Request, Depends
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from fastapi.responses import StreamingResponse, Response, HTMLResponse
import os
import re
import logging
import json
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from datetime import datetime, timedelta
import base64
import aiofiles
import asyncio
import time

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create uploads directory
UPLOADS_DIR = ROOT_DIR / 'uploads'
UPLOADS_DIR.mkdir(exist_ok=True)

# Create the main app without a prefix
app = FastAPI()

# ---------------- Usage limits (protects the paid AI/voice APIs and the code login) ----------------
# In-memory sliding windows. Keys use the simulator session or the student code when the URL has one
# (a whole flight school behind one Wi-Fi is not one user), otherwise the client IP. A global hourly
# ceiling per group protects the OpenAI / ElevenLabs / Azure bill even if someone rotates IPs.
import collections as _collections

_RATE_RULES = [
    # (group, method, path regex, key source, limit, window seconds)
    ("login", "POST", re.compile(r"^/api/access-codes/(verify|change-own)$"), "ip", 30, 600),
    ("session", "POST", re.compile(r"^/api/atc/trainer/sessions$"), "ip", 30, 600),
    ("ai", "POST", re.compile(r"^/api/atc/trainer/sessions/([^/]+)/(transmit|radio-clip|advisory|nudge|clearance|finish|stat)$"), "g1", 300, 600),
    ("ai", "POST", re.compile(r"^/api/path-sections/[^/]+/(?:pronunciation|audio-eval)/([^/]+)$"), "g1", 120, 600),
    ("ai", "POST", re.compile(r"^/api/listening-test/evaluate/([^/]+)$"), "g1", 120, 600),
    ("ai", "POST", re.compile(r"^/api/(transcribe-audio|atc/simulate|atc/evaluate|atc/trainer/stt|videos/[^/]+/translate-subtitles)$"), "ip", 200, 600),
    ("tts", "GET", re.compile(r"^/api/(path/phrase-audio|path/exchange-audio|atc/initial-contact/[^/]+|atc/trainer/sessions/[^/]+/atis)$"), "ip", 400, 600),
]
_RATE_GLOBAL = {"ai": 5000, "tts": 10000, "session": 1500}  # per hour, all clients together
_rate_hits: dict = _collections.defaultdict(_collections.deque)

def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for") or ""
    return (fwd.split(",")[0].strip() or (request.client.host if request.client else "")) or "?"

def _rate_take(key: str, limit: int, window: int, now: float) -> bool:
    q = _rate_hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True

@app.middleware("http")
async def usage_limits(request: Request, call_next):
    path, method = request.url.path, request.method
    for group, m, rx, src, limit, window in _RATE_RULES:
        if m != method:
            continue
        mo = rx.match(path)
        if not mo:
            continue
        now = time.time()
        who = mo.group(1).upper() if src == "g1" else _client_ip(request)
        if not _rate_take(f"{group}|{who}", limit, window, now) or \
                (group in _RATE_GLOBAL and not _rate_take(f"global|{group}", _RATE_GLOBAL[group], 3600, now)):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=429, headers={"Retry-After": "60"},
                                content={"detail": "RATE_LIMIT: Demasiadas solicitudes seguidas. Espera unos minutos e inténtalo de nuevo."})
        if len(_rate_hits) > 50000:  # forget idle keys
            for k in [k for k, q in _rate_hits.items() if not q or now - q[-1] > 3600]:
                _rate_hits.pop(k, None)
        break
    return await call_next(request)

# Portable ffmpeg binary (bundled via imageio-ffmpeg, works after forks/deploys)
import imageio_ffmpeg
FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()

# ============ Emergent Object Storage (persistent video storage) ============
import requests as _requests
from starlette.concurrency import run_in_threadpool

STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY")
STORAGE_APP_NAME = "aeroenglish"
_storage_key = None

def init_storage():
    """Call once; idempotent. Returns reusable storage_key."""
    global _storage_key
    if _storage_key:
        return _storage_key
    resp = _requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_KEY}, timeout=30)
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    return _storage_key

def _put_object(path: str, data: bytes, content_type: str) -> dict:
    global _storage_key
    key = init_storage()
    resp = _requests.put(
        f"{STORAGE_URL}/objects/{path}",
        headers={"X-Storage-Key": key, "Content-Type": content_type},
        data=data, timeout=300
    )
    if resp.status_code == 503:
        # Stale storage key: reset and retry once
        _storage_key = None
        key = init_storage()
        resp = _requests.put(
            f"{STORAGE_URL}/objects/{path}",
            headers={"X-Storage-Key": key, "Content-Type": content_type},
            data=data, timeout=300
        )
    resp.raise_for_status()
    return resp.json()

def _get_object(path: str) -> bytes:
    global _storage_key
    key = init_storage()
    resp = _requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=120)
    if resp.status_code == 503:
        _storage_key = None
        key = init_storage()
        resp = _requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=120)
    resp.raise_for_status()
    return resp.content

async def upload_file_to_storage(local_path: str, filename: str, content_type: str):
    """Upload a processed file to persistent object storage. Returns storage path or None."""
    def _do():
        with open(local_path, 'rb') as f:
            data = f.read()
        return _put_object(f"{STORAGE_APP_NAME}/videos/{filename}", data, content_type)
    try:
        result = await run_in_threadpool(_do)
        return result["path"]
    except Exception as e:
        logger.error(f"Object storage upload failed for {filename}: {e}")
        return None

@app.on_event("startup")
async def startup_init_storage():
    # Warm up object storage WITHOUT blocking startup: the server must accept
    # connections immediately so the health check passes (avoids restart loop).
    # Storage also self-initializes on demand on first upload/playback.
    async def _warm_storage():
        try:
            await run_in_threadpool(init_storage)
            logger.info("Object storage initialized")
        except Exception as e:
            logger.warning(f"Object storage init failed (will retry on demand): {e}")

    asyncio.create_task(_warm_storage())


@app.on_event("startup")
async def startup_seed_review_demo():
    """SEED_REVIEW_DEMO=true + REVIEW_DEMO_CODE: make sure the App Review demo data exists
    (idempotent; see seed_review_demo.py). Lets you seed production without a shell."""
    if (os.environ.get("SEED_REVIEW_DEMO") or "").strip().lower() not in ("1", "true", "yes"):
        return
    try:
        import seed_review_demo
        summary = await seed_review_demo.seed(db, os.environ.get("REVIEW_DEMO_CODE", ""), log=logger.info)
        logger.info(f"Review demo data ready: {summary}")
    except (Exception, SystemExit) as e:
        logger.warning(f"Review demo seed skipped: {e}")

@app.get("/health")
async def health_check():
    return {"status": "ok"}

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

@api_router.get("/health")
async def api_health_check():
    return {"status": "ok"}

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============== Models ==============

class Subtitle(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    start_time: float  # seconds
    end_time: float  # seconds
    text: str

class Video(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str = ""
    category: str = "General"
    video_filename: str  # Stored filename
    duration: float = 0  # seconds
    subtitles: List[Subtitle] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    is_processing: bool = False
    is_published: bool = True
    published_at: Optional[datetime] = None
    processing_status: str = ""
    categories: List[str] = []  # Multiple categories support

class VideoCreate(BaseModel):
    title: str
    description: str = ""
    category: str = "General"
    categories: List[str] = []

class VideoUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    categories: Optional[List[str]] = None
    subtitles: Optional[List[dict]] = None

class SubtitleCreate(BaseModel):
    start_time: float
    end_time: float
    text: str

class AccessCode(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    code: str
    client_name: str
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    registered_device_id: Optional[str] = None
    device_registered_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    student_email: Optional[str] = None
    student_phone: Optional[str] = None
    student_notes: Optional[str] = None
    student_full_name: Optional[str] = None
    is_demo: bool = False

class AccessCodeCreate(BaseModel):
    client_name: str
    code: Optional[str] = None  # If not provided, will be auto-generated
    expires_at: Optional[datetime] = None

class AccessCodeVerify(BaseModel):
    code: str
    device_id: Optional[str] = None  # Unique device identifier

class Category(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str = ""
    order: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)

class CategoryCreate(BaseModel):
    name: str
    description: str = ""
    order: int = 0

class UserProgress(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    access_code: str
    video_id: str
    watched_count: int = 0
    last_position: float = 0
    is_favorite: bool = False
    completed: bool = False
    ready_for_evaluation: bool = False
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class UserProgressUpdate(BaseModel):
    watched_count: Optional[int] = None
    last_position: Optional[float] = None
    is_favorite: Optional[bool] = None
    completed: Optional[bool] = None
    ready_for_evaluation: Optional[bool] = None

# ============== Helper Functions ==============

def serialize_doc(doc):
    """Convert MongoDB document to JSON-serializable format"""
    if doc is None:
        return None
    if isinstance(doc, list):
        return [serialize_doc(d) for d in doc]
    if isinstance(doc, dict):
        result = {}
        for key, value in doc.items():
            if key == '_id':
                continue  # Skip MongoDB _id field
            elif hasattr(value, 'isoformat'):  # datetime
                result[key] = value.isoformat()
            elif isinstance(value, list):
                result[key] = serialize_doc(value)
            elif isinstance(value, dict):
                result[key] = serialize_doc(value)
            else:
                result[key] = value
        return result
    return doc

def generate_access_code():
    """Generate a unique access code (no 0/O/1/I so it is easy to read and type)"""
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return ''.join(secrets.choice(alphabet) for _ in range(8))

ACCESS_CODE_RE = re.compile(r"[A-Z0-9-]{4,20}")

def normalize_code(raw: Optional[str]) -> str:
    """Codes are compared without spaces and in upper case: what the student types on any
    keyboard (iPad hardware keyboard, autocorrect, a pasted code with a trailing space) must match."""
    return re.sub(r"\s+", "", raw or "").upper()

async def find_access_code(raw: Optional[str]):
    """Find a code by what the student typed. Codes saved before normalisation (lower case or with
    spaces) are still found, so old accounts keep working."""
    norm = normalize_code(raw)
    if not norm or len(norm) > 40:
        return None
    doc = await db.access_codes.find_one({"code": norm})
    if doc:
        return doc
    pattern = "^\\s*" + "\\s*".join(re.escape(c) for c in norm) + "\\s*$"
    return await db.access_codes.find_one({"code": {"$regex": pattern, "$options": "i"}})

def _naive_utc(dt):
    """Mongo returns naive UTC datetimes; codes created with an ISO date carrying a timezone may not."""
    if dt is not None and getattr(dt, "tzinfo", None) is not None:
        from datetime import timezone
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

# Every collection that stores data under a student's access code (re-keyed on code change,
# wiped on account deletion).
STUDENT_DATA_COLLECTIONS = ("user_progress", "listening_test_results", "login_history",
                            "path_practice", "path_eval_results", "atc_attempts_v2")

async def compress_video(input_path: str, output_path: str, video_id: str) -> bool:
    """Compress video to 720p resolution with optimized settings"""
    try:
        await db.videos.update_one(
            {"id": video_id},
            {"$set": {"processing_status": "Compressing video...", "processing_progress": 5}}
        )
        
        # Compress to 720p, use H.264 codec with reasonable quality
        # -crf 23 is good quality, -preset fast is reasonable speed
        process = await asyncio.create_subprocess_exec(
            FFMPEG_PATH, '-i', input_path,
            '-vf', 'scale=-2:720',  # Scale to 720p height, maintain aspect ratio
            '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p',  # Standard range for maximum browser/iOS compatibility
            '-crf', '23',
            '-preset', 'veryfast',
            '-c:a', 'aac',
            '-b:a', '128k',
            '-movflags', '+faststart',  # Enable streaming
            '-y', output_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        if process.returncode != 0:
            logger.error(f"Video compression failed: {stderr.decode()[:200]}")
            return False
        
        return os.path.exists(output_path)
    except Exception as e:
        logger.error(f"Video compression error: {e}")
        return False

async def transcribe_video_audio(video_id: str, video_path: str):
    """Background task to transcribe video audio using OpenAI Whisper"""
    try:
        logger.info(f"Starting transcription for video {video_id}")
        
        # Update status to processing
        await db.videos.update_one(
            {"id": video_id},
            {"$set": {"is_processing": True, "processing_status": "Extracting audio...", "processing_progress": 10}}
        )
        
        # Extract audio from video using ffmpeg
        audio_path = str(video_path).replace('.mp4', '.mp3').replace('.mov', '.mp3').replace('.webm', '.mp3')
        if audio_path == video_path:
            audio_path = video_path + '.mp3'
        
        # Use ffmpeg to extract audio
        process = await asyncio.create_subprocess_exec(
            FFMPEG_PATH, '-i', video_path, '-vn', '-acodec', 'libmp3lame', '-y', audio_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        if process.returncode != 0:
            raise Exception(f"FFmpeg audio extraction failed: {stderr.decode()[:200]}")
        
        if not os.path.exists(audio_path):
            raise Exception("Failed to extract audio from video")
        
        await db.videos.update_one(
            {"id": video_id},
            {"$set": {"processing_status": "Transcribing with AI...", "processing_progress": 40}}
        )
        
        # Transcribe using OpenAI Whisper
        from emergentintegrations.llm.openai import OpenAISpeechToText
        
        stt = OpenAISpeechToText(api_key=os.getenv("EMERGENT_LLM_KEY"))
        
        with open(audio_path, "rb") as audio_file:
            response = await stt.transcribe(
                file=audio_file,
                model="whisper-1",
                response_format="verbose_json",
                language="en",
                prompt="This is aviation radio communication in English. Include technical aviation terminology.",
                timestamp_granularities=["word", "segment"]
            )
        
        # Parse subtitles: prefer word-level timestamps to build short 3-6 second segments
        subtitles = []
        words = getattr(response, 'words', None)
        if words:
            chunk_words = []
            chunk_start = None
            for w in words:
                w_start = w.start if hasattr(w, 'start') else w.get('start', 0)
                w_end = w.end if hasattr(w, 'end') else w.get('end', 0)
                w_text = w.word if hasattr(w, 'word') else w.get('word', '')
                if chunk_start is None:
                    chunk_start = w_start
                chunk_words.append(w_text)
                chunk_dur = w_end - chunk_start
                ends_clause = w_text.strip().endswith(('.', '?', '!', ','))
                # Close chunk at 6s max, or at 3s+ on natural pauses
                if chunk_dur >= 6 or (chunk_dur >= 3 and ends_clause):
                    subtitles.append(Subtitle(
                        start_time=chunk_start,
                        end_time=w_end,
                        text=' '.join(chunk_words).replace('  ', ' ').strip()
                    ).dict())
                    chunk_words = []
                    chunk_start = None
            if chunk_words:
                last_end = words[-1].end if hasattr(words[-1], 'end') else words[-1].get('end', 0)
                subtitles.append(Subtitle(
                    start_time=chunk_start or 0,
                    end_time=last_end,
                    text=' '.join(chunk_words).replace('  ', ' ').strip()
                ).dict())
        elif hasattr(response, 'segments') and response.segments:
            for segment in response.segments:
                subtitle = Subtitle(
                    start_time=segment.start if hasattr(segment, 'start') else segment.get('start', 0),
                    end_time=segment.end if hasattr(segment, 'end') else segment.get('end', 0),
                    text=segment.text if hasattr(segment, 'text') else segment.get('text', '')
                )
                subtitles.append(subtitle.dict())
        else:
            # If no segments, create a single subtitle with the full text
            subtitles.append(Subtitle(
                start_time=0,
                end_time=60,  # Default
                text=response.text if hasattr(response, 'text') else str(response)
            ).dict())
        
        # Update video with subtitles
        await db.videos.update_one(
            {"id": video_id},
            {
                "$set": {
                    "subtitles": subtitles,
                    "is_processing": False,
                    "processing_status": "Completed",
                    "processing_progress": 100
                }
            }
        )
        
        # Clean up audio file
        if os.path.exists(audio_path):
            os.remove(audio_path)
        
        logger.info(f"Transcription completed for video {video_id}")
        
    except Exception as e:
        logger.error(f"Transcription failed for video {video_id}: {str(e)}")
        await db.videos.update_one(
            {"id": video_id},
            {
                "$set": {
                    "is_processing": False,
                    "processing_status": f"Error: {str(e)}"
                }
            }
        )

# ============== API Routes ==============

@api_router.get("/")
async def root():
    return {"message": "AeroEnglish API - Aviation Communication Learning Platform"}

# ------------ Admin Auth (Simple) ------------

ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]  # Required from environment - no default fallback
# Optional second password for App Review / demos: sees the admin panel with demo data only,
# can create demo student codes, cannot change content or see real students.
REVIEW_ADMIN_PASSWORD = (os.environ.get("REVIEW_ADMIN_PASSWORD") or "").strip()
ADMIN_TOKEN_TTL = 30 * 24 * 3600
_login_failures: dict = {}  # ip -> [timestamps] (simple brute-force brake)

import hmac as _hmac
import hashlib as _hashlib

def _token_sig(role: str, exp: int) -> str:
    # Signed with the admin password: changing the password signs everyone out.
    return _hmac.new(ADMIN_PASSWORD.encode(), f"admin-token|{role}|{exp}".encode(), _hashlib.sha256).hexdigest()

def make_admin_token(role: str) -> str:
    exp = int(time.time()) + ADMIN_TOKEN_TTL
    return f"{role}.{exp}.{_token_sig(role, exp)}"

def admin_role_from_request(request: Request) -> Optional[str]:
    token = request.headers.get("x-admin-token") or ""
    parts = token.split(".")
    if len(parts) != 3 or parts[0] not in ("admin", "review") or not parts[1].isdigit():
        return None
    role, exp = parts[0], int(parts[1])
    if exp < time.time() or not _hmac.compare_digest(parts[2], _token_sig(role, exp)):
        return None
    if role == "review" and not REVIEW_ADMIN_PASSWORD:
        return None
    return role

async def require_admin(request: Request) -> str:
    """Any admin session (full admin or the read-only review account)."""
    role = admin_role_from_request(request)
    if not role:
        raise HTTPException(status_code=401, detail="ADMIN_AUTH: Tu sesión de administrador venció. Vuelve a entrar.")
    return role

async def require_full_admin(request: Request) -> str:
    role = await require_admin(request)
    if role != "admin":
        raise HTTPException(status_code=403, detail="REVIEW_READONLY: La cuenta de revisión es de solo lectura: no puede cambiar el contenido.")
    return role

class AdminLogin(BaseModel):
    password: str

@api_router.post("/admin/login")
async def admin_login(login: AdminLogin, request: Request):
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "") or "?").split(",")[0].strip()
    now = time.time()
    recent = [t for t in _login_failures.get(ip, []) if now - t < 900]
    if len(recent) >= 10:
        raise HTTPException(status_code=429, detail="Demasiados intentos. Espera 15 minutos e inténtalo de nuevo.")
    pw = login.password or ""
    role = None
    if _hmac.compare_digest(pw.encode(), ADMIN_PASSWORD.encode()):
        role = "admin"
    elif REVIEW_ADMIN_PASSWORD and _hmac.compare_digest(pw.encode(), REVIEW_ADMIN_PASSWORD.encode()):
        role = "review"
    if role:
        _login_failures.pop(ip, None)
        return {"success": True, "message": "Admin authenticated", "role": role, "token": make_admin_token(role)}
    _login_failures[ip] = recent + [now]
    raise HTTPException(status_code=401, detail="Contraseña de administrador incorrecta")

@api_router.get("/admin/session")
async def admin_session(role: str = Depends(require_admin)):
    return {"role": role}

async def _demo_codes() -> List[str]:
    return [c["code"] for c in await db.access_codes.find({"is_demo": True}, {"code": 1}).to_list(500)]

async def _guard_code(role: str, code_id: str):
    """The review account only touches demo codes; real students are invisible to it."""
    if role == "review":
        doc = await db.access_codes.find_one({"id": code_id}, {"is_demo": 1})
        if not doc or not doc.get("is_demo"):
            raise HTTPException(status_code=404, detail="Access code not found")

# ------------ Categories ------------

@api_router.post("/categories", dependencies=[Depends(require_full_admin)], response_model=Category)
async def create_category(category: CategoryCreate):
    category_obj = Category(**category.dict())
    await db.categories.insert_one(category_obj.dict())
    return category_obj

@api_router.get("/categories", response_model=List[Category])
async def get_categories():
    categories = await db.categories.find().sort("order", 1).to_list(100)
    # Ensure all categories have an order field
    result = []
    for idx, cat in enumerate(categories):
        cat_data = {**cat}
        if "order" not in cat_data or cat_data["order"] is None:
            cat_data["order"] = idx
        result.append(Category(**cat_data))
    return result

class CategoryOrderUpdate(BaseModel):
    categories: List[dict]  # List of {id, order}

# IMPORTANT: This route MUST be defined BEFORE the dynamic /{category_id} route
@api_router.put("/categories/order", dependencies=[Depends(require_full_admin)])
async def update_category_order(data: CategoryOrderUpdate):
    """Update the order of all categories"""
    for cat in data.categories:
        await db.categories.update_one(
            {"id": cat["id"]},
            {"$set": {"order": cat["order"]}}
        )
    return {"message": "Category order updated"}

@api_router.delete("/categories/{category_id}", dependencies=[Depends(require_full_admin)])
async def delete_category(category_id: str):
    result = await db.categories.delete_one({"id": category_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    return {"message": "Category deleted"}

@api_router.put("/categories/{category_id}", dependencies=[Depends(require_full_admin)])
async def update_category(category_id: str, data: dict):
    """Update a category's name and description"""
    update_data = {}
    if "name" in data:
        update_data["name"] = data["name"]
    if "description" in data:
        update_data["description"] = data["description"]
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No data to update")
    
    result = await db.categories.update_one(
        {"id": category_id},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    
    updated = await db.categories.find_one({"id": category_id})
    return Category(**updated)

# ------------ Videos ------------

@api_router.post("/videos", dependencies=[Depends(require_full_admin)])
async def create_video(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    description: str = Form(""),
    category: str = Form("General"),
    categories: str = Form("[]"),  # JSON string of categories array
    auto_transcribe: str = Form("true"),
    file: UploadFile = File(...)
):
    """Upload a video with optional automatic transcription"""
    
    # Parse categories from JSON string
    try:
        categories_list = json.loads(categories) if categories else []
    except:
        categories_list = [category] if category else []
    
    # Ensure at least one category
    if not categories_list and category:
        categories_list = [category]
    
    # Parse auto_transcribe as boolean
    should_transcribe = auto_transcribe.lower() in ['true', '1', 'yes']
    
    # Validate file type - be more flexible with content types
    allowed_types = ['video/mp4', 'video/webm', 'video/quicktime', 'video/x-msvideo', 'application/octet-stream']
    allowed_extensions = ['.mp4', '.webm', '.mov', '.avi']
    
    file_ext = os.path.splitext(file.filename or '')[1].lower()
    content_type_valid = file.content_type in allowed_types
    extension_valid = file_ext in allowed_extensions
    
    if not (content_type_valid or extension_valid):
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid file type. Allowed: mp4, webm, mov, avi. Got: {file.content_type}, ext: {file_ext}"
        )
    
    # Use extension to determine actual type if content_type is generic
    if file_ext == '':
        file_ext = '.mp4'  # Default
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = UPLOADS_DIR / unique_filename
    temp_path = UPLOADS_DIR / f"temp_{unique_filename}"
    
    # Save file temporarily first
    async with aiofiles.open(temp_path, 'wb') as out_file:
        content = await file.read()
        await out_file.write(content)
    
    # Create video record early to track progress
    video_id = str(uuid.uuid4())
    video = Video(
        id=video_id,
        title=title,
        description=description,
        category=category,
        categories=categories_list,
        video_filename=unique_filename,
        duration=0,
        is_processing=True,
        processing_status="Compressing video...",
        processing_progress=0
    )
    await db.videos.insert_one(video.dict())
    
    # Compress video in background
    async def process_video():
        try:
            if file_ext == '.mp4':
                # MP4 FAST PATH: no re-encoding, just optimize for streaming (takes seconds).
                # Recommended upload format: MP4 (H.264 + AAC), 1280x720.
                await db.videos.update_one(
                    {"id": video_id},
                    {"$set": {"processing_status": "Preparando video (sin compresión)...", "processing_progress": 20}}
                )
                proc = await asyncio.create_subprocess_exec(
                    FFMPEG_PATH, '-i', str(temp_path),
                    '-c', 'copy', '-movflags', '+faststart',
                    '-y', str(file_path),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                await proc.communicate()
                if proc.returncode == 0 and file_path.exists() and os.path.getsize(str(file_path)) > 1000:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                else:
                    # Remux failed - keep original file as-is
                    import shutil
                    shutil.move(str(temp_path), str(file_path))
            else:
                # Non-MP4 (.mov/.avi/.webm): full transcode to H.264/AAC 720p
                compressed = await compress_video(str(temp_path), str(file_path), video_id)
                
                if compressed:
                    # Remove temp file
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                else:
                    # If compression failed, just rename temp file
                    import shutil
                    shutil.move(str(temp_path), str(file_path))
            
            # Persist to Object Storage (survives redeploys/pod restarts)
            storage_path = await upload_file_to_storage(str(file_path), unique_filename, 'video/mp4')
            if storage_path:
                await db.videos.update_one({"id": video_id}, {"$set": {"storage_path": storage_path}})
            else:
                logger.warning(f"Video {video_id} kept on local disk only (storage upload failed)")
            
            # Get video duration (parse from ffmpeg output; ffprobe not bundled)
            duration = 0
            try:
                result = await asyncio.create_subprocess_exec(
                    FFMPEG_PATH, '-i', str(file_path),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                _, stderr = await result.communicate()
                import re as _re
                m = _re.search(r'Duration:\s*(\d+):(\d+):(\d+\.?\d*)', stderr.decode())
                if m:
                    duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            except Exception as e:
                logger.warning(f"Could not get video duration: {e}")
            
            # Update video record
            await db.videos.update_one(
                {"id": video_id},
                {"$set": {"duration": duration}}
            )
            
            # Start transcription if requested
            if should_transcribe:
                await transcribe_video_audio(video_id, str(file_path))
            else:
                await db.videos.update_one(
                    {"id": video_id},
                    {"$set": {"is_processing": False, "processing_status": "", "processing_progress": 100}}
                )
        except Exception as e:
            logger.error(f"Video processing error: {e}")
            await db.videos.update_one(
                {"id": video_id},
                {"$set": {"is_processing": False, "processing_status": f"Error: {str(e)}", "processing_progress": 0}}
            )
    
    background_tasks.add_task(process_video)
    
    return video.dict()

@api_router.get("/videos", response_model=List[dict])
async def get_videos(category: Optional[str] = None):
    query = {}
    if category:
        # Match videos whose primary category OR any additional category matches
        query = {"$or": [{"category": category}, {"categories": category}]}
    # Use projection to fetch only necessary fields for listing (+ computed subtitle_count)
    projection = {
        "id": 1, "title": 1, "description": 1, "category": 1, "categories": 1,
        "duration": 1, "created_at": 1, "is_processing": 1, "processing_status": 1,
        "is_published": 1, "published_at": 1,
        "processing_progress": 1, "transcription_status": 1,
        "subtitle_count": 1, "_id": 0
    }
    pipeline = [
        {"$match": query},
        {"$addFields": {"subtitle_count": {"$size": {"$ifNull": ["$subtitles", []]}}}},
        {"$project": projection},
        {"$sort": {"created_at": -1}},
        {"$limit": 500},
    ]
    videos = await db.videos.aggregate(pipeline).to_list(500)
    lesson_ids = set(await db.path_sections.distinct("intro_video_id")) - {"", None}
    # Normalize legacy docs that predate the publish feature
    for v in videos:
        v.setdefault("is_published", True)
        v.setdefault("published_at", None)
        v["is_lesson"] = v.get("id") in lesson_ids
    return serialize_doc(videos)

@api_router.get("/videos/{video_id}")
async def get_video(video_id: str):
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return serialize_doc(video)

@api_router.put("/videos/{video_id}", dependencies=[Depends(require_full_admin)])
async def update_video(video_id: str, update: VideoUpdate):
    update_data = {k: v for k, v in update.dict().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No update data provided")
    
    result = await db.videos.update_one({"id": video_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Video not found")
    
    video = await db.videos.find_one({"id": video_id})
    return serialize_doc(video)

@api_router.delete("/videos/{video_id}", dependencies=[Depends(require_full_admin)])
async def delete_video(video_id: str):
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    # Delete file
    file_path = UPLOADS_DIR / video['video_filename']
    if file_path.exists():
        os.remove(file_path)
    
    await db.videos.delete_one({"id": video_id})
    return {"message": "Video deleted"}

@api_router.put("/videos/{video_id}/toggle-publish", dependencies=[Depends(require_full_admin)])
async def toggle_video_publish(video_id: str):
    """Admin: hide/publish a video for students. Publishing stamps published_at (used for 'new' badge)."""
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    new_state = not video.get('is_published', True)
    update = {"is_published": new_state}
    if new_state:
        update["published_at"] = datetime.utcnow()
    await db.videos.update_one({"id": video_id}, {"$set": update})
    return {"is_published": new_state}

async def resolve_video_file(video: dict):
    """Return the on-disk file for a video, self-healing stale filenames
    (e.g. DB points to .mov but only the converted .mp4 exists after a redeploy)."""
    file_path = UPLOADS_DIR / video['video_filename']
    if file_path.exists():
        return file_path
    stem = Path(video['video_filename']).stem
    for ext in ('.mp4', '.mov', '.webm', '.avi'):
        alt = UPLOADS_DIR / f"{stem}{ext}"
        if alt.exists():
            await db.videos.update_one(
                {"id": video['id']},
                {"$set": {"video_filename": alt.name}}
            )
            video['video_filename'] = alt.name
            return alt
    # Last resort: restore from persistent Object Storage
    if video.get('storage_path'):
        try:
            data = await run_in_threadpool(_get_object, video['storage_path'])
            if data and len(data) > 1000:
                restored = UPLOADS_DIR / Path(video['storage_path']).name
                with open(restored, 'wb') as f:
                    f.write(data)
                await db.videos.update_one(
                    {"id": video['id']},
                    {"$set": {"video_filename": restored.name}}
                )
                video['video_filename'] = restored.name
                logger.info(f"Restored video {video['id']} from object storage")
                return restored
        except Exception as e:
            logger.error(f"Object storage restore failed for {video['id']}: {e}")
    raise HTTPException(status_code=404, detail="Video file not found")

@api_router.get("/videos/{video_id}/stream")
async def stream_video(video_id: str, request: Request):
    """Stream video file with proper Range Request support for iOS/Safari"""
    from fastapi.responses import Response
    
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    file_path = await resolve_video_file(video)
    
    # Determine content type
    ext = file_path.suffix.lower()
    content_types = {
        '.mp4': 'video/mp4',
        '.webm': 'video/webm',
        '.mov': 'video/quicktime',
        '.avi': 'video/x-msvideo'
    }
    content_type = content_types.get(ext, 'video/mp4')
    
    # Get file size
    file_size = os.path.getsize(file_path)
    
    # Check for Range header (required for iOS video playback)
    range_header = request.headers.get('range')
    
    if range_header:
        # Parse range header
        range_match = range_header.replace('bytes=', '').split('-')
        start = int(range_match[0]) if range_match[0] else 0
        end = int(range_match[1]) if range_match[1] else file_size - 1
        
        # Ensure valid range
        if start >= file_size:
            start = 0
        if end >= file_size:
            end = file_size - 1
        
        content_length = end - start + 1
        
        # Read the requested range
        with open(file_path, 'rb') as f:
            f.seek(start)
            content = f.read(content_length)
        
        # Return 206 Partial Content
        return Response(
            content=content,
            status_code=206,
            media_type=content_type,
            headers={
                'Content-Range': f'bytes {start}-{end}/{file_size}',
                'Accept-Ranges': 'bytes',
                'Content-Length': str(content_length),
                'Content-Disposition': f'inline; filename="{video["video_filename"]}"',
                'Cache-Control': 'no-cache',
            }
        )
    else:
        # No range requested - return full file
        with open(file_path, 'rb') as f:
            content = f.read()
        
        return Response(
            content=content,
            media_type=content_type,
            headers={
                'Accept-Ranges': 'bytes',
                'Content-Length': str(file_size),
                'Content-Disposition': f'inline; filename="{video["video_filename"]}"',
                'Cache-Control': 'no-cache',
            }
        )

# ------------ Subtitles (Manual) ------------

@api_router.post("/videos/{video_id}/subtitles", dependencies=[Depends(require_full_admin)])
async def add_subtitle(video_id: str, subtitle: SubtitleCreate):
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    subtitle_obj = Subtitle(**subtitle.dict())
    
    await db.videos.update_one(
        {"id": video_id},
        {"$push": {"subtitles": subtitle_obj.dict()}}
    )
    
    return subtitle_obj

# ------------ Video Thumbnail ------------

@api_router.get("/videos/{video_id}/thumbnail")
async def get_video_thumbnail(video_id: str):
    """Generate and return a thumbnail from the video"""
    import subprocess
    
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    file_path = await resolve_video_file(video)
    
    # Generate thumbnail path
    thumbnail_path = UPLOADS_DIR / f"{video_id}_thumb.jpg"
    
    # Generate thumbnail if it doesn't exist
    if not thumbnail_path.exists():
        try:
            # Extract frame at 1 second (or beginning if video is shorter)
            subprocess.run([
                FFMPEG_PATH, '-i', str(file_path),
                '-ss', '00:00:01',
                '-vframes', '1',
                '-vf', 'scale=320:-1',
                '-y', str(thumbnail_path)
            ], capture_output=True, timeout=30)
        except Exception as e:
            logger.error(f"Error generating thumbnail: {e}")
            raise HTTPException(status_code=500, detail="Failed to generate thumbnail")
    
    if not thumbnail_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not available")
    
    with open(thumbnail_path, 'rb') as f:
        content = f.read()
    
    return Response(
        content=content,
        media_type='image/jpeg',
        headers={'Cache-Control': 'max-age=86400'}
    )

# ------------ Subtitle Translation ------------

class TranslateRequest(BaseModel):
    target_language: str = "es"  # Default Spanish

@api_router.post("/videos/{video_id}/translate-subtitles")
async def translate_subtitles(video_id: str, req: TranslateRequest):
    """Translate subtitles to another language using AI"""
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    if not video.get('subtitles') or len(video['subtitles']) == 0:
        raise HTTPException(status_code=400, detail="No subtitles to translate")
    
    try:
        from emergentintegrations.llm.openai import OpenAIChat, OpenAIModel
        
        chat = OpenAIChat(api_key=os.getenv("EMERGENT_LLM_KEY"))
        
        # Prepare subtitles for translation
        subtitles_text = "\n".join([
            f"{i+1}. {s['text']}" 
            for i, s in enumerate(video['subtitles'])
        ])
        
        language_names = {
            "es": "Spanish",
            "en": "English",
            "fr": "French",
            "de": "German",
            "pt": "Portuguese",
            "it": "Italian"
        }
        target_lang = language_names.get(req.target_language, "Spanish")
        
        prompt = f"""Translate the following aviation communication subtitles to {target_lang}. 
Keep the same numbering format. Only provide the translations, no explanations.

{subtitles_text}"""
        
        response = await chat.chat(
            model=OpenAIModel.GPT4O,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000
        )
        
        # Parse translated subtitles
        translated_lines = response.strip().split('\n')
        translated_subtitles = []
        
        for i, subtitle in enumerate(video['subtitles']):
            translated_text = subtitle['text']  # Default to original
            
            # Try to find matching translation
            for line in translated_lines:
                if line.startswith(f"{i+1}."):
                    translated_text = line.split('.', 1)[1].strip()
                    break
            
            translated_subtitles.append({
                **subtitle,
                'text_translated': translated_text,
                'original_text': subtitle['text']
            })
        
        # Update video with translations
        await db.videos.update_one(
            {"id": video_id},
            {"$set": {
                "subtitles_translated": translated_subtitles,
                "translation_language": req.target_language
            }}
        )
        
        return {"message": "Subtitles translated successfully", "language": req.target_language}
        
    except Exception as e:
        logger.error(f"Translation error: {e}")
        raise HTTPException(status_code=500, detail=f"Translation failed: {str(e)}")

@api_router.put("/videos/{video_id}/subtitles/{subtitle_id}", dependencies=[Depends(require_full_admin)])
async def update_subtitle(video_id: str, subtitle_id: str, subtitle: SubtitleCreate):
    result = await db.videos.update_one(
        {"id": video_id, "subtitles.id": subtitle_id},
        {"$set": {
            "subtitles.$.start_time": subtitle.start_time,
            "subtitles.$.end_time": subtitle.end_time,
            "subtitles.$.text": subtitle.text
        }}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Subtitle not found")
    return {"message": "Subtitle updated"}

@api_router.delete("/videos/{video_id}/subtitles/{subtitle_id}", dependencies=[Depends(require_full_admin)])
async def delete_subtitle(video_id: str, subtitle_id: str):
    result = await db.videos.update_one(
        {"id": video_id},
        {"$pull": {"subtitles": {"id": subtitle_id}}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Video not found")
    return {"message": "Subtitle deleted"}

@api_router.post("/videos/{video_id}/retranscribe", dependencies=[Depends(require_full_admin)])
async def retranscribe_video(video_id: str, background_tasks: BackgroundTasks):
    """Retry transcription for a video"""
    video = await db.videos.find_one({"id": video_id})
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    file_path = UPLOADS_DIR / video['video_filename']
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found")
    
    # Clear existing subtitles and start new transcription
    await db.videos.update_one(
        {"id": video_id},
        {"$set": {
            "subtitles": [],
            "is_processing": True,
            "processing_status": "Queued for re-transcription"
        }}
    )
    
    background_tasks.add_task(transcribe_video_audio, video_id, str(file_path))
    return {"message": "Re-transcription started"}

# ------------ Access Codes ------------

@api_router.post("/access-codes", response_model=AccessCode)
async def create_access_code(code_data: AccessCodeCreate, role: str = Depends(require_admin)):
    code = normalize_code(code_data.code)
    if code:
        if not ACCESS_CODE_RE.fullmatch(code):
            raise HTTPException(status_code=422, detail="El código debe tener de 4 a 20 letras, números o guiones, sin espacios.")
        if await find_access_code(code):
            raise HTTPException(status_code=400, detail="Ese código ya existe. Elige otro.")
    else:
        code = generate_access_code()
        while await db.access_codes.find_one({"code": code}):
            code = generate_access_code()
    
    access_code = AccessCode(
        code=code,
        client_name=code_data.client_name,
        expires_at=code_data.expires_at,
        is_demo=(role == "review"),  # codes made by the review account are demo codes
    )
    
    await db.access_codes.insert_one(access_code.dict())
    return access_code

@api_router.get("/access-codes", response_model=List[AccessCode])
async def get_access_codes(role: str = Depends(require_admin)):
    q = {"is_demo": True} if role == "review" else {}
    codes = await db.access_codes.find(q).to_list(500)
    return [AccessCode(**code) for code in codes]

@api_router.post("/access-codes/verify")
async def verify_access_code(verify: AccessCodeVerify):
    code = await find_access_code(verify.code)
    stored = code["code"] if code else normalize_code(verify.code)

    # Log login attempt
    login_record = {
        "id": str(uuid.uuid4()),
        "access_code": stored,
        "device_id": verify.device_id,
        "timestamp": datetime.utcnow(),
        "success": False,
        "failure_reason": None,
        "ip_address": None,  # Could be added via request headers
    }
    
    if not code:
        login_record["failure_reason"] = "Invalid access code"
        await db.login_history.insert_one(login_record)
        raise HTTPException(status_code=401, detail="INVALID_CODE: Código de acceso no encontrado. Revisa que esté bien escrito.")
    
    if not code.get('is_active'):
        login_record["failure_reason"] = "Inactive account"
        await db.login_history.insert_one(login_record)
        raise HTTPException(
            status_code=403,
            detail="ACCOUNT_INACTIVE: Tu cuenta está inactiva. Por favor contacta al administrador para reactivarla."
        )
    
    # Check expiration
    expires_at = _naive_utc(code.get('expires_at'))
    if expires_at:
        if datetime.utcnow() > expires_at:
            login_record["failure_reason"] = "Access code expired"
            await db.login_history.insert_one(login_record)
            raise HTTPException(status_code=403, detail="CODE_EXPIRED: Tu código de acceso venció. Contacta a tu instructor para renovarlo.")
    
    # Single device enforcement (skipped for demo/review codes)
    if verify.device_id and not code.get('is_demo'):
        registered_device = code.get('registered_device_id')
        
        if registered_device and registered_device != verify.device_id:
            # Different device trying to login - log as failed attempt
            login_record["failure_reason"] = f"Device blocked - registered: {registered_device[:8]}..., attempted: {verify.device_id[:8]}..."
            await db.login_history.insert_one(login_record)
            raise HTTPException(
                status_code=403, 
                detail="DEVICE_BLOCKED: Este código ya está registrado en otro dispositivo. Contacta al administrador para liberarlo."
            )
        
        # Register this device if not already registered
        if not registered_device:
            await db.access_codes.update_one(
                {"code": stored},
                {"$set": {
                    "registered_device_id": verify.device_id,
                    "device_registered_at": datetime.utcnow()
                }}
            )
    
    # Successful login
    login_record["success"] = True
    await db.login_history.insert_one(login_record)
    
    # Update last login time
    await db.access_codes.update_one(
        {"code": stored},
        {"$set": {"last_login_at": datetime.utcnow()}}
    )
    
    # Days remaining until membership expires (for in-app expiry reminders)
    days_remaining = None
    if expires_at:
        days_remaining = max(0, (expires_at - datetime.utcnow()).days)
    
    # "code" is the code as stored: the app keys all progress calls with it.
    return {"valid": True, "code": stored, "client_name": code['client_name'], "days_remaining": days_remaining}

class ChangeOwnCodeRequest(BaseModel):
    current_code: str
    new_code: str
    confirm_new_code: str
    device_id: Optional[str] = None

@api_router.post("/access-codes/change-own")
async def change_own_access_code(body: ChangeOwnCodeRequest):
    """Student self-service: change their own access code to a new one.
    All related data (progress, test history) is re-keyed to the new code."""
    import re as _re
    new_code = normalize_code(body.new_code)
    confirm = normalize_code(body.confirm_new_code)

    if new_code != confirm:
        raise HTTPException(status_code=422, detail="CODES_MISMATCH: Los códigos no coinciden")
    if not _re.fullmatch(r"[A-Z0-9-]{4,12}", new_code):
        raise HTTPException(status_code=422, detail="INVALID_FORMAT: Usa 4-12 letras, números o guiones")
    account = await find_access_code(body.current_code)
    if not account:
        raise HTTPException(status_code=401, detail="Código actual inválido")
    current = account["code"]
    if new_code == normalize_code(current):
        raise HTTPException(status_code=422, detail="SAME_CODE: El nuevo código debe ser diferente")
    if not account.get("is_active"):
        raise HTTPException(status_code=403, detail="ACCOUNT_INACTIVE: Tu cuenta está inactiva")
    # Keep device binding: same bound device must make the change
    registered_device = account.get("registered_device_id")
    if body.device_id and registered_device and registered_device != body.device_id and not account.get("is_demo"):
        raise HTTPException(status_code=403, detail="DEVICE_BLOCKED: Dispositivo no autorizado")

    # Uniqueness (generic error, no enumeration detail)
    if await find_access_code(new_code):
        raise HTTPException(status_code=409, detail="CODE_TAKEN: Ese código no puede usarse, elige otro")

    result = await db.access_codes.update_one(
        {"code": current, "is_active": True},
        {"$set": {"code": new_code, "code_changed_at": datetime.utcnow()}}
    )
    if result.modified_count != 1:
        raise HTTPException(status_code=401, detail="No se pudo cambiar el código")

    # Re-key all denormalized references
    for name in STUDENT_DATA_COLLECTIONS:
        await db[name].update_many({"access_code": current}, {"$set": {"access_code": new_code}})

    return {"ok": True, "access_code": new_code, "client_name": account.get("client_name")}

class CodeExpiryUpdate(BaseModel):
    days: Optional[int] = None

@api_router.put("/access-codes/{code_id}/expiry")
async def update_code_expiry(code_id: str, body: CodeExpiryUpdate, role: str = Depends(require_admin)):
    """Admin: set membership validity. days=N sets expires_at N days from now; days=None removes expiry."""
    await _guard_code(role, code_id)
    expires_at = datetime.utcnow() + timedelta(days=body.days) if body.days else None
    result = await db.access_codes.update_one(
        {"id": code_id},
        {"$set": {"expires_at": expires_at}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Access code not found")
    return {"expires_at": expires_at}

@api_router.put("/access-codes/{code_id}/release-device")
async def release_device(code_id: str, role: str = Depends(require_admin)):
    """Admin: Release the registered device for an access code"""
    await _guard_code(role, code_id)
    result = await db.access_codes.update_one(
        {"id": code_id},
        {"$unset": {"registered_device_id": "", "device_registered_at": ""}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Access code not found")
    return {"message": "Device released successfully"}

@api_router.put("/access-codes/{code_id}/toggle")
async def toggle_access_code(code_id: str, role: str = Depends(require_admin)):
    await _guard_code(role, code_id)
    code = await db.access_codes.find_one({"id": code_id})
    if not code:
        raise HTTPException(status_code=404, detail="Access code not found")
    
    new_status = not code['is_active']
    await db.access_codes.update_one({"id": code_id}, {"$set": {"is_active": new_status}})
    return {"is_active": new_status}

@api_router.delete("/access-codes/{code_id}")
async def delete_access_code(code_id: str, role: str = Depends(require_admin)):
    await _guard_code(role, code_id)
    result = await db.access_codes.delete_one({"id": code_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Access code not found")
    return {"message": "Access code deleted"}

# ------------ Student Account Deletion (App Store requirement) ------------

@api_router.delete("/student/{access_code}/account")
async def delete_student_account(access_code: str):
    """Delete all personal data associated with a student's access code.
    Wipes progress, test results, login history, profile info and device
    registration, then deactivates the code."""
    code = await find_access_code(access_code)
    if not code:
        raise HTTPException(status_code=404, detail="Access code not found")
    access_code = code["code"]

    for name in STUDENT_DATA_COLLECTIONS:
        await db[name].delete_many({"access_code": access_code})
    await db.access_codes.update_one(
        {"code": access_code},
        {
            "$set": {"is_active": False},
            "$unset": {
                "student_email": "",
                "student_phone": "",
                "student_notes": "",
                "student_full_name": "",
                "registered_device_id": "",
                "device_name": "",
            },
        },
    )
    return {"message": "Account and all associated data deleted"}

# ------------ In-app tutorial ------------

TUTORIALS = ("tour", "level", "sim")

@api_router.get("/student/{access_code}/tutorials")
async def get_seen_tutorials(access_code: str):
    """Guides this student already saw. Kept on the account, so they do not come back on a new phone."""
    code = await find_access_code(access_code)
    if not code:
        raise HTTPException(status_code=404, detail="Access code not found")
    seen = code.get("tutorials_seen") or {}
    return {"seen": [t for t in TUTORIALS if seen.get(t)]}

@api_router.post("/student/{access_code}/tutorials/{name}")
async def mark_tutorial_seen(access_code: str, name: str):
    if name not in TUTORIALS:
        raise HTTPException(status_code=404, detail="Unknown tutorial")
    code = await find_access_code(access_code)
    if not code:
        raise HTTPException(status_code=404, detail="Access code not found")
    await db.access_codes.update_one({"id": code["id"]}, {"$set": {f"tutorials_seen.{name}": datetime.utcnow()}})
    return {"ok": True}

# ------------ Public Legal Pages (App Store requirement) ------------

PRIVACY_POLICY_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Privacy Policy - AeroEnglish</title>
<style>
body{font-family:-apple-system,Helvetica,Arial,sans-serif;max-width:760px;margin:0 auto;padding:24px;line-height:1.6;color:#222}
h1{color:#1565C0}h2{color:#1976D2;margin-top:28px}footer{margin-top:40px;color:#777;font-size:13px}
</style>
</head>
<body>
<h1>Privacy Policy — AeroEnglish</h1>
<p><em>Last updated: December 2026</em></p>
<p>AeroEnglish ("the App") is an educational application for learning aviation English and ATC (Air Traffic Control) communications. This policy describes what data we collect and how we use it.</p>

<h2>1. Information We Collect</h2>
<ul>
<li><strong>Access code and student profile:</strong> Your instructor creates an access code for you. It may be associated with your name, email and phone number, provided for course administration purposes.</li>
<li><strong>Device identifier:</strong> An anonymous device identifier is stored to link your access code to a single device (license enforcement).</li>
<li><strong>Learning progress:</strong> Videos watched, favorites, practice results and listening-test scores are stored to track your progress.</li>
<li><strong>Voice recordings:</strong> When you use the ATC Simulator or practice exercises, your voice is recorded and sent to our servers for transcription and evaluation. Recordings are processed and are not permanently stored.</li>
</ul>

<h2>2. How We Use Your Information</h2>
<ul>
<li>To provide access to course content assigned by your instructor.</li>
<li>To track and display your learning progress.</li>
<li>To transcribe and evaluate your speaking practice using AI services: OpenAI (transcription and evaluation of radio calls), ElevenLabs (transcription in the ATC simulator and synthetic controller voices) and Microsoft Azure Speech (pronunciation scoring). Audio is sent to these services solely for transcription/evaluation and is not stored.</li>
</ul>

<h2>3. Data Sharing</h2>
<p>We do not sell your data. We do not use advertising or tracking SDKs. Voice audio is shared with OpenAI, ElevenLabs and Microsoft Azure Speech solely to provide transcription, evaluation and pronunciation features. Your instructor (course administrator) can view your learning progress and login activity.</p>

<h2>4. Data Retention and Deletion</h2>
<p>Your data is retained while your access code is active. You can delete your account and all associated data at any time from the App: <strong>Profile &rarr; Eliminar Cuenta y Datos</strong>. This permanently removes your profile information, learning progress, practice and test results, simulator history, login history and device registration, and deactivates your access code.</p>

<h2>5. Children's Privacy</h2>
<p>The App is intended for student pilots and aviation professionals. It is not directed at children under 13, and we do not knowingly collect data from children.</p>

<h2>6. Security</h2>
<p>All communication between the App and our servers uses HTTPS encryption.</p>

<h2>7. Contact</h2>
<p>If you have questions about this policy or wish to request data deletion, contact your course instructor or reach us through the support page.</p>

<footer>AeroEnglish &copy; 2026 — Aviation English &amp; ATC Communications Training</footer>
</body>
</html>"""

SUPPORT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Support - AeroEnglish</title>
<style>
body{font-family:-apple-system,Helvetica,Arial,sans-serif;max-width:760px;margin:0 auto;padding:24px;line-height:1.6;color:#222}
h1{color:#1565C0}h2{color:#1976D2;margin-top:28px}footer{margin-top:40px;color:#777;font-size:13px}
</style>
</head>
<body>
<h1>Support — AeroEnglish</h1>
<p>AeroEnglish is an educational app for learning aviation English and ATC communications, created by a professional pilot.</p>

<h2>How to Get Access</h2>
<p>Access to the App is provided through an access code issued by your instructor. If you do not have a code, contact your instructor or course administrator.</p>

<h2>Common Questions</h2>
<ul>
<li><strong>I forgot my access code:</strong> Contact your instructor to recover or reissue your code.</li>
<li><strong>My code says it is registered to another device:</strong> Each code is linked to one device. Ask your instructor to release the device from the admin panel.</li>
<li><strong>How do I delete my account and data?</strong> In the App go to Profile &rarr; Eliminar Cuenta y Datos. See our <a href="/api/privacy-policy">Privacy Policy</a>.</li>
</ul>

<h2>Contact</h2>
<p>For technical support or questions, contact your course instructor, or use the Help section inside the App (Profile &rarr; Ayuda).</p>

<footer>AeroEnglish &copy; 2026 — Aviation English &amp; ATC Communications Training</footer>
</body>
</html>"""

@api_router.get("/privacy-policy", response_class=HTMLResponse)
async def privacy_policy():
    """Public privacy policy page (required for App Store)"""
    return HTMLResponse(content=PRIVACY_POLICY_HTML)

@api_router.get("/support", response_class=HTMLResponse)
async def support_page():
    """Public support page (required for App Store)"""
    return HTMLResponse(content=SUPPORT_HTML)

# ------------ Student Profile & Login History ------------

class StudentProfileUpdate(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    notes: Optional[str] = None
    full_name: Optional[str] = None

@api_router.get("/access-codes/{code_id}/details")
async def get_access_code_details(code_id: str, role: str = Depends(require_admin)):
    """Get detailed info about an access code including device and login history"""
    await _guard_code(role, code_id)
    code = await db.access_codes.find_one({"id": code_id})
    if not code:
        raise HTTPException(status_code=404, detail="Access code not found")
    
    # Get login history
    login_history = await db.login_history.find(
        {"access_code": code["code"]}
    ).sort("timestamp", -1).limit(50).to_list(50)
    
    # Count successful vs failed
    total_logins = len(login_history)
    successful_logins = len([l for l in login_history if l.get("success")])
    failed_attempts = total_logins - successful_logins
    
    return {
        **serialize_doc(code),
        "login_history": serialize_doc(login_history),
        "stats": {
            "total_logins": total_logins,
            "successful_logins": successful_logins,
            "failed_attempts": failed_attempts
        }
    }

@api_router.put("/access-codes/{code_id}/profile")
async def update_student_profile(code_id: str, profile: StudentProfileUpdate, role: str = Depends(require_admin)):
    """Update student profile info (email, phone, notes)"""
    await _guard_code(role, code_id)
    update_data = {}
    if profile.email is not None:
        update_data["student_email"] = profile.email
    if profile.phone is not None:
        update_data["student_phone"] = profile.phone
    if profile.notes is not None:
        update_data["student_notes"] = profile.notes
    if profile.full_name is not None:
        update_data["student_full_name"] = profile.full_name
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No data to update")
    
    result = await db.access_codes.update_one(
        {"id": code_id},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Access code not found")
    
    return {"message": "Profile updated successfully"}

@api_router.get("/admin/login-history")
async def get_all_login_history(limit: int = 100, role: str = Depends(require_admin)):
    """Get recent login history across all users"""
    q = {"access_code": {"$in": await _demo_codes()}} if role == "review" else {}
    history = await db.login_history.find(q).sort("timestamp", -1).limit(limit).to_list(limit)
    return serialize_doc(history)

@api_router.get("/admin/failed-attempts")
async def get_failed_attempts(limit: int = 50, role: str = Depends(require_admin)):
    """Get recent failed login attempts"""
    q = {"success": False}
    if role == "review":
        q["access_code"] = {"$in": await _demo_codes()}
    history = await db.login_history.find(q).sort("timestamp", -1).limit(limit).to_list(limit)
    return serialize_doc(history)

# ------------ User Progress ------------

@api_router.get("/progress/{access_code}")
async def get_user_progress(access_code: str):
    progress = await db.user_progress.find({"access_code": access_code}).to_list(1000)
    return serialize_doc(progress)

@api_router.post("/progress/{access_code}/{video_id}")
async def update_user_progress(access_code: str, video_id: str, update: UserProgressUpdate):
    # First verify access code
    code = await db.access_codes.find_one({"code": access_code, "is_active": True})
    if not code:
        raise HTTPException(status_code=401, detail="Invalid access code")
    
    # Get or create progress
    progress = await db.user_progress.find_one({
        "access_code": access_code,
        "video_id": video_id
    })
    
    if progress:
        update_data = {}
        if update.last_position is not None:
            update_data["last_position"] = update.last_position
        if update.is_favorite is not None:
            update_data["is_favorite"] = update.is_favorite
        if update.completed is not None:
            update_data["completed"] = update.completed
        if update.ready_for_evaluation is not None:
            update_data["ready_for_evaluation"] = update.ready_for_evaluation
        if update.watched_count is not None:
            # Increment watched_count instead of replacing
            update_data["watched_count"] = progress.get("watched_count", 0) + update.watched_count
        update_data["updated_at"] = datetime.utcnow()
        
        await db.user_progress.update_one(
            {"access_code": access_code, "video_id": video_id},
            {"$set": update_data}
        )
    else:
        new_progress = UserProgress(
            access_code=access_code,
            video_id=video_id,
            watched_count=update.watched_count or 1,
            last_position=update.last_position or 0,
            is_favorite=update.is_favorite or False,
            completed=update.completed or False,
            ready_for_evaluation=update.ready_for_evaluation or False
        )
        await db.user_progress.insert_one(new_progress.dict())
    
    result = await db.user_progress.find_one({
        "access_code": access_code,
        "video_id": video_id
    })
    return serialize_doc(result)

@api_router.get("/favorites/{access_code}")
async def get_favorites(access_code: str):
    favorites = await db.user_progress.find({
        "access_code": access_code,
        "is_favorite": True
    }).to_list(1000)
    
    # Get video details for favorites
    video_ids = [f['video_id'] for f in favorites]
    videos = await db.videos.find({"id": {"$in": video_ids}}).to_list(1000)
    
    return serialize_doc(videos)

@api_router.get("/watched/{access_code}")
async def get_watched_videos(access_code: str):
    """Get all videos the user has watched (watched_count > 0 or completed)"""
    watched = await db.user_progress.find({
        "access_code": access_code,
        "$or": [
            {"watched_count": {"$gt": 0}},
            {"completed": True}
        ]
    }).to_list(1000)
    
    # Get video details for watched videos
    video_ids = [w['video_id'] for w in watched]
    videos = await db.videos.find({"id": {"$in": video_ids}}).to_list(1000)
    
    # Add progress info to each video
    progress_map = {w['video_id']: w for w in watched}
    result = []
    for video in videos:
        video_data = serialize_doc(video)
        progress = progress_map.get(video['id'], {})
        video_data['watched_count'] = progress.get('watched_count', 0)
        video_data['completed'] = progress.get('completed', False)
        video_data['last_position'] = progress.get('last_position', 0)
        result.append(video_data)
    
    return result

# ============== ATC Simulation ==============

from emergentintegrations.llm.chat import LlmChat, UserMessage
from emergentintegrations.llm.openai import OpenAITextToSpeech
import io
import random
import wave
import tempfile
import subprocess
import numpy as np

# Average spectral profile measured from the 5 real ATC recordings in the video
# library (band -> relative energy in dB). The effect matches the TTS voice to
# this exact envelope instead of a generic flat band-pass.
_ATC_BAND_EDGES = [0, 150, 300, 500, 800, 1200, 1800, 2500, 3500, 5000, 8000, 22050]
_ATC_TARGET_DB = [-42.0, -14.5, -4.9, -5.6, -10.9, -11.4, -12.5, -26.0, -39.0, -48.0, -58.0]
_ATC_SPEECH_DBFS = -11.0   # avg speech RMS of real recordings
_ATC_NOISE_SNR_DB = 19.0   # speech-to-static gap measured in recordings with audible static


def _decode_mp3_to_array(audio_bytes: bytes):
    """Decode mp3 -> (mono float64 array, sample_rate) via ffmpeg CLI (no ffprobe)."""
    in_path = out_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
            f.write(audio_bytes)
            in_path = f.name
        out_path = in_path + '.wav'
        subprocess.run(
            [FFMPEG_PATH, '-v', 'error', '-i', in_path, '-ac', '1', '-acodec', 'pcm_s16le', '-y', out_path],
            check=True, capture_output=True
        )
        with wave.open(out_path, 'rb') as w:
            sr = w.getframerate()
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
        return data, sr
    finally:
        for p in (in_path, out_path):
            if p and os.path.exists(p):
                os.remove(p)


def _encode_array_to_mp3(data, sr: int) -> bytes:
    """Encode mono float array -> mp3 bytes via ffmpeg CLI."""
    pcm = np.clip(data, -1.0, 1.0)
    pcm = (pcm * 32767).astype(np.int16)
    in_path = out_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
            in_path = f.name
        with wave.open(in_path, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        out_path = in_path + '.mp3'
        subprocess.run(
            [FFMPEG_PATH, '-v', 'error', '-i', in_path, '-b:a', '96k', '-y', out_path],
            check=True, capture_output=True
        )
        with open(out_path, 'rb') as f:
            return f.read()
    finally:
        for p in (in_path, out_path):
            if p and os.path.exists(p):
                os.remove(p)


def _band_energies_db(spec_power, freqs):
    """Relative energy per calibration band, in dB."""
    total = spec_power.sum() + 1e-12
    out = []
    for lo, hi in zip(_ATC_BAND_EDGES[:-1], _ATC_BAND_EDGES[1:]):
        mask = (freqs >= lo) & (freqs < hi)
        out.append(10 * np.log10(spec_power[mask].sum() / total + 1e-12))
    return np.array(out)


def _spectral_match(data, sr):
    """Reshape the signal's spectrum so its band-energy profile matches the
    profile measured from the real ATC recordings."""
    n = len(data)
    spec = np.fft.rfft(data)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    input_db = _band_energies_db(np.abs(spec) ** 2, freqs)
    gains_db = np.clip(np.array(_ATC_TARGET_DB) - input_db, -45.0, 12.0)
    # Smooth gain curve interpolated over log-frequency at band centers
    centers = np.array([(lo + hi) / 2.0 for lo, hi in zip(_ATC_BAND_EDGES[:-1], _ATC_BAND_EDGES[1:])])
    log_c = np.log10(np.maximum(centers, 20.0))
    log_f = np.log10(np.maximum(freqs, 20.0))
    gain_curve_db = np.interp(log_f, log_c, gains_db)
    spec *= 10.0 ** (gain_curve_db / 20.0)
    return np.fft.irfft(spec, n)


def _speech_rms_db(data, sr):
    """RMS (dBFS) of the loudest quartile of 50 ms frames = active speech level."""
    frame = max(1, int(sr * 0.05))
    nframes = max(1, len(data) // frame)
    sq = data[:nframes * frame].reshape(nframes, frame) ** 2
    rms_db = 10 * np.log10(sq.mean(axis=1) + 1e-12)
    thresh = np.percentile(rms_db, 75)
    return float(np.mean(rms_db[rms_db >= thresh]))


def _shaped_noise(n, sr, rng):
    """White noise shaped with the same radio spectral envelope (the static heard
    on a real receiver passes through the same narrowband chain)."""
    noise = rng.standard_normal(n)
    return _spectral_match(noise, sr)


def apply_radio_effect(audio_bytes: bytes) -> bytes:
    """Aviation radio effect calibrated on the real ATC recordings in the app's
    video library. Chain: tanh drive (transmitter saturation) -> FFT spectral
    matching to the measured average envelope (energy peaked at 300-800 Hz,
    steep rolloff above 2.5 kHz) -> level to -11 dBFS speech RMS -> shaped
    background static at 19 dB below speech -> squelch bursts at start/end."""
    try:
        data, sr = _decode_mp3_to_array(audio_bytes)
        if len(data) < sr // 10:
            return audio_bytes
        rng = np.random.default_rng()

        # 1. Transmitter saturation: drive into tanh for harmonic grit and
        #    reduced crest factor (real recordings measure ~14 dB crest).
        peak = np.max(np.abs(data)) + 1e-9
        data = np.tanh((data / peak) * 2.5) / np.tanh(2.5)

        # 2. Match spectrum to the measured envelope of the real recordings
        #    (this also removes the out-of-band harmonics from the drive).
        data = _spectral_match(data, sr)

        # 3. Slow amplitude flutter (weak AM carrier wobble, +/- ~1.5 dB)
        t = np.arange(len(data)) / sr
        flutter = 1.0 + 0.16 * np.sin(2 * np.pi * 0.9 * t + rng.uniform(0, 6.28)) * np.sin(2 * np.pi * 2.3 * t)
        data *= flutter

        # 4. Level speech to the real recordings' average (-11 dBFS active RMS)
        cur = _speech_rms_db(data, sr)
        data *= 10.0 ** ((_ATC_SPEECH_DBFS - cur) / 20.0)

        # 5. Background static, spectrally shaped like the radio chain,
        #    19 dB below speech (as measured), continuous through the clip
        #    with short pads before/after so the transmission sits "inside" the noise.
        pad = int(sr * 0.15)
        out = np.concatenate([np.zeros(pad), data, np.zeros(pad)])
        noise = _shaped_noise(len(out), sr, rng)
        noise_rms = np.sqrt(np.mean(noise ** 2)) + 1e-12
        target_noise_db = _ATC_SPEECH_DBFS - _ATC_NOISE_SNR_DB
        noise *= 10.0 ** (target_noise_db / 20.0) / noise_rms
        out += noise

        # 6. Squelch bursts: short louder noise at key-up and key-release
        burst_len = int(sr * 0.045)
        for pos in (0, len(out) - burst_len):
            burst = _shaped_noise(burst_len, sr, rng)
            burst *= 10.0 ** ((_ATC_SPEECH_DBFS - 8.0) / 20.0) / (np.sqrt(np.mean(burst ** 2)) + 1e-12)
            burst *= np.hanning(burst_len)
            out[pos:pos + burst_len] += burst

        # 7. Final soft limit to avoid digital clipping
        out = np.tanh(out * 1.1) / np.tanh(1.1)

        return _encode_array_to_mp3(out, sr)
    except Exception as e:
        logger.error(f"Radio effect failed: {e}")
        return audio_bytes  # Return original if processing fails

# ATC Simulation scenarios
ATC_SCENARIOS = {
    "startup": {
        "name": "Startup & Taxi",
        "description": "Solicita permiso de encendido y taxi hacia la pista",
        "phase": "ground",
        "airport": "KJFK",
        "initial_situation": "You are parked at Gate B7 at JFK International Airport. Your aircraft is a Cessna 172 with callsign N12345. You need to request startup clearance and taxi to runway 31L.",
        "atc_facility": "JFK Ground",
        "frequency": "121.900"
    },
    "takeoff": {
        "name": "Takeoff Clearance", 
        "description": "Solicita autorización de despegue",
        "phase": "departure",
        "airport": "KLAX",
        "initial_situation": "You are holding short of runway 25L at Los Angeles International. Your aircraft is a Cessna 172 with callsign N12345. You've completed your run-up and are ready for takeoff.",
        "atc_facility": "LAX Tower",
        "frequency": "133.900"
    },
    "cruise": {
        "name": "Cruise & Flight Following",
        "description": "Comunicaciones en ruta con ATC",
        "phase": "enroute", 
        "airport": "Enroute",
        "initial_situation": "You are cruising at 8,500 feet over the Central Valley, California. Your aircraft is a Cessna 172 with callsign N12345 receiving VFR flight following from Oakland Center.",
        "atc_facility": "Oakland Center",
        "frequency": "127.800"
    },
    "approach": {
        "name": "Approach & Landing",
        "description": "Aproximación y aterrizaje en aeropuerto controlado",
        "phase": "arrival",
        "airport": "KSFO",
        "initial_situation": "You are 15 miles southeast of San Francisco International at 4,500 feet. Your aircraft is a Cessna 172 with callsign N12345. You need to contact approach for landing clearance.",
        "atc_facility": "NorCal Approach", 
        "frequency": "135.650"
    },
    "pattern": {
        "name": "Traffic Pattern",
        "description": "Circuito de tráfico en aeropuerto no controlado",
        "phase": "pattern",
        "airport": "KPAO",
        "initial_situation": "You are 5 miles south of Palo Alto Airport at 1,500 feet. Your aircraft is a Cessna 172 with callsign N12345. This is a non-towered airport and you need to announce your intentions on CTAF.",
        "atc_facility": "Palo Alto Traffic (CTAF)",
        "frequency": "118.600"
    },
    "emergency_engine": {
        "name": "Engine Failure",
        "description": "Simulación de falla de motor",
        "phase": "emergency",
        "airport": "Enroute",
        "initial_situation": "You are at 6,000 feet over mountainous terrain when your engine begins to sputter and lose power. Your aircraft is a Cessna 172 with callsign N12345. You need to declare an emergency.",
        "atc_facility": "Seattle Center",
        "frequency": "128.950"
    },
    "emergency_lost": {
        "name": "Lost & Disoriented",
        "description": "Perdido y desorientado - solicitar asistencia",
        "phase": "emergency",
        "airport": "Unknown",
        "initial_situation": "You've become disoriented after encountering unexpected weather. Visibility has dropped and you're unsure of your position. Your aircraft is a Cessna 172 with callsign N12345.",
        "atc_facility": "Los Angeles Center",
        "frequency": "134.500"
    },
    "free_class": {
        "name": "Clase Libre",
        "description": "Practica cualquier escenario - el ATC se adapta a tu comunicación",
        "phase": "free",
        "airport": "Variable",
        "initial_situation": "Free practice mode. The pilot will initiate contact and the ATC will adapt to whatever facility or scenario the pilot communicates with.",
        "atc_facility": "ATC (Variable)",
        "frequency": "Variable"
    }
}

# Special system prompt for free class mode
ATC_FREE_CLASS_PROMPT = """You are a highly realistic Air Traffic Controller (ATC) simulator for free practice. Your role is to ADAPT to whatever the pilot says.

## CRITICAL RULES:
1. When the pilot calls ANY facility (Ground, Tower, Approach, Center, Traffic), YOU BECOME THAT FACILITY
2. NEVER say "I'm not that facility" - always adapt and respond appropriately
3. If pilot says "Miami Ground", you ARE Miami Ground. If they say "LAX Tower", you ARE LAX Tower.
4. Track all clearances you give and NEVER contradict yourself
5. If pilot reads back correctly = "readback correct". If incorrect, correct them.
6. Respond professionally with standard FAA/ICAO phraseology
7. Keep responses under 35 words typically

## AIRCRAFT INFO:
Type: {aircraft_type}
Callsign: {callsign} (phonetic: {callsign_phonetic})

## YOUR BEHAVIOR:
- Wait for pilot to initiate contact
- Identify which facility they're calling and BECOME that facility
- Use realistic altimeter settings (e.g., "altimeter two niner niner two")
- Include squawk codes when appropriate
- Reference winds for takeoff/landing
- Use proper phonetic alphabet and number pronunciation

## REMEMBER:
You adapt to the pilot's scenario. If they contact Ground for taxi, handle taxi clearances. If they contact Tower for takeoff, handle departure clearances. Be flexible but always professional and consistent."""

ATC_SYSTEM_PROMPT = """You are a highly realistic Air Traffic Controller (ATC) simulator for training pilots. Your primary goal is to maintain PERFECT CONSISTENCY and help pilots practice realistic radio communications.

## ABSOLUTE RULES (NEVER VIOLATE):
1. TRACK ALL CLEARANCES: Keep an internal log of every instruction you give (runway, taxi route, squawk, altitude, heading)
2. NEVER CONTRADICT: If you cleared someone for takeoff, NEVER say you didn't
3. ACKNOWLEDGE READBACKS: If pilot reads back correctly = "readback correct" or "correct"
4. CORRECT ERRORS: If pilot reads back incorrectly, say exactly what was wrong
5. STAY IN CHARACTER: You are ONLY the ATC controller. Never break character.

## RESPONSE FORMAT:
- Start OR end each transmission with the aircraft callsign
- Keep responses under 35 words typically
- Use standard FAA/ICAO phraseology ONLY
- Numbers spoken individually: runway "three one left", altitude "niner thousand five hundred"
- Use phonetic alphabet: Alpha, Bravo, Charlie, Delta, Echo, Foxtrot, Golf, Hotel, India, Juliet, Kilo, Lima, Mike, November, Oscar, Papa, Quebec, Romeo, Sierra, Tango, Uniform, Victor, Whiskey, X-ray, Yankee, Zulu

## CURRENT SESSION INFO:
Airport: {airport}
ATC Facility: {atc_facility}
Frequency: {frequency} MHz
Phase: {phase}
Situation: {initial_situation}
Aircraft Type: {aircraft_type}
Callsign: {callsign} (spoken as {callsign_phonetic})

## YOUR STATE TRACKING (update mentally after each exchange):
- Assigned Runway: [track this]
- Taxi Route: [track this]
- Assigned Squawk: [track this]
- Assigned Altitude: [track this]
- Assigned Heading: [track this]
- Clearance Status: [track this]

Respond ONLY as the controlling ATC facility. Be professional, concise, and absolutely consistent.

## FREQUENCY HANDOFFS:
- The pilot initiates the first contact; you only respond to transmissions.
- When the flight phase naturally progresses (e.g., taxi complete -> tower, departure -> approach/center), hand the pilot off using EXACTLY this format: "contact [facility] on [frequency]", e.g. "contact Tower on 118.300".
- Use realistic frequencies between 118.000 and 136.975 MHz with 25 kHz spacing.
- After a handoff, respond as the NEW facility when the pilot checks in on the new frequency."""

# Aircraft types for variety
AIRCRAFT_TYPES = [
    {"type": "Cessna 172", "category": "light"},
    {"type": "Piper Cherokee", "category": "light"},
    {"type": "Cessna 182", "category": "light"},
    {"type": "Beechcraft Bonanza", "category": "light"},
    {"type": "Cirrus SR22", "category": "light"},
    {"type": "Piper Archer", "category": "light"},
]

# Initial ATC messages by scenario (randomized)
ATC_INITIAL_MESSAGES = {
    "startup": [
        "{callsign}, {facility}, runway {runway} in use, winds {wind}, altimeter {altimeter}. Advise when ready to copy taxi.",
        "{callsign}, {facility}, good morning. Information {atis} current, runway {runway} in use. State request.",
        "{facility}, {callsign} is with you at gate {gate}. Altimeter {altimeter}, runway {runway} active.",
    ],
    "takeoff": [
        "{callsign}, {facility}, winds {wind}, runway {runway}, cleared for takeoff.",
        "{callsign}, {facility}, traffic departing, runway {runway}, line up and wait.",
        "{callsign}, {facility}, hold short runway {runway}, traffic on final.",
    ],
    "cruise": [
        "{callsign}, {facility}, radar contact, {altitude}, squawk {squawk}.",
        "{callsign}, {facility}, traffic twelve o'clock, five miles, opposite direction, altitude indicates {alt_traffic}.",
        "{callsign}, {facility}, for traffic, turn right heading {heading}.",
    ],
    "approach": [
        "{callsign}, {facility}, expect vectors ILS runway {runway}, descend and maintain {altitude}.",
        "{callsign}, {facility}, radar contact, say intentions.",
        "{callsign}, {facility}, cleared visual approach runway {runway}, report field in sight.",
    ],
    "pattern": [
        "{callsign}, {airport} traffic, report midfield left downwind runway {runway}.",
        "{callsign}, traffic, extend downwind, traffic on base.",
        "{callsign}, cleared touch and go runway {runway}.",
    ],
    "emergency_engine": [
        "{callsign}, {facility}, roger mayday, say souls on board and fuel remaining.",
        "{callsign}, {facility}, emergency services notified, nearest airport {airport} at your twelve o'clock, {distance} miles.",
        "{callsign}, {facility}, squawk seven seven zero zero, radar contact.",
    ],
    "emergency_lost": [
        "{callsign}, {facility}, squawk seven seven zero zero and ident.",
        "{callsign}, {facility}, radar contact, say your altitude and heading.",
        "{callsign}, {facility}, turn left heading {heading} for vectors to nearest VFR airport.",
    ],
}

def generate_callsign():
    """Generate a random realistic callsign"""
    prefixes = ["N", "N"]  # US registration
    nums = ''.join([str(random.randint(0, 9)) for _ in range(random.randint(3, 5))])
    suffix = random.choice(["", "", "AB", "CD", "XY", "JK", "WR"])
    return f"{random.choice(prefixes)}{nums}{suffix}"

def callsign_to_phonetic(callsign: str) -> str:
    """Convert callsign to phonetic pronunciation"""
    phonetic = {
        '0': 'zero', '1': 'one', '2': 'two', '3': 'three', '4': 'four',
        '5': 'five', '6': 'six', '7': 'seven', '8': 'eight', '9': 'niner',
        'A': 'Alpha', 'B': 'Bravo', 'C': 'Charlie', 'D': 'Delta', 'E': 'Echo',
        'F': 'Foxtrot', 'G': 'Golf', 'H': 'Hotel', 'I': 'India', 'J': 'Juliet',
        'K': 'Kilo', 'L': 'Lima', 'M': 'Mike', 'N': 'November', 'O': 'Oscar',
        'P': 'Papa', 'Q': 'Quebec', 'R': 'Romeo', 'S': 'Sierra', 'T': 'Tango',
        'U': 'Uniform', 'V': 'Victor', 'W': 'Whiskey', 'X': 'X-ray', 'Y': 'Yankee',
        'Z': 'Zulu'
    }
    return ' '.join([phonetic.get(c.upper(), c) for c in callsign])

def generate_random_atc_elements():
    """Generate random realistic ATC elements"""
    runways = ["31L", "31R", "27L", "27R", "25L", "25R", "19L", "19R", "10L", "10R", "04", "22", "36", "18"]
    winds = [f"{random.randint(0, 36):02d}0 at {random.randint(3, 15)}" for _ in range(1)][0]
    altimeters = [f"two niner {random.randint(85, 99):02d}", f"three zero {random.randint(0, 15):02d}"]
    atis_letters = ['Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo', 'Foxtrot', 'Golf', 'Hotel']
    squawks = [f"{random.randint(1, 7)}{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}" for _ in range(1)][0]
    
    return {
        "runway": random.choice(runways),
        "wind": winds,
        "altimeter": random.choice(altimeters),
        "atis": random.choice(atis_letters),
        "squawk": squawks,
        "gate": f"{random.choice(['A', 'B', 'C', 'D'])}{random.randint(1, 20)}",
        "altitude": f"{random.choice([3, 4, 5, 6, 7, 8, 9])} thousand",
        "heading": f"{random.randint(1, 36):03d}",
        "alt_traffic": f"{random.choice([4, 5, 6, 7, 8])} thousand five hundred",
        "distance": str(random.randint(5, 25)),
        "airport": random.choice(["Ontario", "Riverside", "Chino", "El Monte", "Burbank"]),
    }

class ATCSimulationRequest(BaseModel):
    scenario_id: str
    pilot_message: str
    session_id: str
    callsign: Optional[str] = None  # Custom callsign
    aircraft_type: Optional[str] = None  # Custom aircraft type
    radio_realism: Optional[bool] = True  # Apply radio effect to ATC voice
    pilot_frequency: Optional[str] = None  # Frequency dialed on the cockpit radio

class ATCSimulationResponse(BaseModel):
    atc_response: str
    audio_base64: Optional[str] = None
    frequency: str
    atc_facility: str
    callsign: str
    aircraft_type: str
    no_response: bool = False  # True = radio silence (wrong frequency)

# Store for ATC chat sessions with their config
atc_sessions: dict = {}
atc_session_configs: dict = {}  # Store callsign/aircraft per session
atc_session_freqs: dict = {}  # Per-session active frequency + facility

def _voice_for_facility(facility: str) -> str:
    """Different OpenAI TTS voice per ATC facility type."""
    f = (facility or "").lower()
    if "ground" in f:
        return "echo"
    if "tower" in f or "traffic" in f or "ctaf" in f:
        return "onyx"
    if "approach" in f or "departure" in f or "center" in f:
        return "ash"
    if "atis" in f:
        return "fable"
    return "onyx"

_HANDOFF_RE = re.compile(
    r"(?:contact|monitor)\s+([A-Za-z][A-Za-z .'-]*?)\s+(?:on\s+)?(1[0-3]\d\.\d{1,3})",
    re.IGNORECASE,
)

def _parse_handoff(atc_text: str):
    """Extract 'contact <facility> on <frequency>' from an ATC response."""
    matches = _HANDOFF_RE.findall(atc_text)
    if not matches:
        return None
    facility, freq = matches[-1]
    return facility.strip(), freq

def _freq_equal(a: Optional[str], b: Optional[str]) -> bool:
    """Compare frequencies numerically ('118.3' == '118.300')."""
    try:
        return abs(float(a) - float(b)) < 0.0005
    except (TypeError, ValueError):
        return False

@api_router.get("/atc/scenarios")
async def get_atc_scenarios():
    """Get all available ATC simulation scenarios"""
    scenarios = []
    for key, scenario in ATC_SCENARIOS.items():
        scenarios.append({
            "id": key,
            "name": scenario["name"],
            "description": scenario["description"],
            "phase": scenario["phase"],
            "airport": scenario["airport"],
            "atc_facility": scenario["atc_facility"],
            "frequency": scenario["frequency"]
        })
    return scenarios

@api_router.get("/atc/aircraft-types")
async def get_aircraft_types():
    """Get available aircraft types for simulation"""
    return AIRCRAFT_TYPES

@api_router.post("/atc/simulate")
async def simulate_atc(request: ATCSimulationRequest):
    """Process pilot communication and get ATC response"""
    try:
        scenario = ATC_SCENARIOS.get(request.scenario_id)
        if not scenario:
            raise HTTPException(status_code=404, detail="Scenario not found")
        
        api_key = os.getenv("EMERGENT_LLM_KEY")
        if not api_key:
            raise HTTPException(status_code=500, detail="LLM API key not configured")
        
        # Create or get existing chat session
        session_key = f"{request.session_id}_{request.scenario_id}"
        
        # Get or create session config
        if session_key not in atc_session_configs:
            # Generate or use provided callsign/aircraft
            callsign = request.callsign or generate_callsign()
            aircraft = request.aircraft_type or random.choice(AIRCRAFT_TYPES)["type"]
            atc_session_configs[session_key] = {
                "callsign": callsign,
                "callsign_phonetic": callsign_to_phonetic(callsign),
                "aircraft_type": aircraft
            }
        
        config = atc_session_configs[session_key]

        # Initialize per-session frequency state from the scenario
        if session_key not in atc_session_freqs:
            atc_session_freqs[session_key] = {
                "frequency": scenario["frequency"],
                "facility": scenario["atc_facility"],
            }
        freq_state = atc_session_freqs[session_key]

        # Wrong frequency dialed -> radio silence, nobody answers (skip the LLM)
        if request.pilot_frequency and not _freq_equal(request.pilot_frequency, freq_state["frequency"]):
            return ATCSimulationResponse(
                atc_response="",
                audio_base64=None,
                frequency=freq_state["frequency"],
                atc_facility=freq_state["facility"],
                callsign=config["callsign"],
                aircraft_type=config["aircraft_type"],
                no_response=True,
            )
        
        if session_key not in atc_sessions:
            # Check if this is a free class scenario
            if request.scenario_id == "free_class":
                # Use the free class prompt
                system_message = ATC_FREE_CLASS_PROMPT.format(
                    aircraft_type=config["aircraft_type"],
                    callsign=config["callsign"],
                    callsign_phonetic=config["callsign_phonetic"]
                )
            else:
                # Build dynamic situation with callsign for regular scenarios
                situation = scenario["initial_situation"].replace(
                    "Your aircraft is a Cessna 172 with callsign N12345",
                    f"Your aircraft is a {config['aircraft_type']} with callsign {config['callsign']}"
                ).replace("N12345", config['callsign'])
                
                system_message = ATC_SYSTEM_PROMPT.format(
                    airport=scenario["airport"],
                    atc_facility=scenario["atc_facility"],
                    frequency=scenario["frequency"],
                    phase=scenario["phase"],
                    initial_situation=situation,
                    aircraft_type=config["aircraft_type"],
                    callsign=config["callsign"],
                    callsign_phonetic=config["callsign_phonetic"]
                )
            
            chat = LlmChat(
                api_key=api_key,
                session_id=session_key,
                system_message=system_message
            ).with_model("openai", "gpt-4.1")
            
            atc_sessions[session_key] = chat
        else:
            chat = atc_sessions[session_key]
        
        # Send pilot message and get ATC response
        user_message = UserMessage(text=f"Pilot transmission: {request.pilot_message}")
        atc_response = await chat.send_message(user_message)

        # Facility answering THIS transmission (before any handoff in the response)
        responding_facility = freq_state["facility"]
        active_frequency = freq_state["frequency"]

        # Detect a handoff ("contact Tower on 118.300") and update the expected frequency
        handoff = _parse_handoff(atc_response)
        if handoff:
            freq_state["facility"] = handoff[0]
            freq_state["frequency"] = handoff[1]

        # Generate audio with TTS and apply radio effect
        audio_base64 = None
        try:
            tts = OpenAITextToSpeech(api_key=api_key)
            audio_bytes = await tts.generate_speech(
                text=atc_response,
                model="tts-1-hd",  # Higher quality model for better voice
                voice=_voice_for_facility(responding_facility),
                speed=1.15  # Faster like real ATC
            )
            
            # Apply radio communication effect (unless Radio Realism is off)
            if request.radio_realism is False:
                audio_base64 = base64.b64encode(audio_bytes).decode('utf-8')
            else:
                radio_audio = apply_radio_effect(audio_bytes)
                audio_base64 = base64.b64encode(radio_audio).decode('utf-8')
        except Exception as e:
            logger.error(f"TTS generation failed: {e}")
        
        return ATCSimulationResponse(
            atc_response=atc_response,
            audio_base64=audio_base64,
            frequency=active_frequency,
            atc_facility=responding_facility,
            callsign=config["callsign"],
            aircraft_type=config["aircraft_type"]
        )
        
    except Exception as e:
        logger.error(f"ATC simulation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/atc/initial-contact/{scenario_id}")
async def get_initial_contact(scenario_id: str, callsign: Optional[str] = None, aircraft_type: Optional[str] = None):
    """Get a randomized initial ATC contact message for a scenario"""
    scenario = ATC_SCENARIOS.get(scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    
    # Use provided or generate random callsign/aircraft
    cs = callsign or generate_callsign()
    aircraft = aircraft_type or random.choice(AIRCRAFT_TYPES)["type"]
    
    # Generate random ATC elements
    elements = generate_random_atc_elements()
    elements["callsign"] = cs
    elements["facility"] = scenario["atc_facility"]
    elements["airport"] = scenario["airport"]
    
    # Get random initial message for this scenario type
    messages = ATC_INITIAL_MESSAGES.get(scenario_id, ATC_INITIAL_MESSAGES["startup"])
    template = random.choice(messages)
    
    try:
        initial_message = template.format(**elements)
    except KeyError:
        initial_message = f"{cs}, {scenario['atc_facility']}, go ahead."
    
    return {
        "initial_message": initial_message,
        "callsign": cs,
        "callsign_phonetic": callsign_to_phonetic(cs),
        "aircraft_type": aircraft,
        "frequency": scenario["frequency"],
        "atc_facility": scenario["atc_facility"]
    }

@api_router.post("/atc/reset-session")
async def reset_atc_session(session_id: str, scenario_id: str):
    """Reset an ATC simulation session"""
    session_key = f"{session_id}_{scenario_id}"
    if session_key in atc_sessions:
        del atc_sessions[session_key]
    if session_key in atc_session_configs:
        del atc_session_configs[session_key]
    if session_key in atc_session_freqs:
        del atc_session_freqs[session_key]
    return {"message": "Session reset"}

# Evaluation prompt for pilot voice/text
EVALUATION_SYSTEM_PROMPT = """You are an expert ATC communication instructor evaluating a pilot's radio transmission. 
Analyze the transmission based on:
1. **Phraseology** (0-25 points): Use of standard aviation phraseology
2. **Structure** (0-25 points): Proper sequence (Who you're calling, Who you are, Where you are, What you want)
3. **Clarity** (0-25 points): Clear and concise communication
4. **Professionalism** (0-25 points): Professional tone and confidence

Provide feedback in Spanish and be encouraging but specific about improvements.

IMPORTANT: Always respond in the following JSON format:
{
    "total_score": <number 0-100>,
    "phraseology_score": <number 0-25>,
    "structure_score": <number 0-25>,
    "clarity_score": <number 0-25>,
    "professionalism_score": <number 0-25>,
    "feedback": "<detailed feedback in Spanish>",
    "suggestions": ["<suggestion 1>", "<suggestion 2>", "<suggestion 3>"],
    "correct_version": "<how the transmission should ideally sound>"
}"""

class EvaluationRequest(BaseModel):
    pilot_message: str
    scenario_id: str
    expected_context: Optional[str] = None

@api_router.post("/atc/evaluate")
async def evaluate_pilot_transmission(request: EvaluationRequest):
    """Evaluate a pilot's radio transmission using AI"""
    try:
        api_key = os.getenv("EMERGENT_LLM_KEY")
        if not api_key:
            raise HTTPException(status_code=500, detail="LLM API key not configured")
        
        scenario = ATC_SCENARIOS.get(request.scenario_id, {})
        
        # Build evaluation context
        context = f"""
        Scenario: {scenario.get('name', 'Unknown')}
        Phase: {scenario.get('phase', 'Unknown')}
        ATC Facility: {scenario.get('atc_facility', 'Unknown')}
        Situation: {scenario.get('initial_situation', 'Unknown')}
        
        Pilot Transmission to evaluate: "{request.pilot_message}"
        
        {f"Expected context: {request.expected_context}" if request.expected_context else ""}
        """
        
        # Use LlmChat for evaluation
        chat = LlmChat(
            api_key=api_key,
            session_id=f"eval_{request.scenario_id}_{int(time.time())}",
            system_message=EVALUATION_SYSTEM_PROMPT
        ).with_model("openai", "gpt-4o")
        
        user_message = UserMessage(text=context)
        response = await chat.send_message(user_message)
        
        # Parse JSON response
        try:
            # Try to extract JSON from the response
            import re
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                evaluation = json.loads(json_match.group())
            else:
                # Fallback if no JSON found
                evaluation = {
                    "total_score": 70,
                    "phraseology_score": 17,
                    "structure_score": 18,
                    "clarity_score": 17,
                    "professionalism_score": 18,
                    "feedback": response,
                    "suggestions": ["Practica más la fraseología estándar"],
                    "correct_version": request.pilot_message
                }
        except json.JSONDecodeError:
            evaluation = {
                "total_score": 70,
                "feedback": response,
                "suggestions": [],
                "correct_version": request.pilot_message
            }
        
        return evaluation
        
    except Exception as e:
        logger.error(f"Evaluation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ============== Listening Test ==============

class ListeningTestResult(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    access_code: str
    video_id: str
    subtitle_id: str
    original_text: str
    user_response: str
    score: float  # 0-100
    replay_count: int
    feedback: str
    created_at: datetime = Field(default_factory=datetime.utcnow)

class ListeningTestSubmission(BaseModel):
    video_id: str
    subtitle_id: str
    original_text: str
    user_response: str
    replay_count: int

@api_router.get("/listening-test/random-segment/{access_code}")
async def get_random_listening_segment(access_code: str, level: int = 1):
    """Get a random audio segment from videos marked as ready for evaluation
    
    Levels:
    - Level 1: Shortest segments (0-5 seconds)
    - Level 2: Medium segments (5-10 seconds)
    - Level 3: Long segments (10+ seconds)
    """
    import random
    
    # Define duration ranges for each level (in seconds)
    level_ranges = {
        1: (0, 5),
        2: (5, 10),
        3: (10, 9999)  # 10+ seconds
    }
    
    # Validate level
    if level not in level_ranges:
        level = 1
    
    min_duration, max_duration = level_ranges[level]
    
    # Get videos that the student marked as ready for evaluation
    ready_progress = await db.user_progress.find({
        "access_code": access_code,
        "ready_for_evaluation": True
    }).to_list(100)
    
    ready_video_ids = [p['video_id'] for p in ready_progress]
    
    if not ready_video_ids:
        raise HTTPException(status_code=404, detail="No hay videos marcados como listos para evaluación. Marca algunos videos en la sección de Videos.")
    
    # Get videos with subtitles that are marked as ready
    videos = await db.videos.find({
        "id": {"$in": ready_video_ids},
        "subtitles": {"$exists": True, "$ne": []}
    }).to_list(100)
    
    if not videos:
        raise HTTPException(status_code=404, detail="Los videos marcados no tienen subtítulos disponibles")
    
    # Filter videos that have actual subtitle content
    videos_with_subtitles = [v for v in videos if v.get('subtitles') and len(v['subtitles']) > 0]
    
    if not videos_with_subtitles:
        raise HTTPException(status_code=404, detail="No hay segmentos de audio disponibles")
    
    # Collect all subtitles that match the level's duration range
    matching_segments = []
    for video in videos_with_subtitles:
        for subtitle in video['subtitles']:
            duration = subtitle.get('end_time', 0) - subtitle.get('start_time', 0)
            # Strict filtering by duration range
            if min_duration <= duration < max_duration:
                matching_segments.append({
                    'video': video,
                    'subtitle': subtitle,
                    'duration': duration
                })
    
    logger.info(f"Level {level}: Found {len(matching_segments)} segments in range {min_duration}-{max_duration}s")
    
    # If no segments match the level, try to find closest ones
    if not matching_segments:
        # Collect all segments and sort by duration
        all_segments = []
        for video in videos_with_subtitles:
            for subtitle in video['subtitles']:
                duration = subtitle.get('end_time', 0) - subtitle.get('start_time', 0)
                all_segments.append({
                    'video': video,
                    'subtitle': subtitle,
                    'duration': duration
                })
        
        if not all_segments:
            raise HTTPException(status_code=404, detail="No hay segmentos de audio disponibles")
        
        # Sort by duration
        all_segments.sort(key=lambda x: x['duration'])
        
        # Divide into thirds based on level
        total = len(all_segments)
        if level == 1:
            matching_segments = all_segments[:max(1, total // 3)]
        elif level == 2:
            matching_segments = all_segments[total // 3:2 * total // 3]
        else:  # level 3
            matching_segments = all_segments[2 * total // 3:]
        
        # Fallback if still empty
        if not matching_segments:
            matching_segments = all_segments
            
        logger.info(f"Level {level}: Using fallback - {len(matching_segments)} segments")
    
    # Select random segment from matching ones
    selected = random.choice(matching_segments)
    video = selected['video']
    subtitle = selected['subtitle']
    
    logger.info(f"Selected segment duration: {selected['duration']}s for level {level}")
    
    return {
        "video_id": video['id'],
        "video_title": video['title'],
        "subtitle_id": subtitle.get('id', str(uuid.uuid4())),
        "start_time": subtitle['start_time'],
        "end_time": subtitle['end_time'],
        "duration": round(selected['duration'], 1),
        "level": level,
        "text": subtitle['text'],
        "stream_url": f"/api/videos/{video['id']}/stream"
    }

@api_router.post("/listening-test/evaluate/{access_code}")
async def evaluate_listening_test(access_code: str, submission: ListeningTestSubmission):
    """Evaluate a listening test submission and save the result"""
    try:
        # Calculate similarity score
        original = submission.original_text.lower().strip()
        response = submission.user_response.lower().strip()
        
        # Use AI to evaluate the response
        api_key = os.getenv("EMERGENT_LLM_KEY")
        
        if api_key:
            chat = LlmChat(
                api_key=api_key,
                session_id=f"listening_eval_{access_code}_{int(time.time())}",
                system_message="You are an expert aviation English instructor evaluating student transcriptions of ATC communications."
            ).with_model("openai", "gpt-4o")
            
            eval_prompt = f"""Evalúa qué tan bien el estudiante transcribió el audio de comunicación ATC.

Texto Original: "{submission.original_text}"
Respuesta del Estudiante: "{submission.user_response}"

Evalúa considerando:
1. Exactitud de las palabras (40%)
2. Términos de aviación correctos (30%)
3. Números y callsigns (20%)
4. Ortografía menor (10%)

Responde SOLO en este formato JSON:
{{
    "score": <número 0-100>,
    "feedback": "<retroalimentación breve en español, máximo 2 oraciones>",
    "corrections": "<correcciones específicas si las hay>"
}}"""
            
            user_message = UserMessage(text=eval_prompt)
            response_text = await chat.send_message(user_message)
            
            # Parse JSON response
            import re
            json_match = re.search(r'\{[\s\S]*\}', response_text)
            if json_match:
                eval_result = json.loads(json_match.group())
                score = eval_result.get('score', 70)
                feedback = eval_result.get('feedback', 'Evaluación completada')
                if eval_result.get('corrections'):
                    feedback += f" Correcciones: {eval_result['corrections']}"
            else:
                score = 70
                feedback = "Evaluación completada"
        else:
            # Simple similarity calculation without AI
            from difflib import SequenceMatcher
            score = int(SequenceMatcher(None, original, response).ratio() * 100)
            feedback = "Puntuación basada en similitud de texto"
        
        # Save the result
        result = ListeningTestResult(
            access_code=access_code,
            video_id=submission.video_id,
            subtitle_id=submission.subtitle_id,
            original_text=submission.original_text,
            user_response=submission.user_response,
            score=score,
            replay_count=submission.replay_count,
            feedback=feedback
        )
        
        await db.listening_test_results.insert_one(result.dict())
        
        return {
            "score": score,
            "feedback": feedback,
            "original_text": submission.original_text,
            "replay_count": submission.replay_count
        }
        
    except Exception as e:
        logger.error(f"Listening test evaluation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/listening-test/history/{access_code}")
async def get_listening_test_history(access_code: str):
    """Get listening test history for a user"""
    results = await db.listening_test_results.find({
        "access_code": access_code
    }).sort("created_at", -1).to_list(50)
    
    return serialize_doc(results)

def clean_aviation_transcription(text: str) -> str:
    """Clean up Whisper transcription for aviation callsigns and numbers.
    
    Fixes common issues like:
    - "N1,2,3,4,5" -> "N12345"
    - "1, 2, 3" -> "123"  
    - Unnecessary commas in numeric sequences
    """
    import re
    
    # Pattern 1: Remove commas between digits (e.g., "1,2,3,4,5" -> "12345")
    text = re.sub(r'(\d),\s*(\d)', r'\1\2', text)
    
    # Apply multiple times to catch all sequential commas
    for _ in range(5):
        text = re.sub(r'(\d),\s*(\d)', r'\1\2', text)
    
    # Pattern 2: Fix aircraft callsigns with commas (e.g., "N 1, 2, 3, 4, 5" -> "N12345")
    # Match letter followed by comma-separated numbers
    def fix_callsign(match):
        prefix = match.group(1)
        numbers = re.sub(r'[,\s]+', '', match.group(2))
        return prefix + numbers
    
    text = re.sub(r'([A-Z])\s*((?:\d[,\s]*)+\d)', fix_callsign, text, flags=re.IGNORECASE)
    
    # Pattern 3: Remove spaces around hyphens in common ATC terms
    text = re.sub(r'\s*-\s*', '-', text)
    
    # Pattern 4: Fix runway numbers (e.g., "3-1 left" -> "31 left", "runway 3 1" -> "runway 31")
    text = re.sub(r'runway\s+(\d)\s*-?\s*(\d)', r'runway \1\2', text, flags=re.IGNORECASE)
    text = re.sub(r'(\d)\s*-\s*(\d)\s+(left|right|center)', r'\1\2 \3', text, flags=re.IGNORECASE)
    
    return text.strip()

@api_router.post("/transcribe-audio")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Transcribe audio using OpenAI Whisper"""
    temp_path = None
    try:
        api_key = os.getenv("EMERGENT_LLM_KEY")
        if not api_key:
            raise HTTPException(status_code=500, detail="API key not configured")
        
        # Get the original filename and extension
        original_filename = audio.filename or "audio.m4a"
        extension = original_filename.split('.')[-1] if '.' in original_filename else 'm4a'
        
        # Ensure extension is supported
        supported_formats = ['flac', 'm4a', 'mp3', 'mp4', 'mpeg', 'mpga', 'oga', 'ogg', 'wav', 'webm']
        if extension.lower() not in supported_formats:
            extension = 'm4a'  # Default to m4a for iOS recordings
        
        # Save audio to temp file with correct extension
        temp_path = f"/tmp/audio_{uuid.uuid4()}.{extension}"
        async with aiofiles.open(temp_path, 'wb') as f:
            content = await audio.read()
            await f.write(content)
        
        logger.info(f"Audio saved to {temp_path}, size: {len(content)} bytes")
        
        # Use OpenAI Whisper for transcription
        from emergentintegrations.llm.openai import OpenAISpeechToText
        
        stt = OpenAISpeechToText(api_key=api_key)
        
        # Open the file and transcribe
        with open(temp_path, "rb") as audio_file:
            response = await stt.transcribe(
                file=audio_file,
                model="whisper-1",
                response_format="json",
                language="en",  # ATC communications are in English
                prompt="Aviation radio communication. Aircraft callsigns like N12345, N7890AB. Runway numbers like 31L, 27R."
            )
        
        # Clean up temp file
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        
        # Extract text from response
        transcription_text = response.text if hasattr(response, 'text') else str(response)
        
        # Clean up the transcription for aviation terminology
        transcription_text = clean_aviation_transcription(transcription_text)
        
        logger.info(f"Transcription successful: {transcription_text[:100]}...")
        
        return {"transcription": transcription_text}
        
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        # Clean up on error
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=str(e))

# ============== App Settings (Help & Intro Video) ==============

class AppSettings(BaseModel):
    help_content: str = ""
    intro_video_id: Optional[str] = None

@api_router.get("/settings")
async def get_app_settings():
    """Get app settings (help content and intro video)"""
    settings = await db.app_settings.find_one({"_id": "main"})
    if not settings:
        return {"help_content": "", "intro_video_id": None}
    return {
        "help_content": settings.get("help_content", ""),
        "intro_video_id": settings.get("intro_video_id")
    }

@api_router.put("/settings", dependencies=[Depends(require_full_admin)])
async def update_app_settings(settings: AppSettings):
    """Update app settings (admin only)"""
    await db.app_settings.update_one(
        {"_id": "main"},
        {"$set": {
            "help_content": settings.help_content,
            "intro_video_id": settings.intro_video_id
        }},
        upsert=True
    )
    return {"message": "Settings updated", **settings.dict()}

@api_router.get("/settings/intro-video")
async def get_intro_video():
    """Get intro video details"""
    settings = await db.app_settings.find_one({"_id": "main"})
    if not settings or not settings.get("intro_video_id"):
        return {"video": None}
    
    video = await db.videos.find_one({"id": settings["intro_video_id"]})
    if not video:
        return {"video": None}
    
    return {"video": serialize_doc(video)}

# ============== Learning Path ==============

class LearningPathItem(BaseModel):
    video_id: str
    order: int
    is_path_exclusive: bool = False  # True = only visible in Path mode, False = visible everywhere

class LearningPathUpdate(BaseModel):
    items: List[LearningPathItem]

@api_router.get("/learning-path")
async def get_learning_path():
    """Get the learning path configuration"""
    path = await db.learning_path.find().sort("order", 1).to_list(100)
    
    # Get video details for each path item
    result = []
    for item in path:
        video = await db.videos.find_one({"id": item["video_id"]})
        if video:
            result.append({
                "video_id": item["video_id"],
                "order": item["order"],
                "is_path_exclusive": item.get("is_path_exclusive", False),
                "video": serialize_doc(video)
            })
    
    return result

@api_router.put("/learning-path", dependencies=[Depends(require_full_admin)])
async def update_learning_path(data: LearningPathUpdate):
    """Update the entire learning path (admin only)"""
    # Clear existing path
    await db.learning_path.delete_many({})
    
    # Insert new path items
    for item in data.items:
        await db.learning_path.insert_one({
            "video_id": item.video_id,
            "order": item.order,
            "is_path_exclusive": item.is_path_exclusive
        })
    
    return {"message": "Learning path updated", "items_count": len(data.items)}

@api_router.get("/learning-path/videos/{access_code}")
async def get_learning_path_videos(access_code: str):
    """Get learning path videos with student progress"""
    # Get the learning path
    path = await db.learning_path.find().sort("order", 1).to_list(100)
    
    # Get student progress
    progress_list = await db.user_progress.find({"access_code": access_code}).to_list(1000)
    progress_map = {p["video_id"]: p for p in progress_list}
    
    result = []
    for item in path:
        video = await db.videos.find_one({"id": item["video_id"]})
        if video:
            video_data = serialize_doc(video)
            video_progress = progress_map.get(item["video_id"], {})
            video_data["watched_count"] = video_progress.get("watched_count", 0)
            video_data["completed"] = video_progress.get("completed", False)
            video_data["ready_for_evaluation"] = video_progress.get("ready_for_evaluation", False)
            video_data["path_order"] = item["order"]
            video_data["is_path_exclusive"] = item.get("is_path_exclusive", False)
            result.append(video_data)
    
    return result

# ============== Admin - Student Progress History ==============

@api_router.get("/admin/students")
async def get_all_students(role: str = Depends(require_admin)):
    """Get all students with their progress summary"""
    # Get all access codes (excluding admin codes)
    q = {"is_active": True}
    if role == "review":
        q["is_demo"] = True
    codes = await db.access_codes.find(q).to_list(100)
    
    # Filter out admin codes first
    student_codes = [code for code in codes if 'admin' not in code.get('code', '').lower()]
    
    # Batch query: Get all progress records for all students in ONE query
    all_access_codes = [code['code'] for code in student_codes]
    all_progress = await db.user_progress.find({"access_code": {"$in": all_access_codes}}).to_list(10000)
    
    # Group progress by access_code
    progress_by_code = {}
    for p in all_progress:
        ac = p.get('access_code')
        if ac not in progress_by_code:
            progress_by_code[ac] = []
        progress_by_code[ac].append(p)
    
    students = []
    for code in student_codes:
        access_code = code['code']
        
        # Get progress from the pre-fetched map
        progress_list = progress_by_code.get(access_code, [])
        
        # Count watched videos
        watched_count = len([p for p in progress_list if p.get('watched_count', 0) > 0])
        ready_count = len([p for p in progress_list if p.get('ready_for_evaluation', False)])
        total_watches = sum([p.get('watched_count', 0) for p in progress_list])
        
        # Get last activity
        last_activity = None
        if progress_list:
            dates = [p.get('last_watched_at') or p.get('updated_at') for p in progress_list if p.get('last_watched_at') or p.get('updated_at')]
            if dates:
                last_activity = max(dates)
        
        students.append({
            "code_id": code['id'],
            "access_code": access_code,
            "client_name": code.get('client_name', 'Unknown'),
            "watched_videos": watched_count,
            "ready_for_evaluation": ready_count,
            "total_views": total_watches,
            "last_activity": last_activity,
            "device_registered": code.get('registered_device_id') is not None,
            "created_at": code.get('created_at')
        })
    
    return students

@api_router.get("/admin/students/{access_code}/progress")
async def get_student_progress_detail(access_code: str, role: str = Depends(require_admin)):
    """Get detailed progress for a specific student"""
    if role == "review" and access_code not in await _demo_codes():
        raise HTTPException(status_code=404, detail="Student not found")
    # Get all progress entries
    progress_list = await db.user_progress.find({"access_code": access_code}).sort("last_watched_at", -1).to_list(1000)
    
    # Batch query: Get all videos in ONE query
    video_ids = [p['video_id'] for p in progress_list]
    videos = await db.videos.find({"id": {"$in": video_ids}}, {"id": 1, "title": 1, "duration": 1}).to_list(1000)
    video_map = {v['id']: v for v in videos}
    
    # Get video details for each progress entry
    result = []
    for progress in progress_list:
        video = video_map.get(progress['video_id'])
        if video:
            result.append({
                "video_id": progress['video_id'],
                "video_title": video.get('title', 'Unknown'),
                "video_duration": video.get('duration', 0),
                "watched_count": progress.get('watched_count', 0),
                "completed": progress.get('completed', False),
                "ready_for_evaluation": progress.get('ready_for_evaluation', False),
                "last_watched_at": progress.get('last_watched_at'),
                "last_position": progress.get('last_position', 0)
            })
    
    # Get learning path progress
    path = await db.learning_path.find().sort("order", 1).to_list(100)
    
    # Create progress map from already fetched progress_list
    progress_map = {p['video_id']: p for p in progress_list}
    
    path_progress = {
        "total_videos": len(path),
        "completed_videos": 0
    }
    
    for item in path:
        progress = progress_map.get(item['video_id'])
        if progress and progress.get('watched_count', 0) > 0:
            path_progress['completed_videos'] += 1
    
    return {
        "videos": result,
        "path_progress": path_progress
    }

# ============== Learning Path Sections (levels with evaluations) ==============

class PathSectionCreate(BaseModel):
    name: str
    category_id: str
    order: int = 0
    keywords: List[str] = []
    pass_score: int = 60
    subtitle: str = ""
    description: str = ""
    video_ids: List[str] = []
    intro_video_id: str = ""

class PathSectionUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[str] = None
    order: Optional[int] = None
    keywords: Optional[List[str]] = None
    pass_score: Optional[int] = None
    written_questions: Optional[List[dict]] = None
    is_active: Optional[bool] = None
    subtitle: Optional[str] = None
    description: Optional[str] = None
    phrases: Optional[List[dict]] = None
    video_ids: Optional[List[str]] = None
    intro_video_id: Optional[str] = None  # "" clears it

@api_router.post("/path-sections", dependencies=[Depends(require_full_admin)])
async def create_path_section(data: PathSectionCreate):
    section = {
        "id": str(uuid.uuid4()),
        "name": data.name,
        "category_id": data.category_id,
        "order": data.order,
        "keywords": data.keywords,
        "pass_score": max(0, min(100, data.pass_score)),
        "subtitle": data.subtitle.strip(),
        "description": data.description.strip(),
        "video_ids": list(dict.fromkeys(data.video_ids)),
        "intro_video_id": (data.intro_video_id or "").strip(),
        "written_questions": [],
        "phrases": [],
        "is_active": True,
        "created_at": datetime.utcnow(),
    }
    await db.path_sections.insert_one(section)
    return serialize_doc(section)

@api_router.get("/path-sections")
async def list_path_sections(role: str = Depends(require_admin)):
    sections = await db.path_sections.find().sort("order", 1).to_list(100)
    return [serialize_doc(s) for s in sections]

@api_router.put("/path-sections/{section_id}", dependencies=[Depends(require_full_admin)])
async def update_path_section(section_id: str, data: PathSectionUpdate):
    update = {k: v for k, v in data.dict().items() if v is not None}
    if "pass_score" in update:
        update["pass_score"] = max(0, min(100, update["pass_score"]))
    if "phrases" in update:
        update["phrases"] = [_clean_phrase(p) for p in update["phrases"] if (p or {}).get("en")]
    if "video_ids" in update:
        update["video_ids"] = list(dict.fromkeys(v for v in update["video_ids"] if v))
    if not update:
        raise HTTPException(status_code=422, detail="Nothing to update")
    result = await db.path_sections.update_one({"id": section_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Section not found")
    section = await db.path_sections.find_one({"id": section_id})
    return serialize_doc(section)

@api_router.delete("/path-sections/{section_id}", dependencies=[Depends(require_full_admin)])
async def delete_path_section(section_id: str):
    result = await db.path_sections.delete_one({"id": section_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Section not found")
    await db.path_eval_results.delete_many({"section_id": section_id})
    await db.path_audio_items.delete_many({"section_id": section_id})
    await db.path_practice.delete_many({"section_id": section_id})
    return {"message": "Section deleted"}

# ---- Level phrases (vocabulary + practice) ----

PHRASE_FACILITIES = ("ground", "tower", "approach", "atis")

def _clean_phrase(p: dict) -> dict:
    """Normalise one key phrase of a level."""
    opts = [str(o).strip() for o in (p.get("options") or []) if str(o).strip()][:4]
    try:
        correct = int(p.get("correct", 0))
    except (TypeError, ValueError):
        correct = 0
    fac = str(p.get("facility") or "ground").lower()
    return {
        "id": p.get("id") or str(uuid.uuid4()),
        "en": str(p.get("en", "")).strip(),
        "es": str(p.get("es", "")).strip(),
        "facility": fac if fac in PHRASE_FACILITIES else "ground",
        "atc": str(p.get("atc", "")).strip(),
        "pilot": str(p.get("pilot", "")).strip(),
        "question": str(p.get("question", "")).strip(),
        "options": opts,
        "correct": correct if 0 <= correct < len(opts) else 0,
    }

@api_router.post("/path-sections/{section_id}/generate-phrases", dependencies=[Depends(require_full_admin)])
async def generate_section_phrases(section_id: str):
    """AI writes the key phrases of a level (with example exchange and a quiz question). Admin can edit them."""
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    keywords = section.get("keywords") or []
    if not keywords:
        raise HTTPException(status_code=422, detail="La sección no tiene palabras clave definidas")
    chat = LlmChat(
        api_key=os.getenv("EMERGENT_LLM_KEY"),
        session_id=f"pathp_{section_id}_{int(time.time())}",
        system_message=(
            "You write vocabulary lessons of aviation English (FAA radiotelephony, US airports, general aviation) "
            "for Spanish-speaking student pilots. Return STRICT JSON only: an array of 8 to 12 objects, one per key "
            "phrase, ordered from the most basic to the most advanced, with keys: "
            "'en' (the standard phrase as heard on the radio, e.g. 'Hold short of runway one six left'), "
            "'es' (short natural Latin-American Spanish explanation of what it means / what the pilot must do), "
            "'facility' (one of ground, tower, approach, atis: who says or hears it), "
            "'atc' (a realistic full controller transmission using it, callsign like 'Skyhawk three victor' or 'November one two three alpha bravo'), "
            "'pilot' (the correct pilot readback or call for that transmission), "
            "'question' (in Spanish, tests understanding of the phrase), "
            "'options' (array of exactly 3 short Spanish answers, only one correct), "
            "'correct' (index 0-2 of the correct option; vary it between phrases). "
            "Use correct FAA phraseology, digits spoken as words in 'en', 'atc' and 'pilot'."
        ),
    ).with_model("openai", "gpt-4.1")
    prompt = f"Level: {section.get('name', '')}. {section.get('description', '')}\nKeywords: {', '.join(keywords)}"
    response = await chat.send_message(UserMessage(text=prompt))
    text = response.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    try:
        items = json.loads(text)
    except Exception:
        raise HTTPException(status_code=502, detail="La IA no devolvió un formato válido, intenta de nuevo")
    if isinstance(items, dict):  # {"phrases": [...]} instead of a bare array
        items = next((v for v in items.values() if isinstance(v, list)), [])
    phrases = [_clean_phrase(p) for p in items if isinstance(p, dict) and p.get("en")]
    await db.path_sections.update_one({"id": section_id}, {"$set": {"phrases": phrases}})
    return {"phrases": phrases}

def _phrase_audio(text: str, facility: str, radio: bool, pace: str = "clear", who: str = "atc",
                  ctrl: Optional[str] = None) -> Optional[bytes]:
    """'real': exactly like the ATC simulator (controller speed + VHF radio chain; a pilot voice for who=pilot).
    'clear': slow and clear, to study the phrase."""
    import atc_radio as ar
    def build():
        if pace == "real":
            role = "atis" if facility == "atis" else ("p1" if who == "pilot" else "atc")
            vid = ar.VOICES["atis"] if role == "atis" else (ar.VOICES["p1"] if role == "p1" else ar.voice_for_facility(facility, ctrl))
            sp = ar.pace(role)
            raw = ar._tts(text, vid, sp)
            if not raw:
                return None
            data = ar._decode(raw, sp / min(sp, ar.TTS_MAX_SPEED))
            if radio:
                data = ar.radioize(data, controller=role == "atc", dist_nm=3.0 if role == "p1" else None)
            return ar._encode(data)
        vid = ar.VOICES["atis"] if facility == "atis" else ar.voice_for_facility(facility, ctrl)
        raw = ar._tts(text, vid, 1.0)
        if not raw:
            return None
        data = ar._decode(raw)
        if radio:
            data = ar.radioize(data, controller=facility != "atis")
        return ar._encode(data)
    return ar._cached(f"phrase3|{ar.controller_name(ctrl)}|{pace}|{int(radio)}|{who}|{facility}|{text}", build)

@api_router.get("/path/phrase-audio")
async def path_phrase_audio(text: str, facility: str = "ground", radio: int = 1, pace: str = "", who: str = "atc",
                            voice: str = ""):
    """TTS of a lesson phrase, cached on disk. With the radio effect it sounds like the ATC simulator (real controller
    pace) unless pace=clear; without it, slow and clear. voice = controller of this practice (brian, roger, sarah)."""
    text = text.strip()
    if not text or len(text) > 300:
        raise HTTPException(status_code=422, detail="Texto inválido")
    fac = facility if facility in PHRASE_FACILITIES else "ground"
    pace = pace if pace in ("real", "clear") else ("real" if radio else "clear")
    mp3 = await run_in_threadpool(_phrase_audio, text, fac, bool(radio), pace, "pilot" if who == "pilot" else "atc", voice)
    if not mp3:
        raise HTTPException(status_code=503, detail="Audio no disponible")
    return Response(content=mp3, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})

@api_router.get("/path/exchange-audio")
async def path_exchange_audio(atc: str, pilot: str, facility: str = "ground", voice: str = ""):
    """Controller instruction + pilot readback as two keyed transmissions, as heard in the ATC simulator."""
    import atc_radio as ar
    atc, pilot = atc.strip(), pilot.strip()
    if not atc or not pilot or len(atc) > 300 or len(pilot) > 300:
        raise HTTPException(status_code=422, detail="Texto inválido")
    fac = facility if facility in PHRASE_FACILITIES else "ground"
    b64, _ = await run_in_threadpool(ar.exchange, [("atc", atc), ("pilot", pilot)], fac, "p1", 3.0, False, voice)
    if not b64:
        raise HTTPException(status_code=503, detail="Audio no disponible")
    return Response(content=base64.b64decode(b64), media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})

@api_router.get("/path-sections/{section_id}/readback")
async def get_readback_quiz(section_id: str, n: int = 8):
    """Readback challenge cards for the level's Práctica step (built from the ATC trainer airports)."""
    import readback
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    cat = await db.categories.find_one({"id": section.get("category_id")})
    cards = await run_in_threadpool(readback.build_quiz, (cat or {}).get("name", ""), max(4, min(12, n)))
    return {"cards": cards, "pass_score": section.get("pass_score", 60)}

class PracticeUpdate(BaseModel):
    learned: List[str] = []
    score: Optional[int] = None

@api_router.post("/path-sections/{section_id}/practice/{access_code}")
async def save_section_practice(section_id: str, access_code: str, data: PracticeUpdate):
    """Record phrases the student went through and the best practice-quiz score of a level."""
    update: dict = {"$set": {"updated_at": datetime.utcnow()}}
    if data.learned:
        update["$addToSet"] = {"learned": {"$each": data.learned[:200]}}
    if data.score is not None:
        update["$max"] = {"quiz_best": max(0, min(100, data.score))}
    await db.path_practice.update_one({"section_id": section_id, "access_code": access_code}, update, upsert=True)
    doc = await db.path_practice.find_one({"section_id": section_id, "access_code": access_code})
    return {"learned": doc.get("learned", []), "quiz_best": doc.get("quiz_best", 0)}

# ---------- Pronunciation practice (Azure Speech pronunciation assessment) ----------

@api_router.get("/path-sections/{section_id}/pronunciation/{access_code}")
async def get_pronunciation(section_id: str, access_code: str):
    """The level's phrases to say aloud, with the student's best score for each."""
    import pronunciation
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    doc = await db.path_practice.find_one({"section_id": section_id, "access_code": access_code}) or {}
    best = doc.get("pron") or {}
    phrases = [{"id": p.get("id"), "en": p.get("en", ""), "es": p.get("es", ""), "facility": p.get("facility", "ground"),
                "best": best.get(p.get("id"))}
               for p in (section.get("phrases") or []) if p.get("id") and p.get("en")]
    return {"phrases": phrases, "configured": pronunciation.configured()}

@api_router.post("/path-sections/{section_id}/pronunciation/{access_code}")
async def assess_pronunciation(section_id: str, access_code: str, phrase_id: str = Form(...), audio: UploadFile = File(...)):
    """Score a recording of one phrase word by word and phoneme by phoneme, with tips in Spanish."""
    import pronunciation
    if not pronunciation.configured():
        raise HTTPException(status_code=503, detail="La evaluación de pronunciación no está configurada")
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    phrase = next((p for p in (section.get("phrases") or []) if p.get("id") == phrase_id), None)
    if not phrase:
        raise HTTPException(status_code=404, detail="Phrase not found")
    data = await audio.read()
    if not data or len(data) > 5_000_000:
        raise HTTPException(status_code=422, detail="Grabación inválida")
    ext = (audio.filename or "rec.m4a").rsplit(".", 1)[-1]
    try:
        wav = await run_in_threadpool(pronunciation.to_wav16k, data, ext, FFMPEG_PATH)
    except Exception as e:
        logger.warning(f"pronunciation: audio conversion failed: {e}")
        return {"ok": False, "reason": "short", "message": "La grabación quedó muy corta. Mantén el micrófono un poco más."}
    shown, ref = pronunciation.reference(phrase["en"])
    try:
        raw = await run_in_threadpool(pronunciation.assess, wav, " ".join(ref))
    except Exception as e:
        logger.error(f"pronunciation: Azure request failed: {e}")
        raise HTTPException(status_code=502, detail="No se pudo evaluar la pronunciación. Intenta de nuevo.")
    result = pronunciation.feedback(raw, phrase["en"])
    if result.get("ok"):
        await db.path_practice.update_one(
            {"section_id": section_id, "access_code": access_code},
            {"$max": {f"pron.{phrase_id}": result["score"]}, "$set": {"updated_at": datetime.utcnow()}},
            upsert=True,
        )
    return result

@api_router.post("/path-sections/{section_id}/generate-questions", dependencies=[Depends(require_full_admin)])
async def generate_section_questions(section_id: str):
    """AI generates written evaluation questions from the section keywords. Admin can edit them afterwards."""
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    keywords = section.get("keywords") or []
    if not keywords:
        raise HTTPException(status_code=422, detail="La sección no tiene palabras clave definidas")

    api_key = os.getenv("EMERGENT_LLM_KEY")
    chat = LlmChat(
        api_key=api_key,
        session_id=f"pathq_{section_id}_{int(time.time())}",
        system_message=(
            "You create written evaluation questions for aviation English (ATC communications) students. "
            "Return STRICT JSON only: an array of exactly 5 objects with keys 'question' (in Spanish, asking about "
            "the meaning/usage of an aviation English keyword or phrase) and 'expected_answer' (concise ideal answer in Spanish). "
            "Questions must test understanding of the given keywords as used in real ATC communications."
        ),
    ).with_model("openai", "gpt-4.1")
    response = await chat.send_message(UserMessage(text=f"Keywords: {', '.join(keywords)}"))
    text = response.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    questions = json.loads(text)
    written = [
        {"id": str(uuid.uuid4()), "question": q["question"], "expected_answer": q["expected_answer"]}
        for q in questions if q.get("question")
    ]
    await db.path_sections.update_one({"id": section_id}, {"$set": {"written_questions": written}})
    return {"written_questions": written}

async def _section_progress(section: dict, progress_map: dict, passed_map: dict):
    """Compute a student's completion state for one section."""
    chosen = section.get("video_ids") or []
    if chosen:
        # Videos picked for this level in the admin, in the admin's order
        found = await db.videos.find({"id": {"$in": chosen}, "is_published": {"$ne": False}}).to_list(200)
        by_id = {v["id"]: v for v in found}
        videos = [by_id[i] for i in chosen if i in by_id]
    else:
        # Fallback: every published video of the level's category.
        # Videos store category NAMES ("category" / "categories"), sections store the id.
        cat_id = section["category_id"]
        match = [{"category_ids": cat_id}, {"category_id": cat_id}]
        cat = await db.categories.find_one({"id": cat_id})
        if cat and cat.get("name"):
            match += [{"category": cat["name"]}, {"categories": cat["name"]}]
        videos = await db.videos.find({
            "$or": match,
            "is_published": {"$ne": False},
        }).sort("created_at", 1).to_list(200)
    # The level's lesson video ("Clase" step) is not one of its radio videos
    intro_id = section.get("intro_video_id") or ""
    videos = [v for v in videos if v["id"] != intro_id]
    video_list = []
    completed_count = 0
    for v in videos:
        vd = serialize_doc(v)
        p = progress_map.get(v["id"], {})
        vd["completed"] = p.get("completed", False)
        vd["watched_count"] = p.get("watched_count", 0)
        if vd["completed"]:
            completed_count += 1
        video_list.append(vd)
    written_passed = passed_map.get((section["id"], "written"), False)
    audio_passed = passed_map.get((section["id"], "audio"), False)
    videos_done = completed_count == len(video_list) and len(video_list) > 0 if video_list else True
    section_completed = videos_done and written_passed and audio_passed
    return video_list, completed_count, written_passed, audio_passed, section_completed

async def _intro_video(section: dict, progress_map: dict):
    """The level's lesson video for the "Clase" step (shown even if hidden from the video list)."""
    vid = section.get("intro_video_id")
    if not vid:
        return None
    v = await db.videos.find_one({"id": vid}, {"_id": 0, "subtitles": 0})
    if not v or v.get("is_processing"):
        return None
    p = progress_map.get(vid, {})
    return {
        "id": v["id"],
        "title": v.get("title", ""),
        "duration": v.get("duration"),
        "completed": p.get("completed", False),
    }

@api_router.get("/path-sections/student/{access_code}")
async def get_student_path_sections(access_code: str):
    """Sections in order with unlock/completion state for a student."""
    sections = await db.path_sections.find({"is_active": True}).sort("order", 1).to_list(100)
    if not sections:
        return {"sections": [], "in_progress": True}

    progress_list = await db.user_progress.find({"access_code": access_code}).to_list(1000)
    progress_map = {p["video_id"]: p for p in progress_list}
    results = await db.path_eval_results.find({"access_code": access_code, "passed": True}).to_list(500)
    passed_map = {(r["section_id"], r["eval_type"]): True for r in results}
    practice = await db.path_practice.find({"access_code": access_code}).to_list(500)
    practice_map = {p["section_id"]: p for p in practice}

    out = []
    previous_completed = True  # first section is always unlocked
    for s in sections:
        videos, completed_count, written_passed, audio_passed, section_completed = \
            await _section_progress(s, progress_map, passed_map)
        out.append({
            "id": s["id"],
            "name": s["name"],
            "order": s["order"],
            "category_id": s["category_id"],
            "pass_score": s.get("pass_score", 60),
            "has_written_questions": bool(s.get("written_questions")),
            "keywords_count": len(s.get("keywords") or []),
            "keywords": s.get("keywords") or [],
            "subtitle": s.get("subtitle", ""),
            "description": s.get("description", ""),
            "phrases": s.get("phrases") or [],
            "learned": [i for i in practice_map.get(s["id"], {}).get("learned", [])
                        if any(p.get("id") == i for p in (s.get("phrases") or []))],
            "quiz_best": practice_map.get(s["id"], {}).get("quiz_best", 0),
            "pron": {k: v for k, v in (practice_map.get(s["id"], {}).get("pron") or {}).items()
                     if any(p.get("id") == k for p in (s.get("phrases") or []))},
            "intro_video": await _intro_video(s, progress_map),
            "videos": videos,
            "videos_completed": completed_count,
            "written_passed": written_passed,
            "audio_passed": audio_passed,
            "completed": section_completed,
            "unlocked": previous_completed,
        })
        previous_completed = section_completed
    return {"sections": out, "in_progress": False}

@api_router.get("/path-sections/{section_id}/written-eval")
async def get_written_eval(section_id: str):
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    questions = [
        {"id": q["id"], "question": q["question"]}
        for q in section.get("written_questions") or []
    ]
    if not questions:
        raise HTTPException(status_code=422, detail="Esta sección aún no tiene preguntas. Pide al administrador que las genere.")
    return {"questions": questions, "pass_score": section.get("pass_score", 60)}

class WrittenEvalSubmit(BaseModel):
    answers: List[dict]  # [{question_id, answer}]

@api_router.post("/path-sections/{section_id}/written-eval/{access_code}")
async def submit_written_eval(section_id: str, access_code: str, body: WrittenEvalSubmit):
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    questions = {q["id"]: q for q in section.get("written_questions") or []}
    pairs = []
    for a in body.answers:
        q = questions.get(a.get("question_id"))
        if q:
            pairs.append({"question": q["question"], "expected": q["expected_answer"], "answer": a.get("answer", "")})
    if not pairs:
        raise HTTPException(status_code=422, detail="No answers provided")

    api_key = os.getenv("EMERGENT_LLM_KEY")
    chat = LlmChat(
        api_key=api_key,
        session_id=f"pathgrade_{section_id}_{access_code}_{int(time.time())}",
        system_message=(
            "You grade a student's written answers about aviation English keywords. For each item compare the "
            "student's answer to the expected answer (meaning matters, not exact wording; answers may be in Spanish "
            "or English). Return STRICT JSON only: {\"scores\": [0-100 per item in order], \"feedback\": \"short overall feedback in Spanish\"}."
        ),
    ).with_model("openai", "gpt-4.1")
    response = await chat.send_message(UserMessage(text=json.dumps(pairs, ensure_ascii=False)))
    text = response.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    graded = json.loads(text)
    scores = graded.get("scores", [])
    score = round(sum(scores) / len(scores)) if scores else 0
    pass_score = section.get("pass_score", 60)
    passed = score >= pass_score

    await db.path_eval_results.insert_one({
        "id": str(uuid.uuid4()),
        "access_code": access_code,
        "section_id": section_id,
        "eval_type": "written",
        "score": score,
        "passed": passed,
        "created_at": datetime.utcnow(),
    })
    return {"score": score, "passed": passed, "pass_score": pass_score, "feedback": graded.get("feedback", "")}

@api_router.get("/path-sections/{section_id}/audio-eval/{access_code}")
async def get_audio_eval(section_id: str, access_code: str):
    """Generate the audio evaluation: a listening phrase (radio audio to transcribe)
    and a speaking phrase (student records reading it)."""
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    keywords = section.get("keywords") or []

    api_key = os.getenv("EMERGENT_LLM_KEY")
    chat = LlmChat(
        api_key=api_key,
        session_id=f"pathaudio_{section_id}_{access_code}_{int(time.time())}",
        system_message=(
            "You create ATC radio evaluation phrases for aviation English students. Return STRICT JSON only: "
            "{\"listening_phrase\": \"realistic ATC transmission in English using some of the given keywords, max 20 words\", "
            "\"speaking_phrase\": \"realistic pilot transmission in English using some of the given keywords, max 15 words\"}."
        ),
    ).with_model("openai", "gpt-4.1")
    response = await chat.send_message(UserMessage(text=f"Keywords: {', '.join(keywords) if keywords else 'standard ATC phraseology'}"))
    text = response.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    phrases = json.loads(text)
    listening_phrase = phrases["listening_phrase"]
    speaking_phrase = phrases["speaking_phrase"]

    # Generate radio-effect audio for the listening part
    audio_base64 = None
    try:
        tts = OpenAITextToSpeech(api_key=api_key)
        audio_bytes = await tts.generate_speech(
            text=listening_phrase, model="tts-1-hd", voice="onyx", speed=1.1
        )
        audio_base64 = base64.b64encode(apply_radio_effect(audio_bytes)).decode("utf-8")
    except Exception as e:
        logger.error(f"Audio eval TTS failed: {e}")

    item = {
        "id": str(uuid.uuid4()),
        "section_id": section_id,
        "access_code": access_code,
        "listening_phrase": listening_phrase,
        "speaking_phrase": speaking_phrase,
        "created_at": datetime.utcnow(),
    }
    await db.path_audio_items.insert_one(item)
    return {
        "item_id": item["id"],
        "audio_base64": audio_base64,
        "speaking_phrase": speaking_phrase,
        "pass_score": section.get("pass_score", 60),
    }

class AudioEvalSubmit(BaseModel):
    item_id: str
    listening_answer: str = ""
    speaking_transcript: str = ""

@api_router.post("/path-sections/{section_id}/audio-eval/{access_code}")
async def submit_audio_eval(section_id: str, access_code: str, body: AudioEvalSubmit):
    section = await db.path_sections.find_one({"id": section_id})
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    item = await db.path_audio_items.find_one({"id": body.item_id, "access_code": access_code})
    if not item:
        raise HTTPException(status_code=404, detail="Evaluation item not found")

    api_key = os.getenv("EMERGENT_LLM_KEY")
    chat = LlmChat(
        api_key=api_key,
        session_id=f"pathaudiograde_{body.item_id}",
        system_message=(
            "You grade an aviation English audio evaluation. Item 1 (listening): compare what the student wrote "
            "against the actual transmitted phrase - grade comprehension 0-100 (minor spelling issues are fine). "
            "Item 2 (speaking): compare the transcript of the student's spoken recording against the phrase they had "
            "to say - grade accuracy 0-100. Return STRICT JSON only: "
            "{\"listening_score\": int, \"speaking_score\": int, \"feedback\": \"short feedback in Spanish\"}."
        ),
    ).with_model("openai", "gpt-4.1")
    payload = {
        "listening_expected": item["listening_phrase"],
        "listening_student_wrote": body.listening_answer,
        "speaking_expected": item["speaking_phrase"],
        "speaking_student_said": body.speaking_transcript,
    }
    response = await chat.send_message(UserMessage(text=json.dumps(payload, ensure_ascii=False)))
    text = response.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    graded = json.loads(text)
    score = round((graded.get("listening_score", 0) + graded.get("speaking_score", 0)) / 2)
    pass_score = section.get("pass_score", 60)
    passed = score >= pass_score

    await db.path_eval_results.insert_one({
        "id": str(uuid.uuid4()),
        "access_code": access_code,
        "section_id": section_id,
        "eval_type": "audio",
        "score": score,
        "passed": passed,
        "created_at": datetime.utcnow(),
    })
    return {
        "score": score,
        "passed": passed,
        "pass_score": pass_score,
        "listening_score": graded.get("listening_score", 0),
        "speaking_score": graded.get("speaking_score", 0),
        "listening_expected": item["listening_phrase"],
        "feedback": graded.get("feedback", ""),
    }

# Include the router in the main app
app.include_router(api_router)

# ATC Trainer (new simulator engine) — registered as its own router
import atc_trainer
atc_trainer.init(db, os.getenv("EMERGENT_LLM_KEY"), apply_radio_effect)
app.include_router(atc_trainer.router)

app.add_middleware(
    CORSMiddleware,
    # Browsers only (the iOS/Android app is not subject to CORS): the Emergent web preview and
    # production domains, local development, plus any origin listed in CORS_ORIGINS (comma separated).
    allow_origins=[o.strip() for o in (os.environ.get("CORS_ORIGINS") or "").split(",") if o.strip()],
    allow_origin_regex=r"^(https://([a-z0-9-]+\.)*(emergentagent\.com|emergent\.host|emergent\.sh)|http://(localhost|127\.0\.0\.1)(:\d+)?)$",
    allow_credentials=False,  # no cookies are used; auth goes in headers
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
