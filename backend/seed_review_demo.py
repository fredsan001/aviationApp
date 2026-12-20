"""Demo data for App Review (and sales demos). Idempotent: safe to run many times.

Creates, in the database the backend is connected to:
  * a demo student code with progress already made: videos watched, a favourite, level 1 of the
    path with vocabulary learned, a practice score and pronunciation scores;
  * a second demo student code with no progress (to see the app from zero);
  * if the database has no content at all, one sample category and one path level so the
    student screens are not empty.
Both codes never expire and are not locked to one device (is_demo).

The admin side for App Review is the REVIEW_ADMIN_PASSWORD account (see server.py): it is not
stored in the database, only in the backend environment.

Environment:
  MONGO_URL, DB_NAME          database (same as the backend)
  REVIEW_DEMO_CODE            demo student code, e.g. REVIEW-7KQ4 (required, 4-20 letters/digits/-)
  REVIEW_ADMIN_PASSWORD       only checked here, so you are warned if it is missing

Run it:
  * on the server/shell:   cd backend && python seed_review_demo.py
  * on Emergent (no shell): set SEED_REVIEW_DEMO=true with the variables above in the
    deployment environment and redeploy; the backend runs this at startup.
"""
import asyncio
import os
import re
import sys
import uuid
from datetime import datetime, timedelta

CODE_RE = re.compile(r"[A-Z0-9-]{4,20}")

SAMPLE_PHRASES = [
    {"en": "Cessna one two three alpha bravo", "es": "Matrícula leída con el alfabeto OACI", "facility": "ground"},
    {"en": "Runway one six left", "es": "Pista uno seis izquierda", "facility": "tower"},
    {"en": "Hold short of runway one six left", "es": "Mantenga antes de la pista uno seis izquierda", "facility": "ground"},
    {"en": "Taxi via alpha", "es": "Rueda por la calle de rodaje Alfa", "facility": "ground"},
    {"en": "Squawk four two one five", "es": "Ponga el transpondedor en 4215", "facility": "tower"},
    {"en": "Say again", "es": "Pida que repitan la información", "facility": "ground"},
    {"en": "Altimeter three zero one two", "es": "Altímetro 30.12", "facility": "atis"},
    {"en": "Contact tower one one eight point five", "es": "Contacte a la torre en 118.5", "facility": "ground"},
]


def demo_codes(base: str):
    base = re.sub(r"\s+", "", base or "").upper()
    if not CODE_RE.fullmatch(base):
        raise SystemExit("REVIEW_DEMO_CODE must be 4-20 letters, digits or dashes (e.g. REVIEW-7KQ4).")
    fresh = (base[:18] + "-0") if len(base) <= 18 else base[:-2] + "-0"
    return base, fresh


async def seed(db, base_code: str, log=print) -> dict:
    now = datetime.utcnow()
    main_code, fresh_code = demo_codes(base_code)
    summary = {"student_code": main_code, "fresh_student_code": fresh_code}

    # ---- content: only if the database is empty -------------------------------------------
    sections = await db.path_sections.find({"is_active": True}).sort("order", 1).to_list(100)
    if not sections:
        cat = await db.categories.find_one({}) or None
        if not cat:
            cat = {"id": str(uuid.uuid4()), "name": "Fundamentos", "description": "Alfabeto, números y frases básicas",
                   "order": 0, "created_at": now}
            await db.categories.insert_one(cat)
            log("created sample category")
        section = {
            "id": str(uuid.uuid4()), "name": "Fundamentos", "category_id": cat["id"], "order": 0,
            "keywords": ["phonetic alphabet", "tree", "fife", "niner", "runway", "hold short"],
            "pass_score": 60, "subtitle": "Alfabeto, números y frases básicas",
            "description": "Deletrea matrículas con el alfabeto OACI y di números como en la radio.",
            "video_ids": [], "intro_video_id": "", "written_questions": [], "is_active": True,
            "phrases": [dict(p, id=str(uuid.uuid4()), atc=p["en"], pilot=p["en"], question="") for p in SAMPLE_PHRASES],
            "created_at": now,
        }
        await db.path_sections.insert_one(section)
        sections = [section]
        log("created sample path level")
    summary["path_levels"] = len(sections)

    # ---- the two demo student codes ---------------------------------------------------------
    for code, name in ((main_code, "App Review · con progreso"), (fresh_code, "App Review · nuevo")):
        await db.access_codes.update_one(
            {"code": code},
            {"$set": {"client_name": name, "is_active": True, "is_demo": True, "expires_at": None,
                      "student_full_name": "App Review"},
             "$unset": {"registered_device_id": "", "device_registered_at": ""},
             "$setOnInsert": {"id": str(uuid.uuid4()), "code": code, "created_at": now}},
            upsert=True,
        )

    # ---- progress for the main demo code ----------------------------------------------------
    path_items = await db.learning_path.find().sort("order", 1).to_list(100)
    video_ids = [i["video_id"] for i in path_items]
    for sid in (sections[0].get("video_ids") or []):
        if sid not in video_ids:
            video_ids.insert(0, sid)
    if len(video_ids) < 3:
        extra = await db.videos.find({"is_published": {"$ne": False}}, {"id": 1}).sort("created_at", 1).to_list(10)
        video_ids += [v["id"] for v in extra if v["id"] not in video_ids]
    watched = video_ids[:3]
    for i, vid in enumerate(watched):
        await db.user_progress.update_one(
            {"access_code": main_code, "video_id": vid},
            {"$set": {"watched_count": 3 - i, "last_position": 0, "completed": True, "is_favorite": i == 0,
                      "ready_for_evaluation": False, "updated_at": now - timedelta(days=i),
                      "last_watched_at": now - timedelta(days=i)},
             "$setOnInsert": {"id": str(uuid.uuid4())}},
            upsert=True,
        )
    summary["videos_watched"] = len(watched)

    first = sections[0]
    phrases = first.get("phrases") or []
    learned = [p["id"] for p in phrases[: max(1, len(phrases) // 2)] if p.get("id")]
    pron = {p["id"]: s for p, s in zip(phrases[:3], (91, 74, 63)) if p.get("id")}
    await db.path_practice.update_one(
        {"section_id": first["id"], "access_code": main_code},
        {"$set": {"learned": learned, "quiz_best": 85, "pron": pron, "updated_at": now}},
        upsert=True,
    )
    summary["level_1_phrases_learned"] = len(learned)
    return summary


async def _main():
    try:
        from dotenv import load_dotenv
        from pathlib import Path
        load_dotenv(Path(__file__).parent / ".env")
    except Exception:
        pass
    from motor.motor_asyncio import AsyncIOMotorClient
    code = os.environ.get("REVIEW_DEMO_CODE", "")
    if not code:
        raise SystemExit("Set REVIEW_DEMO_CODE (see backend/review_demo.example.env).")
    if not os.environ.get("REVIEW_ADMIN_PASSWORD"):
        print("WARNING: REVIEW_ADMIN_PASSWORD is not set: App Review will not be able to open the admin panel.")
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    try:
        summary = await seed(client[os.environ["DB_NAME"]], code)
    finally:
        client.close()
    for k, v in summary.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
