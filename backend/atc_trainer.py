"""
AeroEnglish ATC Trainer (new simulator engine) — Phase 1.

Self-contained module: one playable scenario (VFR Arrival, Class D) end-to-end,
voice via ElevenLabs (TTS + STT) with graceful text-mode fallback when no key,
LLM-driven controller + instructor, and an evidence-based debrief.

The legacy /api/atc/* simulator in server.py is left untouched.
"""
import os
import io
import json
import re
import base64
import uuid
import logging
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/atc/trainer")

# Injected from server.py
_db = None
_llm_key = None
_radio_effect = None


def init(db, llm_key: Optional[str], radio_effect_fn=None):
    global _db, _llm_key, _radio_effect
    _db = db
    _llm_key = llm_key
    _radio_effect = radio_effect_fn


# ---------------------------------------------------------------------------
# ElevenLabs voices (realistic default public voices, configurable later)
# ---------------------------------------------------------------------------
ELEVEN_VOICES = {
    "ground": "TxGEqnHWrfWFTfGW9XjX",    # Josh
    "tower": "pNInz6obpgDQGcFmaJgB",      # Adam
    "approach": "onwK4e9ZLuTAKqWW03F9",   # Daniel
    "atis": "21m00Tcm4TlvDq8ikWAM",       # Rachel
    "default": "pNInz6obpgDQGcFmaJgB",    # Adam
}
ELEVEN_MODEL = "eleven_multilingual_v2"


def _voice_for_facility(facility: str) -> str:
    f = (facility or "").lower()
    if "ground" in f:
        return ELEVEN_VOICES["ground"]
    if "atis" in f or "information" in f:
        return ELEVEN_VOICES["atis"]
    if "approach" in f or "departure" in f or "center" in f:
        return ELEVEN_VOICES["approach"]
    if "tower" in f or "traffic" in f:
        return ELEVEN_VOICES["tower"]
    return ELEVEN_VOICES["default"]


def _eleven_key() -> Optional[str]:
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    return key or None


def voice_enabled() -> bool:
    return _eleven_key() is not None


def synth_speech(text: str, facility: str, radio_realism: bool = True) -> Optional[str]:
    """Return base64 mp3 for the given text, or None when voice is unavailable."""
    key = _eleven_key()
    if not key or not text or not text.strip():
        return None
    try:
        from elevenlabs import ElevenLabs, VoiceSettings
        client = ElevenLabs(api_key=key)
        audio_iter = client.text_to_speech.convert(
            text=text,
            voice_id=_voice_for_facility(facility),
            model_id=ELEVEN_MODEL,
            voice_settings=VoiceSettings(
                stability=0.55,
                similarity_boost=0.8,
                style=0.0,
                use_speaker_boost=True,
            ),
        )
        audio = b"".join(audio_iter)
        if radio_realism and _radio_effect is not None:
            try:
                audio = _radio_effect(audio)
            except Exception as e:  # noqa
                logger.warning(f"radio effect skipped: {e}")
        return base64.b64encode(audio).decode("utf-8")
    except Exception as e:
        logger.error(f"ElevenLabs TTS failed: {e}")
        return None


def transcribe_speech(audio_bytes: bytes) -> Optional[str]:
    key = _eleven_key()
    if not key:
        return None
    try:
        from elevenlabs import ElevenLabs
        client = ElevenLabs(api_key=key)
        resp = client.speech_to_text.convert(
            file=io.BytesIO(audio_bytes),
            model_id="scribe_v1",
        )
        return resp.text if hasattr(resp, "text") else str(resp)
    except Exception as e:
        logger.error(f"ElevenLabs STT failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Phonetic helpers
# ---------------------------------------------------------------------------
_PHON = {
    '0': 'zero', '1': 'one', '2': 'two', '3': 'three', '4': 'four', '5': 'five',
    '6': 'six', '7': 'seven', '8': 'eight', '9': 'niner',
    'A': 'Alpha', 'B': 'Bravo', 'C': 'Charlie', 'D': 'Delta', 'E': 'Echo',
    'F': 'Foxtrot', 'G': 'Golf', 'H': 'Hotel', 'I': 'India', 'J': 'Juliet',
    'K': 'Kilo', 'L': 'Lima', 'M': 'Mike', 'N': 'November', 'O': 'Oscar',
    'P': 'Papa', 'Q': 'Quebec', 'R': 'Romeo', 'S': 'Sierra', 'T': 'Tango',
    'U': 'Uniform', 'V': 'Victor', 'W': 'Whiskey', 'X': 'X-ray', 'Y': 'Yankee',
    'Z': 'Zulu',
}


def phonetic(callsign: str) -> str:
    return ' '.join(_PHON.get(c.upper(), c) for c in (callsign or ''))


# ---------------------------------------------------------------------------
# Scenario catalog — one playable + several "coming soon"
# ---------------------------------------------------------------------------
VNY = {
    "icao": "KVNY",
    "name": "Van Nuys",
    "class": "D",
    "runway": "16L",
    "pattern_alt_ft": 1800,
    "field_elev_ft": 802,
    "atis_letter": "Bravo",
    "weather": "Wind 290 at 7, visibility 10, few clouds 4000, altimeter 29.95",
    "frequencies": {
        "ATIS": "118.450",
        "Ground": "121.700",
        "Tower": "119.300",
        "Approach": "134.200",
    },
    "center": {"lat": 34.2098, "lon": -118.4898},
    "runways": [
        {"id": "16R/34L", "lat1": 34.2320, "lon1": -118.4894, "lat2": 34.2010, "lon2": -118.4840},
        {"id": "16L/34R", "lat1": 34.2286, "lon1": -118.4954, "lat2": 34.2112, "lon2": -118.4924},
    ],
    "charts": {
        "sectional_service": "VFR_Sectional",
        "tac_service": "VFR_Terminal",
        "attribution": "FAA Aeronautical Charts (public domain)",
        "effective": "Ciclo FAA vigente",
    },
}

# Left downwind arrival to runway 16L, approaching from the east (real lat/lon)
VNY_ROUTE = [
    {"lat": 34.2150, "lon": -118.3000, "alt_ft": 2500, "hdg": 270, "spd_kt": 110, "label": "10 mi Este"},
    {"lat": 34.2150, "lon": -118.4300, "alt_ft": 1800, "hdg": 270, "spd_kt": 100, "label": "Entrada circuito"},
    {"lat": 34.2080, "lon": -118.4820, "alt_ft": 1800, "hdg": 340, "spd_kt": 95, "label": "Viento en cola izq"},
    {"lat": 34.2320, "lon": -118.4810, "alt_ft": 1600, "hdg": 340, "spd_kt": 90, "label": "Mitad viento en cola"},
    {"lat": 34.2360, "lon": -118.4900, "alt_ft": 1300, "hdg": 250, "spd_kt": 85, "label": "Base"},
    {"lat": 34.2286, "lon": -118.4954, "alt_ft": 1000, "hdg": 160, "spd_kt": 75, "label": "Final 16L"},
    {"lat": 34.2140, "lon": -118.4930, "alt_ft": 802, "hdg": 160, "spd_kt": 65, "label": "Toma 16L"},
]
VNY_TRAFFIC = [
    {"id": "traffic1", "label": "Tráfico (Cessna)", "path": [
        {"lat": 34.2000, "lon": -118.5200}, {"lat": 34.2150, "lon": -118.5000},
        {"lat": 34.2300, "lon": -118.4850}, {"lat": 34.2450, "lon": -118.4700},
    ]},
]

SCENARIOS = {
    "vfr_arrival_classd": {
        "id": "vfr_arrival_classd",
        "name": "Llegada VFR — Espacio Clase D",
        "objective": "Contactar a la torre e integrarte al circuito para aterrizar en un aeropuerto Clase D.",
        "operation": "Llegada VFR",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "airport": VNY,
        "difficulty": "Básico",
        "est_minutes": 7,
        "playable": True,
        "briefing": (
            "Vuelas una aeronave de aviación general e ingresas al espacio aéreo Clase D de "
            "Van Nuys (KVNY), en el área terminal de Los Ángeles. Estás 10 millas al este, 2500 pies. "
            "Primero obtén el ATIS, luego contacta a la Torre, integra el circuito por viento en cola "
            "izquierdo a la pista 16L y aterriza. Cartas FAA reales — solo para entrenamiento."
        ),
        "start": {"lat": 34.2150, "lon": -118.3000, "alt_ft": 2500, "hdg": 270, "spd_kt": 110, "label": "Inicio"},
        "geo_route": VNY_ROUTE,
        "geo_traffic": VNY_TRAFFIC,
        "map_type": "faa_charts",
        "objectives": [
            {"id": "atis", "title": "Obtener ATIS", "detail": "Escucha el ATIS y anota la información vigente."},
            {"id": "initial_call", "title": "Llamada inicial a Torre", "detail": "Reporta posición, altitud, intención y la información ATIS."},
            {"id": "pattern_entry", "title": "Lectura de entrada al circuito", "detail": "Lee de vuelta la instrucción de ingreso (viento en cola izquierdo pista 16 izquierda)."},
            {"id": "midfield", "title": "Reporte en viento en cola", "detail": "Reporta a mitad de viento en cola izquierdo."},
            {"id": "landing", "title": "Lectura de autorización de aterrizaje", "detail": "Lee de vuelta 'cleared to land runway one six left'."},
        ],
        "expected": {"facility": "Van Nuys Tower", "frequency": "119.300"},
    },
    "vfr_departure_classd": {
        "id": "vfr_departure_classd", "name": "Salida / Rodaje VFR — Clase D",
        "objective": "Permiso de rodaje y salida VFR.", "operation": "Salida VFR",
        "environment": "Diurno, VMC", "airport": VNY, "difficulty": "Básico",
        "est_minutes": 6, "playable": False,
    },
    "flight_following": {
        "id": "flight_following", "name": "Flight Following (VFR)",
        "objective": "Solicitar y mantener seguimiento de tránsito.", "operation": "En ruta",
        "environment": "Diurno, VMC", "airport": VNY, "difficulty": "Intermedio",
        "est_minutes": 8, "playable": False,
    },
    "non_towered": {
        "id": "non_towered", "name": "Operación sin Torre (CTAF)",
        "objective": "Autoanuncios en aeropuerto no controlado.", "operation": "Circuito",
        "environment": "Diurno, VMC", "airport": VNY, "difficulty": "Básico",
        "est_minutes": 6, "playable": False,
    },
}

AIRCRAFT = [
    {"type": "Cessna 172", "category": "light"},
    {"type": "Piper Cherokee", "category": "light"},
    {"type": "Cirrus SR22", "category": "light"},
    {"type": "Diamond DA40", "category": "light"},
]


def _scenario_card(s: dict) -> dict:
    return {
        "id": s["id"], "name": s["name"], "objective": s["objective"],
        "operation": s["operation"], "environment": s["environment"],
        "airport_name": s["airport"]["name"], "airport_icao": s["airport"]["icao"],
        "difficulty": s["difficulty"], "est_minutes": s["est_minutes"],
        "playable": s.get("playable", False),
    }


# ---------------------------------------------------------------------------
# Director prompt
# ---------------------------------------------------------------------------
DIRECTOR_SYSTEM = """You are the simulation director for an aviation English training exercise. You play BOTH the Air Traffic Controller (speaking realistic FAA/ICAO English radio phraseology) AND a flight instructor (giving short comments IN SPANISH).

TRAINING AIRPORT (fictional): {airport_name} {icao}, Class {airspace}. Active runway {runway}. Pattern altitude {pattern_alt} ft. Weather: {weather}. ATIS information {atis}.
FREQUENCIES: ATIS {atis_freq}, Ground {gnd}, Tower {twr}, Approach {app}.
AIRCRAFT: {aircraft}, callsign {callsign} (spoken {callsign_phon}).
SCENARIO: VFR arrival. Pilot starts 10 miles east at 2500 ft and must contact Tower, enter a left downwind for runway {runway}, report midfield downwind, and get a landing clearance.

OBJECTIVES (ids): {objectives}

CONVERSATION SO FAR (most recent last):
{transcript}

The pilot just transmitted: "{pilot}"
Current mode: {mode} (guided = give helpful instructor hints; evaluation = minimal hints).

RULES:
- ATC text: ENGLISH, realistic, concise (<35 words), proper phraseology, numbers spoken individually ("runway two seven", "one thousand").
- Stay perfectly consistent with earlier clearances. Never contradict yourself.
- If the pilot reads back correctly, acknowledge ("readback correct"). If wrong, correct it.
- Progress the arrival naturally: initial call -> enter left downwind rwy {runway} -> report midfield downwind -> cleared to land rwy {runway}.
- Instructor comment: SHORT, in SPANISH, constructive. Empty string if nothing useful.
- Update objective statuses based ONLY on what the pilot has actually done. Status is one of: pending, active, done, needs_correction.
- If the pilot's transmission is empty, unintelligible, or just noise, DO NOT penalize: ask them to say again and keep objectives unchanged.
- session_complete = true ONLY after a landing clearance has been read back correctly.

Return ONLY valid minified JSON, no markdown, with this exact shape:
{{"atc":"<english atc transmission or empty>","facility":"Vega Tower","instructor":"<spanish comment or empty>","objectives":[{{"id":"atis","status":"done"}}],"readback_correct":true,"session_complete":false}}"""


DEBRIEF_SYSTEM = """You are an aviation English examiner. Produce an evidence-based debrief IN SPANISH for a training ATC session. Be fair and honest: never invent a numeric score if evidence is insufficient.

AIRPORT: {airport_name} {icao}, runway {runway}. Callsign {callsign}. Mode: {mode}.
OBJECTIVES: {objectives}
FINAL OBJECTIVE STATUSES: {obj_status}
USED_TEXT_MODE: {text_mode}  (if true, Delivery/pace metrics must be "N/A")

FULL TRANSCRIPT (pilot/atc/instructor):
{transcript}

Score four dimensions 0-100: procedure (Procedimiento), comprehension (Comprensión), phraseology (Fraseología), delivery (Entrega). For each, give 1-3 findings, EACH tied to concrete evidence (quote a transmission or name an objective).
If a CRITICAL objective (initial_call, landing) failed, the overall rating must reflect that even if other parts are fine.

Return ONLY valid minified JSON with this shape:
{{"overall_rating":"<spanish qualitative verdict>","overall_score":0,"dimensions":{{"procedure":{{"score":0,"findings":[{{"evidence":"...","comment":"..."}}]}},"comprehension":{{"score":0,"findings":[]}},"phraseology":{{"score":0,"findings":[]}},"delivery":{{"score":0,"findings":[]}}}},"recommendations":["..."],"annotated_transcript":[{{"role":"pilot","text":"...","note":"..."}}]}}"""


def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


async def _llm_json(system: str, user: str) -> Optional[dict]:
    if not _llm_key:
        return None
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        chat = LlmChat(api_key=_llm_key, session_id=str(uuid.uuid4()), system_message=system).with_model("openai", "gpt-4.1")
        resp = await chat.send_message(UserMessage(text=user))
        return _extract_json(resp)
    except Exception as e:
        logger.error(f"director LLM failed: {e}")
        return None


JSON_SYS = "You are an aviation ATC training simulation engine. Follow the instructions in the message exactly and respond with ONLY valid minified JSON (no markdown, no commentary)."


def _freq_equal(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.0005
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class CreateSessionReq(BaseModel):
    access_code: str
    scenario_id: str
    callsign: Optional[str] = None
    aircraft_type: Optional[str] = None
    mode: str = "guided"  # guided | evaluation
    text_mode: bool = False
    radio_realism: bool = True


class TransmitReq(BaseModel):
    message: str
    frequency: Optional[str] = None
    is_text: bool = False  # pilot typed instead of spoke


class TuneReq(BaseModel):
    frequency: str


class TransponderReq(BaseModel):
    code: Optional[str] = None
    ident: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/config")
async def get_config():
    return {"voice_enabled": voice_enabled(), "aircraft": AIRCRAFT}


@router.get("/scenarios")
async def list_scenarios():
    return [_scenario_card(s) for s in SCENARIOS.values()]


@router.get("/scenarios/{scenario_id}")
async def scenario_detail(scenario_id: str):
    s = SCENARIOS.get(scenario_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scenario not found")
    if not s.get("playable"):
        return {**_scenario_card(s), "playable": False, "coming_soon": True}
    return {
        **_scenario_card(s),
        "briefing": s["briefing"],
        "airport": s["airport"],
        "weather": s["airport"]["weather"],
        "atis_letter": s["airport"]["atis_letter"],
        "frequencies": s["airport"]["frequencies"],
        "objectives": s["objectives"],
        "start": s["start"],
        "map_type": s.get("map_type", "schematic"),
        "geo_route": s.get("geo_route", []),
        "geo_traffic": s.get("geo_traffic", []),
        "charts": s["airport"].get("charts"),
        "center": s["airport"].get("center"),
        "runways": s["airport"].get("runways", []),
        "voice_enabled": voice_enabled(),
    }


@router.post("/sessions")
async def create_session(req: CreateSessionReq):
    s = SCENARIOS.get(req.scenario_id)
    if not s or not s.get("playable"):
        raise HTTPException(status_code=400, detail="Scenario not available")
    # Validate access code owns the session
    code = await _db.access_codes.find_one({"code": req.access_code.upper()})
    if not code:
        raise HTTPException(status_code=403, detail="INVALID_CODE")

    callsign = (req.callsign or "N428AE").upper().strip()
    aircraft = req.aircraft_type or AIRCRAFT[0]["type"]
    session_id = str(uuid.uuid4())
    objectives = [{"id": o["id"], "title": o["title"], "detail": o["detail"], "status": "pending"} for o in s["objectives"]]
    objectives[0]["status"] = "active"

    doc = {
        "id": session_id,
        "access_code": req.access_code.upper(),
        "scenario_id": req.scenario_id,
        "callsign": callsign,
        "callsign_phonetic": phonetic(callsign),
        "aircraft_type": aircraft,
        "mode": req.mode,
        "text_mode": req.text_mode,
        "radio_realism": req.radio_realism,
        "active_frequency": s["expected"]["frequency"],
        "active_facility": s["expected"]["facility"],
        "tuned_frequency": s["airport"]["frequencies"]["ATIS"],
        "transponder": "1200",
        "objectives": objectives,
        "transcript": [],
        "atis_obtained": False,
        "complete": False,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    await _db.atc_sessions_v2.insert_one(doc)
    doc.pop("_id", None)
    return doc


async def _get_session(session_id: str) -> dict:
    doc = await _db.atc_sessions_v2.find_one({"id": session_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Session not found")
    doc.pop("_id", None)
    return doc


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    return await _get_session(session_id)


@router.post("/sessions/{session_id}/tune")
async def tune(session_id: str, req: TuneReq):
    await _get_session(session_id)
    await _db.atc_sessions_v2.update_one(
        {"id": session_id}, {"$set": {"tuned_frequency": req.frequency, "updated_at": datetime.utcnow()}}
    )
    return {"tuned_frequency": req.frequency}


@router.post("/sessions/{session_id}/transponder")
async def set_transponder(session_id: str, req: TransponderReq):
    doc = await _get_session(session_id)
    update = {"updated_at": datetime.utcnow()}
    if req.code:
        update["transponder"] = req.code
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": update})
    return {"transponder": req.code or doc.get("transponder"), "ident": req.ident}


@router.get("/sessions/{session_id}/atis")
async def get_atis(session_id: str):
    doc = await _get_session(session_id)
    s = SCENARIOS[doc["scenario_id"]]
    ap = s["airport"]
    text = (
        f"{ap['name']} information {ap['atis_letter']}. {ap['weather']}. "
        f"Landing and departing runway {' '.join(ap['runway'])}. "
        f"Advise on initial contact you have information {ap['atis_letter']}."
    )
    # Mark atis objective done
    objs = doc["objectives"]
    for o in objs:
        if o["id"] == "atis" and o["status"] != "done":
            o["status"] = "done"
        if o["id"] == "initial_call" and o["status"] == "pending":
            o["status"] = "active"
    await _db.atc_sessions_v2.update_one(
        {"id": session_id}, {"$set": {"objectives": objs, "atis_obtained": True, "updated_at": datetime.utcnow()}}
    )
    audio = synth_speech(text, "ATIS", doc.get("radio_realism", True))
    return {"text": text, "audio_base64": audio, "letter": ap["atis_letter"], "objectives": objs}


@router.post("/sessions/{session_id}/transmit")
async def transmit(session_id: str, req: TransmitReq):
    doc = await _get_session(session_id)
    if doc.get("complete"):
        raise HTTPException(status_code=400, detail="Session already complete")
    s = SCENARIOS[doc["scenario_id"]]
    ap = s["airport"]

    tuned = req.frequency or doc.get("tuned_frequency")
    transcript = doc.get("transcript", [])

    # Deterministic frequency rule: wrong frequency -> no correct response
    if tuned and not _freq_equal(tuned, doc["active_frequency"]):
        transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
        if doc["mode"] == "guided":
            hint = f"Estás en {tuned}. {doc['active_facility']} está en {doc['active_frequency']}. Sintoniza esa frecuencia y vuelve a llamar."
            transcript.append({"role": "instructor", "text": hint, "ts": datetime.utcnow().isoformat()})
        await _db.atc_sessions_v2.update_one(
            {"id": session_id}, {"$set": {"transcript": transcript, "updated_at": datetime.utcnow()}}
        )
        return {
            "no_response": True,
            "atc": "", "audio_base64": None,
            "facility": doc["active_facility"], "frequency": doc["active_frequency"],
            "instructor": transcript[-1]["text"] if doc["mode"] == "guided" else "",
            "objectives": doc["objectives"], "session_complete": False,
        }

    # Build director prompt
    recent = transcript[-10:]
    t_lines = "\n".join(
        f"{m['role'].upper()}: {m['text']}" for m in recent if m.get("text")
    ) or "(none yet)"
    user = DIRECTOR_SYSTEM.format(
        airport_name=ap["name"], icao=ap["icao"], airspace=ap["class"], runway=ap["runway"],
        pattern_alt=ap["pattern_alt_ft"], weather=ap["weather"], atis=ap["atis_letter"],
        atis_freq=ap["frequencies"]["ATIS"], gnd=ap["frequencies"]["Ground"],
        twr=ap["frequencies"]["Tower"], app=ap["frequencies"]["Approach"],
        aircraft=doc["aircraft_type"], callsign=doc["callsign"], callsign_phon=doc["callsign_phonetic"],
        objectives=", ".join(o["id"] for o in doc["objectives"]),
        transcript=t_lines, pilot=req.message, mode=doc["mode"],
    )
    result = await _llm_json(JSON_SYS, user) or {}

    atc_text = (result.get("atc") or "").strip()
    facility = result.get("facility") or doc["active_facility"]
    instructor = (result.get("instructor") or "").strip()
    session_complete = bool(result.get("session_complete"))

    # Merge objective statuses
    objs = doc["objectives"]
    status_map = {}
    for u in (result.get("objectives") or []):
        if isinstance(u, dict) and u.get("id"):
            status_map[u["id"]] = u.get("status")
    valid = {"pending", "active", "done", "needs_correction"}
    for o in objs:
        ns = status_map.get(o["id"])
        if ns in valid:
            o["status"] = ns

    # Append to transcript
    transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
    if atc_text:
        transcript.append({"role": "atc", "text": atc_text, "ts": datetime.utcnow().isoformat(), "facility": facility})
    if instructor:
        transcript.append({"role": "instructor", "text": instructor, "ts": datetime.utcnow().isoformat()})

    audio = synth_speech(atc_text, facility, doc.get("radio_realism", True)) if atc_text else None

    await _db.atc_sessions_v2.update_one(
        {"id": session_id},
        {"$set": {
            "transcript": transcript, "objectives": objs,
            "active_facility": facility, "complete": session_complete,
            "updated_at": datetime.utcnow(),
        }},
    )
    return {
        "no_response": False,
        "atc": atc_text, "audio_base64": audio,
        "facility": facility, "frequency": doc["active_frequency"],
        "instructor": instructor, "objectives": objs,
        "session_complete": session_complete,
    }


@router.post("/stt")
async def stt(audio: UploadFile = File(...)):
    if not voice_enabled():
        raise HTTPException(status_code=503, detail="NO_VOICE_KEY")
    content = await audio.read()
    text = transcribe_speech(content)
    if text is None:
        raise HTTPException(status_code=502, detail="STT_FAILED")
    return {"text": text}


@router.post("/sessions/{session_id}/finish")
async def finish(session_id: str):
    doc = await _get_session(session_id)
    s = SCENARIOS[doc["scenario_id"]]
    ap = s["airport"]
    transcript = doc.get("transcript", [])
    t_lines = "\n".join(f"{m['role'].upper()}: {m.get('text','')}" for m in transcript if m.get("text")) or "(empty)"
    obj_status = ", ".join(f"{o['id']}={o['status']}" for o in doc["objectives"])

    user = DEBRIEF_SYSTEM.format(
        airport_name=ap["name"], icao=ap["icao"], runway=ap["runway"],
        callsign=doc["callsign"], mode=doc["mode"],
        objectives=", ".join(o["id"] for o in doc["objectives"]),
        obj_status=obj_status, text_mode=str(doc.get("text_mode", False)),
        transcript=t_lines,
    )
    debrief = await _llm_json(JSON_SYS, user)

    # Compute honest metrics from timestamps
    metrics = _compute_metrics(transcript, doc.get("text_mode", False))

    attempt_id = str(uuid.uuid4())
    if not debrief:
        # Honest: do not invent a score
        attempt = {
            "id": attempt_id, "access_code": doc["access_code"], "session_id": session_id,
            "scenario_id": doc["scenario_id"], "scenario_name": s["name"],
            "callsign": doc["callsign"], "mode": doc["mode"],
            "created_at": datetime.utcnow(),
            "duration_s": _duration(transcript),
            "objectives": doc["objectives"], "transcript": transcript,
            "debrief_status": "unavailable", "debrief": None, "metrics": metrics,
        }
        await _db.atc_attempts_v2.insert_one(attempt)
        await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"complete": True}})
        attempt.pop("_id", None)
        return {"debrief_status": "unavailable", "attempt_id": attempt_id,
                "message": "La evaluación no está disponible en este momento. Puedes reintentarla."}

    debrief["metrics"] = metrics
    attempt = {
        "id": attempt_id, "access_code": doc["access_code"], "session_id": session_id,
        "scenario_id": doc["scenario_id"], "scenario_name": s["name"],
        "callsign": doc["callsign"], "mode": doc["mode"],
        "created_at": datetime.utcnow(),
        "duration_s": _duration(transcript),
        "objectives": doc["objectives"], "transcript": transcript,
        "debrief_status": "ready", "debrief": debrief, "metrics": metrics,
        "overall_score": debrief.get("overall_score"),
    }
    await _db.atc_attempts_v2.insert_one(attempt)
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"complete": True}})
    attempt.pop("_id", None)
    return {"debrief_status": "ready", "attempt_id": attempt_id, "debrief": debrief,
            "metrics": metrics, "objectives": doc["objectives"], "duration_s": attempt["duration_s"]}


def _duration(transcript: List[dict]) -> int:
    ts = [m.get("ts") for m in transcript if m.get("ts")]
    if len(ts) < 2:
        return 0
    try:
        a = datetime.fromisoformat(ts[0])
        b = datetime.fromisoformat(ts[-1])
        return max(0, int((b - a).total_seconds()))
    except Exception:
        return 0


def _compute_metrics(transcript: List[dict], text_mode: bool) -> dict:
    pilot = [m for m in transcript if m.get("role") == "pilot" and m.get("text")]
    if text_mode or not pilot:
        return {"pace_wpm": "N/A", "avg_response_s": "N/A", "brevity": "N/A"}
    # response time: atc -> next pilot
    resp_times = []
    last_atc_ts = None
    for m in transcript:
        if m.get("role") == "atc" and m.get("ts"):
            last_atc_ts = m["ts"]
        elif m.get("role") == "pilot" and last_atc_ts and m.get("ts"):
            try:
                dt = (datetime.fromisoformat(m["ts"]) - datetime.fromisoformat(last_atc_ts)).total_seconds()
                if 0 <= dt < 120:
                    resp_times.append(dt)
            except Exception:
                pass
            last_atc_ts = None
    avg_words = sum(len((p.get("text") or "").split()) for p in pilot) / len(pilot)
    return {
        "pace_wpm": "N/A",  # needs audio duration; not retained in MVP
        "avg_response_s": round(sum(resp_times) / len(resp_times), 1) if resp_times else "N/A",
        "brevity": round(avg_words, 1),
        "transmissions": len(pilot),
    }


@router.get("/history/{access_code}")
async def history(access_code: str):
    rows = await _db.atc_attempts_v2.find(
        {"access_code": access_code.upper()}
    ).sort("created_at", -1).to_list(100)
    out = []
    for r in rows:
        out.append({
            "id": r["id"], "scenario_id": r["scenario_id"], "scenario_name": r.get("scenario_name"),
            "created_at": r["created_at"].isoformat() if isinstance(r.get("created_at"), datetime) else r.get("created_at"),
            "duration_s": r.get("duration_s", 0), "mode": r.get("mode"),
            "debrief_status": r.get("debrief_status"), "overall_score": r.get("overall_score"),
            "overall_rating": (r.get("debrief") or {}).get("overall_rating") if r.get("debrief") else None,
        })
    return out


@router.get("/debrief/{attempt_id}")
async def get_debrief(attempt_id: str):
    r = await _db.atc_attempts_v2.find_one({"id": attempt_id})
    if not r:
        raise HTTPException(status_code=404, detail="Attempt not found")
    r.pop("_id", None)
    if isinstance(r.get("created_at"), datetime):
        r["created_at"] = r["created_at"].isoformat()
    return r
