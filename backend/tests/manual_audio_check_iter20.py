"""Manual check: voice audio present for advisory / nudge (not a pytest module)."""
import os, time, requests
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv('/app/frontend/.env'); load_dotenv('/app/backend/.env')
API = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api/atc/trainer"
s = requests.post(f"{API}/sessions", json={"scenario_id": "vfr_arrival_classd", "access_code": "AEROREVIEW", "mode": "guided", "text_mode": False, "traffic_level": "high"}).json()
sid = s["id"]
try:
    print("expected:", s["active_facility"], s["active_frequency"])
    t = time.time(); a = requests.post(f"{API}/sessions/{sid}/advisory", json={"own": {"lat": 34.2, "lon": -118.5, "hdg": 90, "alt": 2500}, "target": {"cs": "N1", "type": "Bonanza", "lat": 34.2, "lon": -118.45, "hdg": 270, "alt": 12500}}).json()
    print(f"advisory {time.time()-t:.1f}s audio={bool(a.get('audio_base64'))} ms={a['duration_ms']} text={a['atc']}")
    t = time.time(); n = requests.post(f"{API}/sessions/{sid}/nudge", json={"level": 1, "repeat_text": "Cessna 8AE, make straight in runway one six right, report two mile final"}).json()
    print(f"nudge {time.time()-t:.1f}s audio={bool(n.get('audio_base64'))} text={n['atc']}")
    t = time.time(); tr = requests.get(f"{API}/sessions/{sid}/traffic", params={"frequency": s["active_frequency"]}).json()
    print(f"traffic audible {time.time()-t:.1f}s audio={bool(tr.get('audio_base64'))} ac={[x['type'] for x in tr['aircraft']]}")
    for lvl in (0,):
        r = requests.post(f"{API}/sessions/{sid}/nudge", json={"level": 2}).json(); print("nudge2:", r["atc"])
    r = requests.post(f"{API}/sessions/{sid}/transmit", json={"message": "hello", "frequency": s["active_frequency"], "is_text": True}).json()
    print("transmit after advisory w/o ack: advisory_reply", r.get("advisory_reply"), "| instr:", r["instructor"][:90])
finally:
    MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]].atc_sessions_v2.delete_one({"id": sid})
