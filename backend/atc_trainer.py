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
import uuid
import random
import math
import logging
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import atc_radio
from atc_data import AIRPORTS, SCENARIOS, CHART_DIR, TRAFFIC_PATHS, FLEET, traffic_scripts, traffic_plan, traffic_lines, arr_dir_words, rwy_words, wind_words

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



def voice_enabled() -> bool:
    return atc_radio.eleven_key() is not None


def transcribe_speech(audio_bytes: bytes) -> Optional[str]:
    key = atc_radio.eleven_key()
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
        "towered": s["airport"]["towered"],
        "difficulty": s["difficulty"], "est_minutes": s["est_minutes"],
        "playable": s.get("playable", False),
    }


def _chart_url(file: str) -> str:
    return f"/api/atc/trainer/chart/{file.rsplit('.', 1)[0]}"


def _charts_public(ap: dict) -> list:
    out = []
    for c in ap["charts"]:
        p = os.path.join(CHART_DIR, c["file"])
        out.append({**c, "url": _chart_url(c["file"]), "bytes": os.path.getsize(p) if os.path.isfile(p) else 0})
    return out


def _wx_key(ap: dict) -> str:
    return "ATIS" if "ATIS" in ap["frequencies"] else "ASOS"


def _wx_text(ap: dict) -> str:
    if ap["towered"]:
        return (f"{ap['name']} information {ap['atis_letter']}, {ap['atis_time']}. {ap['wx_spoken']}. "
                f"Landing and departing runway {rwy_words(ap['runway'])}. "
                + (f"{ap['atis_extra']}. " if ap.get("atis_extra") else "")
                + f"Advise on initial contact you have information {ap['atis_letter']}.")
    return (f"{ap['name'].split(' (')[0]}, {ap['atc_name']} Regional Airport automated weather observation, {ap['atis_time']}. "
            f"{ap['wx_spoken']}.")


# Valid VHF COM frequencies that belong to no station in any training airport
def _random_unused_freq() -> str:
    used = {v for ap in AIRPORTS.values() for v in ap["frequencies"].values()}
    used |= {v for sc in SCENARIOS.values() if sc.get("airport") for v in sc["airport"]["frequencies"].values()}
    used |= {"121.500", "122.750", "123.450", "122.800", "122.900", "123.000"}
    while True:
        f = f"{random.randrange(118000, 136000, 25) / 1000:.3f}"
        if f not in used:
            return f


def _fmt_say(t: str, acft: str, cs_phon: str, sq: str = "") -> str:
    return t.replace("{acft}", acft).replace("{cs}", cs_phon).replace("{sq}", sq)


def _new_squawk() -> str:
    """Discrete transponder code (octal digits), never a special one."""
    while True:
        c = "".join(random.choice("01234567") for _ in range(4))
        if c[0] != "0" and c not in ("1200", "7500", "7600", "7700", "7777", "1255", "1277") and not c.startswith("12"):
            return c



# ---------------------------------------------------------------------------
# Director prompt
# ---------------------------------------------------------------------------
DIRECTOR_SYSTEM = """You are the simulation director for an aviation English training exercise. You play BOTH the Air Traffic Controller (speaking realistic FAA/ICAO English radio phraseology) AND a flight instructor (giving short comments IN SPANISH).

TRAINING AIRPORT: {airport_name} {icao}, Class {airspace}. Active runway {runway}. Pattern altitude {pattern_alt} ft. Weather: {weather}. ATIS information {atis}.
FREQUENCIES: {freqs}.
AIRCRAFT: {aircraft}, callsign {callsign} (spoken {callsign_phon}).
SCENARIO: {scenario_name}
EXPECTED FLOW (progress the exercise naturally along these steps):
{flow}
The pilot is currently talking to: {current_facility}.
Aircraft current position: {position}.

OBJECTIVES (ids, in order): {objectives}

CONVERSATION SO FAR (most recent last):
{transcript}

The pilot just transmitted: "{pilot}"
Current mode: {mode} (guided = give helpful instructor hints; evaluation = minimal hints).

RULES:
- ATC text: ENGLISH, realistic, concise (<35 words), proper phraseology, numbers spoken individually ("runway two seven", "one thousand").
- Stay perfectly consistent with earlier clearances. Never contradict yourself.
- If the pilot reads back a taxi instruction / frequency change correctly you may acknowledge ("readback correct"); a correct readback of a takeoff or landing clearance, or of "hold short", gets NO reply (atc = ""), exactly as a real Tower. If a readback is wrong, correct it.
- When the pilot must change controllers, hand off explicitly with "contact <facility> on <frequency>" using the exact frequency listed above. Only hand off AFTER the pilot has given a correct and complete readback; if the readback is incomplete, correct it and do NOT hand off yet.
- Instructor comment: SHORT, in SPANISH, constructive. Empty string if nothing useful.
- Update objective statuses based ONLY on what the pilot has actually done. Status is one of: pending, active, done, needs_correction.
- If the pilot's transmission is empty, unintelligible, or just noise, DO NOT penalize: ask them to say again and keep objectives unchanged.
- session_complete = true ONLY after the FINAL step of the flow has been read back correctly.
- "facility" = the controller answering THIS transmission (e.g. "{current_facility}").

Return ONLY valid minified JSON, no markdown, with this exact shape:
{{"atc":"<english atc transmission or empty>","facility":"{current_facility}","instructor":"<spanish comment or empty>","objectives":[{{"id":"atis","status":"done"}}],"readback_correct":true,"session_complete":false}}"""


DEBRIEF_SYSTEM = """You are an aviation English examiner. Produce an evidence-based debrief IN SPANISH for a training ATC session. Be fair and honest: never invent a numeric score if evidence is insufficient.

AIRPORT: {airport_name} {icao}, runway {runway}. Callsign {callsign}. Mode: {mode}.
OBJECTIVES: {objectives}
FINAL OBJECTIVE STATUSES: {obj_status}
USED_TEXT_MODE: {text_mode}  (if true, Delivery/pace metrics must be "N/A")

FULL TRANSCRIPT (pilot/atc/instructor):
{transcript}

Score four dimensions 0-100: procedure (Procedimiento), comprehension (Comprensión), phraseology (Fraseología), delivery (Entrega). For each, give 1-3 findings, EACH tied to concrete evidence (quote a transmission or name an objective).
If a CRITICAL objective ({critical}) failed, the overall rating must reflect that even if other parts are fine.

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


CTAF_SYSTEM = """You are the evaluator for a NON-TOWERED airport training exercise (CTAF self-announcements). There is NO controller: never write ATC text. You give a SHORT instructor comment IN SPANISH.

AIRPORT: {airport_name} ({icao}), non-towered. CTAF {ctaf}. Runway in use {runway}, left traffic, pattern altitude {pattern_alt} ft. Weather: {weather}.
AIRCRAFT: {aircraft}, callsign {callsign} (spoken {callsign_phon}).
Aircraft current position: {position}.

Correct self-announcement format: "<{atc_name}> traffic, <aircraft type/callsign>, <position>, <intentions>, <{atc_name}>".  The airport may also be called "Newark" or "Licking County".
OBJECTIVES (ids, in order; each is one announcement): {objectives}
Current objective statuses: {obj_status}

CONVERSATION SO FAR (most recent last):
{transcript}

The pilot just transmitted on the CTAF: "{pilot}"
Current mode: {mode} (guided = helpful hints; evaluation = minimal hints).

RULES:
- "atc" MUST always be "".
- Decide which objective this announcement corresponds to (by its content and the aircraft position). Mark it "done" if the format is complete (airport + traffic at the start, callsign, position, intention, airport name at the end) and it matches the phase; "needs_correction" if the phase is right but the format is incomplete or wrong (explain briefly in Spanish what was missing).
- Never mark an objective done that the pilot has not announced. Never change objectives that are already done.
- If the transmission is empty or unintelligible, do not penalize: ask (in Spanish) to repeat.
- session_complete = true ONLY when ctaf_clear is done.

Return ONLY valid minified JSON, no markdown, with this exact shape:
{{"atc":"","facility":"{facility}","instructor":"<spanish comment>","objectives":[{{"id":"ctaf_taxi","status":"done"}}],"readback_correct":true,"session_complete":false}}"""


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
    traffic_level: Optional[str] = None  # none | low | medium | high (default: by experience)


class TransmitReq(BaseModel):
    message: str
    frequency: Optional[str] = None
    is_text: bool = False  # pilot typed instead of spoke
    position: Optional[str] = None  # aircraft position label shown on the map
    traffic: Optional[List[dict]] = None  # simulated aircraft the pilot sees on the map: [{cs, type, state}]
    runway: Optional[dict] = None  # departure student: {available: bool, why: str} computed from the simulated traffic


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


def _suggest_level(done_before: int) -> str:
    return "low" if done_before < 2 else "medium" if done_before < 6 else "high"


@router.get("/traffic-level/{access_code}")
async def suggested_traffic_level(access_code: str):
    n = await _db.atc_attempts_v2.count_documents({"access_code": access_code.upper()})
    return {"level": _suggest_level(n), "sessions": n}


@router.get("/airports")
async def list_airports():
    out = []
    for ap in AIRPORTS.values():
        charts = _charts_public(ap)
        out.append({
            "icao": ap["icao"], "name": ap["name"], "city": ap["city"], "class": ap["class"],
            "towered": ap["towered"], "frequencies": ap["frequencies"],
            "pack_bytes": sum(c["bytes"] for c in charts),
            "scenario_count": sum(1 for s in SCENARIOS.values() if s["airport_icao"] == ap["icao"] and s.get("playable")),
        })
    return out


@router.get("/airports/{icao}/pack")
async def airport_pack(icao: str):
    """Everything needed to keep an airport on the phone: chart files + scenario texts."""
    ap = AIRPORTS.get(icao.upper())
    if not ap:
        raise HTTPException(status_code=404, detail="Airport not found")
    charts = _charts_public(ap)
    scen = [await scenario_detail(s["id"]) for s in SCENARIOS.values() if s["airport_icao"] == ap["icao"] and s.get("playable")]
    return {"icao": ap["icao"], "version": "2612", "charts": charts, "scenarios": scen,
            "total_bytes": sum(c["bytes"] for c in charts)}


@router.get("/scenarios")
async def list_scenarios(airport: Optional[str] = None):
    return [_scenario_card(s) for s in SCENARIOS.values() if not airport or s["airport_icao"] == airport.upper()]


@router.get("/scenarios/{scenario_id}")
async def scenario_detail(scenario_id: str):
    s = SCENARIOS.get(scenario_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scenario not found")
    if not s.get("playable"):
        return {**_scenario_card(s), "playable": False, "coming_soon": True}
    ap = s["airport"]
    charts = _charts_public(ap)
    close = next((c for c in charts if c["name"] == s.get("close_chart")), None)
    return {
        **_scenario_card(s),
        "briefing": s["briefing"],
        "airport": {k: v for k, v in ap.items() if k != "charts"},
        "weather": ap["weather"],
        "atis_letter": ap["atis_letter"],
        "wx_key": _wx_key(ap),
        "frequencies": ap["frequencies"],
        "objectives": s["objectives"],
        "start": s["geo_route"][0],
        "map_type": s.get("map_type", "faa_charts"),
        "geo_route": s.get("geo_route", []),
        "geo_traffic": s.get("geo_traffic", []),
        "center": ap.get("center"),
        "runways": ap.get("runways", []),
        "initial_zoom": s.get("initial_zoom", 12),
        "charts": charts,
        "close_chart": {**close, "min_zoom": close.get("min_zoom", 13)} if close else None,
        "route_holds": s.get("route_holds", []),
        "ctaf": bool(s.get("ctaf")),
        "voice_enabled": voice_enabled(),
    }


@router.get("/chart/{name}")
async def get_chart(name: str):
    safe = re.sub(r"[^a-z0-9_]", "", name.lower())
    for ext, mt in (("png", "image/png"), ("jpg", "image/jpeg")):
        path = os.path.join(CHART_DIR, f"{safe}.{ext}")
        if safe and os.path.isfile(path):
            return FileResponse(path, media_type=mt, headers={"Cache-Control": "public, max-age=604800"})
    raise HTTPException(status_code=404, detail="Chart not found")


def _detect_handoff(atc_text: str, ap: dict) -> Optional[tuple]:
    """'contact state tower on one one eight point eight' -> (facility, frequency) of the NEW controller."""
    t = (atc_text or "").lower()
    m = re.search(r"contact\s+(?:[a-z]+\s+){0,3}?(tower|ground|approach|departure|clearance)\b", t)
    if not m:
        return None
    who = m.group(1)
    fq = ap["frequencies"]
    for key, labels in (("tower", ("Tower",)), ("ground", ("Ground",)), ("approach", ("Approach",)),
                        ("departure", ("Departure", "Approach")), ("clearance", ("Clearance",))):
        for label in labels:
            if key in who and label in fq:
                name = "Departure" if key == "departure" else label
                station = ap.get("approach_name", ap["atc_name"]) if key in ("approach", "departure") else ap["atc_name"]
                return f"{station} {name}", fq[label]
    return None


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
    acft_word = aircraft.split()[0] if aircraft.split()[0] != "Piper" else "Cherokee"
    cs_phon = phonetic(callsign[1:] if callsign.startswith("N") and len(callsign) > 3 else callsign).lower()
    session_id = str(uuid.uuid4())
    squawk = _new_squawk() if s.get("squawk") else None
    sq_words = rwy_words(squawk) if squawk else ""
    objectives = [{"id": o["id"], "title": o["title"], "detail": o["detail"],
                   "instruction": o.get("instruction", ""), "say": _fmt_say(o.get("say", ""), acft_word, cs_phon, sq_words),
                   "status": "pending"} for o in s["objectives"]]
    objectives[0]["status"] = "active"

    # Ambient traffic grows with experience: first 2 sessions low, then medium, then high
    done_before = await _db.atc_attempts_v2.count_documents({"access_code": req.access_code.upper()})
    level = req.traffic_level if req.traffic_level in ("none", "low", "medium", "high") else _suggest_level(done_before)

    # Controller voices rotate: this session's Ground is not the same person as in the student's previous session
    last = await _db.atc_sessions_v2.find_one({"access_code": req.access_code.upper()}, sort=[("created_at", -1)])

    doc = {
        "id": session_id,
        "access_code": req.access_code.upper(),
        "controller_voice": atc_radio.next_controller((last or {}).get("controller_voice")),
        "scenario_id": req.scenario_id,
        "callsign": callsign,
        "callsign_phonetic": phonetic(callsign),
        "aircraft_type": aircraft,
        "mode": req.mode,
        "text_mode": req.text_mode,
        "radio_realism": req.radio_realism,
        "active_frequency": s["expected"]["frequency"],
        "active_facility": s["expected"]["facility"],
        "tuned_frequency": _random_unused_freq(),
        "transponder": "1200",
        "squawk": squawk, "squawk_words": sq_words,
        "objectives": objectives,
        "transcript": [],
        "atis_obtained": False,
        "traffic_level": level,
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


_ATIS_AUDIO = {}


@router.get("/sessions/{session_id}/atis")
async def get_atis(session_id: str):
    doc = await _get_session(session_id)
    s = SCENARIOS[doc["scenario_id"]]
    ap = s["airport"]
    text = _wx_text(ap)
    # Mark atis objective done
    objs = doc["objectives"]
    for o in objs:
        if o["id"] == "atis" and o["status"] != "done":
            o["status"] = "done"
    nxt = next((o for o in objs if o["status"] == "pending"), None)
    if nxt and not any(o["status"] == "active" for o in objs):
        nxt["status"] = "active"
    await _db.atc_sessions_v2.update_one(
        {"id": session_id}, {"$set": {"objectives": objs, "atis_obtained": True, "updated_at": datetime.utcnow()}}
    )
    audio, ms = _ATIS_AUDIO.get(text, (None, 0))
    if not audio and voice_enabled():
        audio, ms = await run_in_threadpool(atc_radio.speak, text, "ATIS", "atis", doc.get("radio_realism", True))
        if audio:
            _ATIS_AUDIO[text] = (audio, ms)
    return {"text": text, "audio_base64": audio, "duration_ms": ms or atc_radio.estimate_ms([("x", text)]),
            "letter": ap["atis_letter"], "objectives": objs}


@router.get("/sessions/{session_id}/traffic")
async def get_traffic(session_id: str, frequency: str, chain: bool = False, silent: bool = False):
    """Ambient radio traffic on the tuned frequency (other aircraft). Never affects the student's clearances."""
    doc = await _get_session(session_id)
    ap = SCENARIOS[doc["scenario_id"]]["airport"]
    fac = next((k for k, v in ap["frequencies"].items() if _freq_equal(v, frequency)), None)
    scripts = traffic_scripts(ap).get(fac or "", []) if doc.get("traffic_level") != "none" else []
    if not scripts:
        return {"lines": [], "audio_base64": None, "duration_ms": 0, "facility": fac, "aircraft": []}
    picks = random.sample(scripts, 2 if chain and len(scripts) > 1 else 1)
    facility = f"{ap['atc_name']} {fac}" if fac != "CTAF" else f"{ap['atc_name']} Traffic"
    audio_parts, total_ms, out_lines, aircraft = [], 0, [], []
    for p in picks:
        a, ms = (None, 0)
        if voice_enabled() and not silent:
            a, ms = await run_in_threadpool(atc_radio.exchange, p["lines"], facility, p["voice"], ctrl=_ctrl(doc, facility))
        ms = ms or atc_radio.estimate_ms(p["lines"])
        audio_parts.append({"audio_base64": a, "duration_ms": ms, "cs": p["cs"]})
        total_ms += ms
        out_lines += [{"who": w, "text": t, "cs": p["cs"]} for w, t in p["lines"]]
        aircraft.append({"cs": p["cs"], "path": TRAFFIC_PATHS[ap["icao"]][p["path"]], "kind": p["path"],
                         "type": next((w for w in ("Skyhawk", "Cherokee", "Bonanza", "Cirrus", "Archer")
                                       if any(w in t for _, t in p["lines"])), "Cessna")})
    return {"lines": out_lines, "clips": audio_parts, "audio_base64": audio_parts[0]["audio_base64"],
            "duration_ms": total_ms, "facility": facility, "aircraft": aircraft}


def _ctrl(doc: dict, facility: str) -> str:
    """Controller voice working that frequency in this session (always the same one)."""
    return atc_radio.position_controller(doc.get("controller_voice"), facility)


def _on_air_facility(doc: dict) -> str:
    """Station the pilot is hearing: after a handoff it is still the previous one until the radio is retuned."""
    if doc.get("prev_facility") and doc.get("prev_frequency") and doc.get("tuned_frequency") \
            and _freq_equal(doc["tuned_frequency"], doc["prev_frequency"]):
        return doc["prev_facility"]
    return doc["active_facility"]


def _station_name(ap: dict, key: str) -> str:
    if key in ("Approach", "Departure"):
        return f"{ap.get('approach_name', ap['atc_name'])} {key}"
    if key == "CTAF":
        return f"{ap['atc_name']} Traffic"
    return f"{ap['atc_name']} {key}"


def _freq_words(f: str) -> str:
    f = f.rstrip("0").rstrip(".") if "." in f else f
    return " ".join("point" if c == "." else _PHON.get(c, c) for c in f)


def _traffic_block(traffic: Optional[List[dict]]) -> str:
    """Tell the controller model which simulated aircraft exist, so clearances stay coherent with the map."""
    rows = []
    for t in (traffic or [])[:8]:
        if isinstance(t, dict) and t.get("state"):
            rows.append(f"- {str(t.get('type', 'aircraft'))[:20]} {str(t.get('cs', ''))[:12]}: {str(t['state'])[:140]}")
    if not rows:
        return "\n\nOTHER TRAFFIC: none at the moment. Do not mention any other aircraft."
    return ("\n\nOTHER TRAFFIC (simulated aircraft the pilot can see on the map; they are real for you):\n" + "\n".join(rows) +
            "\nTRAFFIC RULES: never clear the pilot to take off, land, enter or cross a runway while an aircraft is rolling for takeoff, "
            "on final approach, on short final or landing (any aircraft whose state says 'RUNWAY NOT AVAILABLE'; mention its distance, e.g. 'traffic on downwind' / 'traffic on two mile final'); instead say 'hold short runway <X>, traffic <on final / departing>' (or 'hold position, give way to ...' on the "
            "taxiway) and give the clearance on the pilot's NEXT transmission once the list no longer shows a conflict. "
            "A clearance you ALREADY gave (see the transcript) stands: when the pilot reads it back, never cancel it or tell them to hold; "
            "Mention only aircraft listed above, never invent others. In the Spanish instructor comment briefly explain why the pilot had to wait.")


@router.post("/sessions/{session_id}/transmit")
async def transmit(session_id: str, req: TransmitReq):
    doc = await _get_session(session_id)
    if doc.get("complete"):
        raise HTTPException(status_code=400, detail="Session already complete")
    s = SCENARIOS[doc["scenario_id"]]
    ap = s["airport"]

    tuned = req.frequency or doc.get("tuned_frequency")
    transcript = doc.get("transcript", [])
    n0 = len(transcript)  # only lines added after this point are written back ($push), never the whole list

    # Readback of a frequency change ("Tower one one eight point three, 8AE") still on the old frequency: correct
    # radio practice, the old controller says nothing more (instead of "contact Tower on ..." again)
    prev = doc.get("prev_frequency")
    if tuned and prev and _freq_equal(tuned, prev) and not _freq_equal(tuned, doc["active_frequency"]) \
            and not doc.get("handoff_ack") and 0 < len(req.message.split()) <= 25 \
            and not re.search(r"\brequest|\bready\b|inbound|information|holding short|say again", req.message, re.I):
        transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
        objs = doc["objectives"]
        for o in objs:
            if o["id"] in s.get("handoff_objs", []) and o["status"] != "done":
                o["status"] = "done"
        if not any(o["status"] in ("active", "needs_correction") for o in objs):
            nxt = next((o for o in objs if o["status"] == "pending"), None)
            if nxt:
                nxt["status"] = "active"
        instr = (f"Bien, colacionaste el cambio de frecuencia. Ahora sintoniza {doc['active_facility']} en {doc['active_frequency']} "
                 "y haz tu llamada.") if doc["mode"] == "guided" else ""
        if instr:
            transcript.append({"role": "instructor", "text": instr, "ts": datetime.utcnow().isoformat()})
        await _db.atc_sessions_v2.update_one(
            {"id": session_id}, {"$set": {"objectives": objs, "handoff_ack": True, "updated_at": datetime.utcnow()},
                                 "$push": {"transcript": {"$each": transcript[n0:]}}})
        return {"no_response": False, "atc": "", "audio_base64": None, "duration_ms": 0,
                "facility": doc.get("prev_facility") or doc["active_facility"], "frequency": doc["active_frequency"], "handoff": None,
                "instructor": instr, "objectives": objs, "session_complete": False}

    # Deterministic frequency rule: wrong frequency -> no correct response
    if tuned and not _freq_equal(tuned, doc["active_frequency"]):
        transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
        # Real life: another station answers and redirects you; an unused frequency is silence
        other = next((k for k, v in ap["frequencies"].items()
                      if _freq_equal(v, tuned) and k not in ("ATIS", "ASOS", "CTAF")), None)
        atc_text, audio, ms, station = "", None, 0, None
        if other:
            station = _station_name(ap, other)
            exp_short = doc["active_facility"].replace(ap["atc_name"] + " ", "")
            acft = doc["aircraft_type"].split()[0]
            atc_text = (f"{acft} {doc['callsign_phonetic']}, this is {station}, "
                        f"contact {exp_short} on {_freq_words(doc['active_frequency'])}.")
            transcript.append({"role": "atc", "text": atc_text, "ts": datetime.utcnow().isoformat(), "facility": station})
            if voice_enabled():
                audio, ms = await run_in_threadpool(atc_radio.speak, atc_text, station, "atc", doc.get("radio_realism", True), _ctrl(doc, station))
        if doc["mode"] == "guided":
            why = (f"Llamaste en la frecuencia de {station} ({tuned}), por eso te redirigió. " if other
                   else f"En {tuned} no hay ninguna estación, por eso nadie respondió. ")
            hint = why + f"{doc['active_facility']} está en {doc['active_frequency']}. Sintoniza esa frecuencia y vuelve a llamar."
            transcript.append({"role": "instructor", "text": hint, "ts": datetime.utcnow().isoformat()})
        await _db.atc_sessions_v2.update_one(
            {"id": session_id}, {"$set": {"updated_at": datetime.utcnow()},
                                 "$push": {"radio_stats.wrong_freq": tuned, "transcript": {"$each": transcript[n0:]}}}
        )
        return {
            "no_response": not other,
            "atc": atc_text, "audio_base64": audio,
            "duration_ms": ms or (atc_radio.estimate_ms([("atc", atc_text)]) if atc_text else 0),
            "wrong_station": station,
            "facility": station or doc["active_facility"], "frequency": doc["active_frequency"],
            "instructor": transcript[-1]["text"] if doc["mode"] == "guided" else "",
            "objectives": doc["objectives"], "session_complete": False,
        }

    # Reply to a pending traffic advisory ("traffic in sight" / "looking for traffic")
    adv = doc.get("pending_advisory")
    adv_note = ""
    if adv:
        m = req.message.lower()
        ok = any(k in m for k in ("in sight", "have the traffic", "looking for", "looking out", "negative contact", "no contact"))
        stats_adv = (doc.get("radio_stats") or {}).get("advisories", [])
        if stats_adv:
            stats_adv[-1] = {**stats_adv[-1], "correct": ok, "reply": req.message}
        await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"pending_advisory": None, "radio_stats.advisories": stats_adv}})
        if ok:
            transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
            instr = ("Correcto: ante un aviso de tráfico se responde 'traffic in sight' si lo ves o 'looking for traffic' si aún no, "
                     "seguido de tu matrícula abreviada.") if doc["mode"] == "guided" else ""
            if instr:
                transcript.append({"role": "instructor", "text": instr, "ts": datetime.utcnow().isoformat()})
            await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"updated_at": datetime.utcnow()},
                                                                 "$push": {"transcript": {"$each": transcript[n0:]}}})
            return {"no_response": False, "atc": "", "audio_base64": None, "duration_ms": 0,
                    "facility": doc["active_facility"], "frequency": doc["active_frequency"], "handoff": None,
                    "instructor": instr, "objectives": doc["objectives"], "session_complete": False, "advisory_reply": True}
        if doc["mode"] == "guided":
            adv_note = ("Tenías un aviso de tráfico pendiente: primero responde 'traffic in sight' o 'looking for traffic' "
                        "con tu matrícula. ")

    # Build director prompt
    recent = transcript[-10:]
    t_lines = "\n".join(
        f"{m['role'].upper()}: {m['text']}" for m in recent if m.get("text")
    ) or "(none yet)"
    position = req.position or "unknown"
    if s.get("ctaf"):
        user = CTAF_SYSTEM.format(
            airport_name=ap["name"], icao=ap["icao"], ctaf=ap["frequencies"]["CTAF"], runway=ap["runway"],
            pattern_alt=ap["pattern_alt_ft"], weather=ap["weather"], aircraft=doc["aircraft_type"],
            callsign=doc["callsign"], callsign_phon=doc["callsign_phonetic"], position=position,
            atc_name=ap["atc_name"], objectives=", ".join(o["id"] for o in doc["objectives"]),
            obj_status=", ".join(f"{o['id']}={o['status']}" for o in doc["objectives"]),
            transcript=t_lines, pilot=req.message, mode=doc["mode"], facility=doc["active_facility"],
        )
    else:
        f = ap["frequencies"]
        user = DIRECTOR_SYSTEM.format(
            airport_name=ap["atc_name"], icao=ap["icao"], airspace=ap["class"], runway=ap["runway"],
            pattern_alt=ap["pattern_alt_ft"], weather=ap["weather"], atis=ap["atis_letter"],
            freqs=", ".join(f"{ap['atc_name']} {k} {v}" for k, v in f.items()),
            aircraft=doc["aircraft_type"], callsign=doc["callsign"], callsign_phon=doc["callsign_phonetic"],
            objectives=", ".join(o["id"] for o in doc["objectives"]),
            transcript=t_lines, pilot=req.message, mode=doc["mode"], position=position,
            scenario_name=s["name"], current_facility=doc["active_facility"],
            flow=s["flow"].format(atc=ap["atc_name"], runway=ap["runway"], taxi=s.get("taxi", ""),
                                  gnd=f.get("Ground", ""), twr=f.get("Tower", ""), sq=doc.get("squawk_words") or ""),
        )
        if doc.get("squawk"):
            user += (f"\n\nASSIGNED TRANSPONDER CODE for this flight: {doc['squawk']} (spoken '{doc['squawk_words']}'). "
                     f"Never assign a different code. The pilot's transponder currently shows {doc.get('transponder') or '1200'}.")
    if not s.get("ctaf"):
        user += _traffic_block(req.traffic)
    result = await _llm_json(JSON_SYS, user) or {}

    atc_text = "" if s.get("ctaf") else (result.get("atc") or "").strip()
    # The responder is always the controller the pilot is tuned to (keeps name/frequency in sync)
    facility = doc["active_facility"]
    instructor = (result.get("instructor") or "").strip()
    session_complete = bool(result.get("session_complete"))
    instructor = (adv_note + instructor).strip()

    # Ground never issues takeoff clearances: replace with the proper hand-off to Tower
    ground_overreach = "ground" in facility.lower() and "takeoff" in atc_text.lower() and "Tower" in ap["frequencies"]
    if ground_overreach:
        twr = ap["frequencies"]["Tower"]
        twr_sp = " ".join(_PHON.get(c, "point") if c != "." else "point" for c in twr.rstrip("0") or twr)
        atc_text = f"{doc['aircraft_type'].split()[0]} {doc['callsign_phonetic']}, readback correct, contact {ap['atc_name']} Tower on {twr_sp}."
        session_complete = False

    # Departure runway gate (deterministic, from the simulated traffic): never clear the student onto the runway while
    # somebody is ahead in the departure queue, rolling or about to land. Tower then calls back when it is free.
    objs = doc["objectives"]
    rw = req.runway if isinstance(req.runway, dict) else None
    dep_student = (not s.get("ctaf")) and any(o["id"] == "takeoff" for o in objs) and "tower" in facility.lower()
    tko_done = any(o["id"] == "takeoff" and o["status"] == "done" for o in objs)
    pending_clearance = bool(doc.get("pending_clearance"))
    runway_blocked = False
    # The pilot only read back the "hold short" while waiting: a controller does not answer a correct readback
    # (repeating the instruction every time sounds broken); Tower calls back with the clearance when the runway is free
    hold_readback = bool(re.search(r"\bhold(ing)? short\b|\bholding\b|\bwilco\b|\broger\b", req.message, re.I)) \
        and not re.search(r"\bready\b|\brequest", req.message, re.I)
    if dep_student and not tko_done and atc_text and doc.get("pending_clearance") and hold_readback \
            and not re.search(r"cleared for take ?off|line up and wait", atc_text, re.I):
        atc_text = ""
    # Already cleared for takeoff: the clearance stands. Never follow it with "hold short"/traffic or a "readback correct"
    # (only a real correction - negative / say again / verify - is kept)
    student_cleared = bool(doc.get("student_cleared"))
    if dep_student and student_cleared and atc_text \
            and re.search(r"hold short|hold position|traffic|readback correct|line up and wait|expect", atc_text, re.I) \
            and not re.search(r"negative|say again|verify|correction", atc_text, re.I):
        atc_text = ""
    if dep_student and not tko_done and not student_cleared and atc_text:
        clears = re.search(r"cleared for take ?off|line up and wait|position and hold", atc_text, re.I)
        if rw is not None and not rw.get("available", True) and clears:
            runway_blocked = True
            why = re.sub(r"[^A-Za-z0-9 ,.\-]", "", str(rw.get("why") or "traffic"))[:120] or "traffic"
            atc_text = f"{doc['aircraft_type'].split()[0]} {doc['callsign_phonetic']}, hold short runway {rwy_words(ap['runway'])}, {why}."
            if hold_readback and doc.get("pending_clearance"):
                atc_text = ""   # already told to hold: no need to repeat it after the readback
            session_complete = False
            pending_clearance = True
            if doc["mode"] == "guided" and atc_text:
                instructor = ("La pista no está disponible todavía (hay tráfico antes que tú). Lee de vuelta el 'hold short' y "
                              "espera: Torre te llamará con la autorización de despegue cuando la pista quede libre.")
        elif clears:
            pending_clearance = False
            student_cleared = True
        elif re.search(r"hold short|hold position|number two|number three|traffic", atc_text, re.I):
            pending_clearance = True   # told to wait: Tower will call back with the clearance

    # Arrival gate: not "cleared to land" while an aircraft ahead in the sequence is still airborne or a departure is
    # rolling; Tower says "number two, follow the ..." and clears the student later (the app calls back in time)
    arr_student = (not s.get("ctaf")) and any(o["id"] == "landing" for o in objs) and "tower" in facility.lower()
    land_done = any(o["id"] == "landing" and o["status"] == "done" for o in objs)
    land_cleared = bool(doc.get("land_cleared"))
    land_blocked = False
    if arr_student and not land_done and atc_text:
        clears_land = re.search(r"cleared to land|cleared for the option|cleared touch and go", atc_text, re.I)
        if land_cleared:
            # the clearance stands: a bare "readback correct" (or a new sequencing call) after it is not said
            if not clears_land and re.search(r"readback correct|number two|follow the|continue", atc_text, re.I) \
                    and not re.search(r"go around|negative|say again|verify", atc_text, re.I):
                atc_text = ""
        elif rw is not None and not rw.get("available", True) and clears_land:
            land_blocked = True
            why = re.sub(r"[^A-Za-z0-9 ,.\-]", "", str(rw.get("why") or "number two"))[:120] or "number two"
            atc_text = f"{doc['aircraft_type'].split()[0]} {doc['callsign_phonetic']}, {why}."
            session_complete = False
            pending_clearance = True
            if doc["mode"] == "guided":
                instructor = ("Hay otra aeronave delante de ti en la secuencia: lee de vuelta ('number two, follow the ...'), "
                              "síguela y Torre te dará la autorización de aterrizaje cuando corresponda.")
        elif clears_land:
            land_cleared = True
            pending_clearance = False

    # The pilot switched to the new controller without reading back the hand-off: that objective is over (lenient),
    # but in guided mode remind them that the frequency change is read back
    if doc.get("prev_frequency") and not doc.get("handoff_ack"):
        missed = [o for o in objs if o["id"] in s.get("handoff_objs", []) and o["status"] != "done"]
        for o in missed:
            o["status"] = "done"
        if missed and doc["mode"] == "guided":
            instructor = (f"Recuerda colacionar el cambio de frecuencia antes de cambiar (p. ej. '{facility.split()[-1]} "
                          f"{_freq_words(doc['active_frequency'])}, <matrícula>'). " + instructor).strip()
    was_done = {o["id"] for o in objs if o["status"] == "done"}

    # Merge objective statuses (an objective already done stays done)
    status_map = {}
    for u in (result.get("objectives") or []):
        if isinstance(u, dict) and u.get("id"):
            status_map[u["id"]] = u.get("status")
    if ground_overreach:
        status_map.pop("takeoff", None)
        status_map.pop("tower_contact", None)
    if runway_blocked:
        status_map.pop("takeoff", None)
    if land_blocked:
        status_map.pop("landing", None)
    valid = {"pending", "active", "done", "needs_correction"}
    for o in objs:
        ns = status_map.get(o["id"])
        if ns in valid and not (o["status"] == "done" and ns != "done"):
            o["status"] = ns
    if not any(o["status"] in ("active", "needs_correction") for o in objs):
        nxt = next((o for o in objs if o["status"] == "pending"), None)
        if nxt:
            nxt["status"] = "active"
    if s.get("ctaf"):
        session_complete = any(o["id"] == "ctaf_clear" and o["status"] == "done" for o in objs)
    # Squawk just read back: remind (guided) to set it on the transponder if it is not there yet
    if doc.get("squawk") and doc["mode"] == "guided" and (doc.get("transponder") or "1200") != doc["squawk"] \
            and any(o["id"] in ("clearance_readback", "squawk_readback") and o["status"] == "done" and o["id"] not in was_done for o in objs):
        instructor = (instructor + f" Pon el código {doc['squawk']} en el transpondedor (XPDR).").strip()

    # Busy controller: sometimes "standby" first, the full reply a few seconds later
    standby = None
    lvl = doc.get("traffic_level", "low")
    # Never "standby" while the pilot is just reading back a clearance/instruction (the aircraft is already acting on it),
    # nor on a very short acknowledgement
    last_atc = next((t.get("text", "") for t in reversed(transcript) if t.get("role") == "atc"), "")
    readback = bool(re.search(r"cleared|line up|taxi|hold short|hold position|cross|contact|go around|extend|enter|report|maintain|turn|follow",
                              last_atc, re.I)) and len(req.message.split()) <= 25
    # ...nor when the pilot reports a position / asks for the runway, nor when the reply itself is time-critical
    # (hold position, traffic, takeoff/landing clearance, go around): a delayed answer there is dangerous and confusing
    critical = bool(re.search(r"takeoff|take off|cleared to land|cleared for the option|touch and go|line up|hold position|traffic|go around|runway",
                              atc_text or "", re.I)) or bool(re.search(
        r"ready|departure|takeoff|take off|final|short final|inbound|downwind|base|midfield|abeam|landing|touch and go|full stop|option|holding short",
        req.message, re.I))
    if atc_text and len(atc_text.split()) > 6 and not readback and not critical and not s.get("ctaf") \
            and random.random() < {"none": 0, "low": 0.08, "medium": 0.22, "high": 0.4}.get(lvl, 0):
        acft = doc["aircraft_type"].split()[0]
        sb = f"{acft} {doc['callsign_phonetic']}, standby."
        sb_audio, sb_ms = (None, 0)
        if voice_enabled():
            sb_audio, sb_ms = await run_in_threadpool(atc_radio.speak, sb, facility, "atc", doc.get("radio_realism", True), _ctrl(doc, facility))
        standby = {"text": sb, "audio_base64": sb_audio, "duration_ms": sb_ms or 1800, "delay_ms": random.randint(5000, 10000)}

    # Append to transcript
    transcript.append({"role": "pilot", "text": req.message, "ts": datetime.utcnow().isoformat(), "is_text": req.is_text, "freq": tuned})
    if standby:
        transcript.append({"role": "atc", "text": standby["text"], "ts": datetime.utcnow().isoformat(), "facility": facility})
    if atc_text:
        transcript.append({"role": "atc", "text": atc_text, "ts": datetime.utcnow().isoformat(), "facility": facility})
    if instructor:
        transcript.append({"role": "instructor", "text": instructor, "ts": datetime.utcnow().isoformat()})

    audio, ms = (None, 0)
    if atc_text and voice_enabled():
        audio, ms = await run_in_threadpool(atc_radio.speak, atc_text, facility, "atc", doc.get("radio_realism", True), _ctrl(doc, facility))

    # Controller handoff ("contact tower on 119.3") moves the expected frequency for the next call
    handoff = None if s.get("ctaf") else _detect_handoff(atc_text, ap)
    next_facility, next_freq = handoff if handoff else (facility, doc["active_frequency"])

    await _db.atc_sessions_v2.update_one(
        {"id": session_id},
        {"$set": {
            "objectives": objs,
            "active_facility": next_facility, "active_frequency": next_freq,
            **({"prev_frequency": doc["active_frequency"], "prev_facility": facility, "handoff_ack": False}
               if handoff and not _freq_equal(next_freq, doc["active_frequency"]) else
               {"handoff_ack": True} if doc.get("prev_frequency") and not doc.get("handoff_ack") else {}),
            "complete": session_complete,
            "pending_clearance": pending_clearance and not student_cleared and not land_cleared,
            "student_cleared": student_cleared,
            "land_cleared": land_cleared,
            "updated_at": datetime.utcnow(),
        }, "$push": {"transcript": {"$each": transcript[n0:]}}},
    )
    return {
        "no_response": False,
        "atc": atc_text, "audio_base64": audio,
        "duration_ms": ms or (atc_radio.estimate_ms([("atc", atc_text)]) if atc_text else 0),
        "facility": facility, "frequency": doc["active_frequency"],
        "handoff": {"facility": next_facility, "frequency": next_freq} if handoff else None,
        "instructor": instructor, "objectives": objs,
        "session_complete": session_complete, "standby": standby,
        "pending_clearance": (pending_clearance and not student_cleared) if dep_student else (pending_clearance and not land_cleared) if arr_student else None,
    }


# ---------------------------------------------------------------------------
# Attentive ATC: traffic advisories, unanswered-call nudges, radio-usage events
# ---------------------------------------------------------------------------
class AdvisoryReq(BaseModel):
    own: dict      # lat, lon, hdg, alt
    target: dict   # cs, lat, lon, hdg, alt, type


class NudgeReq(BaseModel):
    level: int = 1
    repeat_text: Optional[str] = None


class StatReq(BaseModel):
    event: str  # busy_tx | hint_shown | phrase_shown


_DIRS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]


def _alt_words(alt: float) -> str:
    a = int(round(alt / 100.0)) * 100
    th, hu = divmod(a, 1000)
    parts = []
    if th:
        parts.append(f"{' '.join(_PHON.get(c, c) for c in str(th)) if th >= 10 else ['zero','one','two','three','four','five','six','seven','eight','niner'][th]} thousand")
    if hu:
        parts.append(f"{['zero','one','two','three','four','five','six','seven','eight','niner'][hu // 100]} hundred")
    return " ".join(parts) or "field elevation"


@router.post("/sessions/{session_id}/advisory")
async def traffic_advisory(session_id: str, req: AdvisoryReq):
    doc = await _get_session(session_id)
    s = SCENARIOS[doc["scenario_id"]]
    if s.get("ctaf") or doc.get("traffic_level") == "none":
        raise HTTPException(status_code=400, detail="No advisories here")
    o, t = req.own, req.target
    lat1, lon1, lat2, lon2 = map(math.radians, (o["lat"], o["lon"], t["lat"], t["lon"]))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    brg = (math.degrees(math.atan2(y, x)) + 360) % 360
    d_nm = 3440.065 * 2 * math.asin(math.sqrt(math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2))
    clock = round(((brg - (o.get("hdg") or 0)) % 360) / 30) or 12
    clock_w = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}[clock if clock <= 12 else 12]
    miles = max(1, round(d_nm))
    miles_w = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][min(miles, 10) - 1]
    direction = _DIRS[int(((t.get("hdg") or 0) + 22.5) % 360 // 45)]
    acft = doc["aircraft_type"].split()[0]
    text = (f"{acft} {doc['callsign_phonetic']}, traffic {clock_w} o'clock, {miles_w} mile{'s' if miles > 1 else ''}, "
            f"{direction}bound, a {t.get('type') or 'Cessna'} at {_alt_words(t.get('alt') or 0)}.")
    facility = _on_air_facility(doc)
    audio, ms = (None, 0)
    if voice_enabled():
        audio, ms = await run_in_threadpool(atc_radio.speak, text, facility, "atc", doc.get("radio_realism", True), _ctrl(doc, facility))
    line = {"role": "atc", "text": text, "ts": datetime.utcnow().isoformat(), "facility": facility}
    await _db.atc_sessions_v2.update_one(
        {"id": session_id},
        {"$set": {"pending_advisory": {"cs": t.get("cs"), "text": text}},
         "$push": {"transcript": line, "radio_stats.advisories": {"cs": t.get("cs"), "text": text, "correct": None}}})
    return {"atc": text, "audio_base64": audio, "duration_ms": ms or atc_radio.estimate_ms([("atc", text)]),
            "facility": facility, "cs": t.get("cs")}


@router.post("/sessions/{session_id}/nudge")
async def nudge(session_id: str, req: NudgeReq):
    """ATC calls again when the pilot did not answer: 'did you copy?' then 'monitor the frequency'."""
    doc = await _get_session(session_id)
    if SCENARIOS[doc["scenario_id"]].get("ctaf"):
        raise HTTPException(status_code=400, detail="No controller on CTAF")
    acft = doc["aircraft_type"].split()[0]
    cs = f"{acft} {doc['callsign_phonetic']}"
    if req.level >= 2:
        text = f"{cs}, monitor the frequency, I've called you twice."
    elif req.repeat_text and random.random() < 0.5:
        text = f"{cs}, I say again, {req.repeat_text.split(',', 1)[-1].strip()}"
    else:
        text = f"{cs}, did you copy?"
    facility = _on_air_facility(doc)
    audio, ms = (None, 0)
    if voice_enabled():
        audio, ms = await run_in_threadpool(atc_radio.speak, text, facility, "atc", doc.get("radio_realism", True), _ctrl(doc, facility))
    line = {"role": "atc", "text": text, "ts": datetime.utcnow().isoformat(), "facility": facility, "nudge": req.level}
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$push": {"transcript": line},
                                                             "$inc": {"radio_stats.unanswered": 1}})
    return {"atc": text, "audio_base64": audio, "duration_ms": ms or atc_radio.estimate_ms([("atc", text)]), "facility": facility}


class ClearanceReq(BaseModel):
    kind: str = "takeoff"   # takeoff | land


class ClearanceSaidReq(BaseModel):
    text: str
    kind: str = "takeoff"


@router.post("/sessions/{session_id}/clearance")
async def clearance(session_id: str, req: Optional[ClearanceReq] = None):
    """Tower calls the waiting student back once the runway is free (the app decides when, from the traffic it shows).
    Only builds the transmission; /clearance/said records it once it was actually put on the air."""
    doc = await _get_session(session_id)
    s = SCENARIOS[doc["scenario_id"]]
    kind = (req.kind if req else "takeoff")
    if s.get("ctaf"):
        return {"atc": ""}
    ap = s["airport"]
    cs = f"{doc['aircraft_type'].split()[0]} {doc['callsign_phonetic']}"
    if kind == "land":
        # Proactive or after "number two": the app only asks when nobody is ahead and the student is still airborne
        if doc.get("land_cleared") or not any(o["id"] == "landing" for o in doc["objectives"]):
            return {"atc": ""}
        text = f"{cs}, wind {wind_words(ap)}, runway {rwy_words(ap['runway'])}, cleared to land."
    else:
        if not doc.get("pending_clearance") or doc.get("student_cleared"):
            return {"atc": ""}
        text = f"{cs}, runway {rwy_words(ap['runway'])}, cleared for takeoff."
    facility = doc["active_facility"]
    audio, ms = (None, 0)
    if voice_enabled():
        audio, ms = await run_in_threadpool(atc_radio.speak, text, facility, "atc", doc.get("radio_realism", True), _ctrl(doc, facility))
    return {"atc": text, "audio_base64": audio, "duration_ms": ms or atc_radio.estimate_ms([("atc", text)]), "facility": facility}


@router.post("/sessions/{session_id}/clearance/said")
async def clearance_said(session_id: str, req: ClearanceSaidReq):
    doc = await _get_session(session_id)
    line = {"role": "atc", "text": req.text[:300], "ts": datetime.utcnow().isoformat(), "facility": doc["active_facility"]}
    flag = "land_cleared" if req.kind == "land" else "student_cleared"
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"pending_clearance": False, flag: True},
                                                             "$push": {"transcript": line}})
    return {"ok": True}


@router.post("/sessions/{session_id}/stat")
async def radio_stat(session_id: str, req: StatReq):
    if req.event not in ("busy_tx", "hint_shown", "phrase_shown"):
        raise HTTPException(status_code=400, detail="Unknown event")
    await _get_session(session_id)
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$inc": {f"radio_stats.{req.event}": 1}})
    return {"ok": True}


def _radio_summary(stats: dict) -> dict:
    stats = stats or {}
    adv = stats.get("advisories", [])
    return {
        "wrong_freq": stats.get("wrong_freq", []),
        "busy_tx": stats.get("busy_tx", 0),
        "hint_shown": stats.get("hint_shown", 0),
        "phrase_shown": stats.get("phrase_shown", 0),
        "unanswered": stats.get("unanswered", 0),
        "advisories_ok": sum(1 for a in adv if a.get("correct") is True),
        "advisories_bad": sum(1 for a in adv if a.get("correct") is not True),
    }


def _radio_adjust(r: dict) -> int:
    return (3 * r["advisories_ok"] - 3 * len(r["wrong_freq"]) - 3 * r["busy_tx"] - 2 * r["phrase_shown"]
            - 1 * r["hint_shown"] - 4 * r["unanswered"] - 5 * r["advisories_bad"])


class ClipReq(BaseModel):
    key: str
    cs: str
    give_way: bool = False
    dist_nm: Optional[float] = None
    cross: bool = False
    flavor: Optional[str] = None       # arrival flavour: decides the compass direction spoken in the first call
    ref_type: Optional[str] = None     # aircraft to follow in sequence
    ref_leg: Optional[str] = None      # ... and where it is (downwind / base / final)


@router.get("/sessions/{session_id}/traffic-plan")
async def get_traffic_plan(session_id: str):
    doc = await _get_session(session_id)
    return traffic_plan(SCENARIOS[doc["scenario_id"]]["airport"])


@router.post("/sessions/{session_id}/radio-clip")
async def radio_clip(session_id: str, req: ClipReq):
    """Audio for one phase of a simulated aircraft (ambient only)."""
    doc = await _get_session(session_id)
    ap = SCENARIOS[doc["scenario_id"]]["airport"]
    ac = next((f for f in FLEET if f["cs"] == req.cs), FLEET[0])
    try:
        fl = (req.flavor or "full")[:20]
        ctx = {"dir": arr_dir_words(ap, fl), "flavor": fl, "nm": req.dist_nm,
               "ref_type": (req.ref_type or "")[:20], "ref_leg": (req.ref_leg or "")[:12]}
        lines = traffic_lines(ap, req.key, ac, req.give_way, _freq_words(ap["frequencies"].get("Ground", "")), ctx)
    except KeyError:
        raise HTTPException(status_code=400, detail="Unknown phase")
    fac_key = "CTAF" if req.key.startswith("ctaf") else (
        "Ground" if req.key.startswith(("dep_gnd", "gnd_")) or req.key in ("arr_gnd", "dep_monitor") else "Tower")
    facility = _station_name(ap, fac_key)
    audio, ms = (None, 0)
    if voice_enabled() and doc.get("traffic_level") != "none":
        audio, ms = await run_in_threadpool(atc_radio.exchange, lines, facility, ac["voice"], req.dist_nm, req.cross,
                                            _ctrl(doc, facility))
    return {"lines": [{"who": w, "text": t} for w, t in lines], "audio_base64": audio,
            "duration_ms": ms or atc_radio.estimate_ms(lines), "facility": facility, "cs": ac["cs"]}


_STATIC = {}


@router.get("/static/{kind}")
async def radio_static(kind: str):
    from fastapi.responses import Response
    if kind not in ("station", "atis", "empty"):
        raise HTTPException(status_code=404, detail="Unknown")
    if kind not in _STATIC:
        _STATIC[kind] = await run_in_threadpool(atc_radio.static_loop, kind)
    return Response(content=_STATIC[kind], media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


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
        transcript=t_lines, critical=s.get("critical", "the final clearance"),
    )
    radio = _radio_summary(doc.get("radio_stats"))
    user += ("\n\nRADIO USAGE (count these in procedure/comprehension findings): "
             f"wrong-frequency calls {len(radio['wrong_freq'])} {radio['wrong_freq']}, transmitted over busy frequency {radio['busy_tx']}, "
             f"hints shown {radio['hint_shown']}, model phrase revealed {radio['phrase_shown']}, unanswered ATC calls {radio['unanswered']}, "
             f"traffic advisories answered correctly {radio['advisories_ok']}, incorrectly or not answered {radio['advisories_bad']}.")
    debrief = await _llm_json(JSON_SYS, user)
    if debrief and isinstance(debrief.get("overall_score"), (int, float)):
        debrief["overall_score"] = int(max(0, min(100, debrief["overall_score"] + _radio_adjust(radio))))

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
            "debrief_status": "unavailable", "debrief": None, "metrics": metrics, "radio": radio,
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
        "debrief_status": "ready", "debrief": debrief, "metrics": metrics, "radio": radio,
        "overall_score": debrief.get("overall_score"),
    }
    await _db.atc_attempts_v2.insert_one(attempt)
    await _db.atc_sessions_v2.update_one({"id": session_id}, {"$set": {"complete": True}})
    attempt.pop("_id", None)
    return {"debrief_status": "ready", "attempt_id": attempt_id, "debrief": debrief,
            "metrics": metrics, "radio": radio, "objectives": doc["objectives"], "duration_s": attempt["duration_s"]}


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
            "radio": r.get("radio"),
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
