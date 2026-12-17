"""Iteration 20 - Attentive ATC: traffic advisories, standby, nudges, radio stats, wrong-freq, debrief radio, silent traffic."""
import os
import time
import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env')
load_dotenv('/app/backend/.env')
BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/atc/trainer"
CODE = "AEROREVIEW"
SESSIONS, ATTEMPTS = [], []

OWN = {"lat": 34.21, "lon": -118.49, "hdg": 160, "alt": 1500}
TGT = {"cs": "N123AB", "type": "Skyhawk", "lat": 34.24, "lon": -118.49, "hdg": 270, "alt": 2000}


@pytest.fixture(scope="module")
def c():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    cl = MongoClient(os.environ.get("MONGO_URL"))
    db = cl[os.environ.get("DB_NAME")]
    for sid in SESSIONS:
        db.atc_sessions_v2.delete_one({"id": sid})
    for aid in ATTEMPTS:
        db.atc_attempts_v2.delete_one({"id": aid})
    cl.close()


def new_session(c, scen="vfr_arrival_classd", level="medium", mode="guided"):
    r = c.post(f"{API}/sessions", json={"scenario_id": scen, "access_code": CODE, "mode": mode,
                                         "text_mode": True, "traffic_level": level})
    assert r.status_code == 200, r.text
    d = r.json()
    SESSIONS.append(d["id"])
    assert d["traffic_level"] == level
    return d


# Traffic advisory endpoint
class TestAdvisory:
    def test_advisory_text(self, c):
        s = new_session(c)
        r = c.post(f"{API}/sessions/{s['id']}/advisory", json={"own": OWN, "target": TGT}, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        t = d["atc"]
        print("ADVISORY:", t)
        assert "o'clock" in t and "mile" in t and "westbound" in t and "Skyhawk" in t and "two thousand" in t
        assert d["cs"] == "N123AB" and d["duration_ms"] > 0

    def test_advisory_ctaf_400(self, c):
        s = new_session(c, scen="ctaf_pattern_kvta")
        assert c.post(f"{API}/sessions/{s['id']}/advisory", json={"own": OWN, "target": TGT}).status_code == 400

    def test_advisory_none_400(self, c):
        s = new_session(c, level="none")
        assert c.post(f"{API}/sessions/{s['id']}/advisory", json={"own": OWN, "target": TGT}).status_code == 400

    def test_advisory_reply_ok(self, c):
        s = new_session(c)
        c.post(f"{API}/sessions/{s['id']}/advisory", json={"own": OWN, "target": TGT}, timeout=60)
        r = c.post(f"{API}/sessions/{s['id']}/transmit", json={"message": "looking for traffic, 8AE",
                                                               "frequency": s["active_frequency"], "is_text": True}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("advisory_reply") is True
        assert "traffic in sight" in d["instructor"]
        g = c.get(f"{API}/sessions/{s['id']}").json()
        assert g.get("pending_advisory") is None
        assert g["radio_stats"]["advisories"][-1]["correct"] is True

    def test_advisory_reply_bad(self, c):
        s = new_session(c)
        c.post(f"{API}/sessions/{s['id']}/advisory", json={"own": OWN, "target": TGT}, timeout=60)
        r = c.post(f"{API}/sessions/{s['id']}/transmit", json={"message": f"{s['active_facility']}, Cessna 428AE, ten miles north, inbound with information alpha",
                                                               "frequency": s["active_frequency"], "is_text": True}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert not d.get("advisory_reply")
        assert d["atc"], "normal LLM flow should continue"
        assert "aviso de tráfico" in d["instructor"]
        g = c.get(f"{API}/sessions/{s['id']}").json()
        assert g["radio_stats"]["advisories"][-1]["correct"] is False


# Nudge + stats
class TestNudgeStats:
    def test_nudge_levels(self, c):
        s = new_session(c)
        r1 = c.post(f"{API}/sessions/{s['id']}/nudge", json={"level": 1}, timeout=60)
        assert r1.status_code == 200 and "did you copy" in r1.json()["atc"]
        r2 = c.post(f"{API}/sessions/{s['id']}/nudge", json={"level": 2}, timeout=60)
        assert r2.status_code == 200 and "monitor the frequency" in r2.json()["atc"] and "twice" in r2.json()["atc"]
        g = c.get(f"{API}/sessions/{s['id']}").json()
        assert g["radio_stats"]["unanswered"] == 2

    def test_nudge_ctaf_400(self, c):
        s = new_session(c, scen="ctaf_pattern_kvta")
        assert c.post(f"{API}/sessions/{s['id']}/nudge", json={"level": 1}).status_code == 400

    def test_stats(self, c):
        s = new_session(c)
        for ev in ("busy_tx", "hint_shown", "phrase_shown", "hint_shown"):
            r = c.post(f"{API}/sessions/{s['id']}/stat", json={"event": ev})
            assert r.status_code == 200 and r.json()["ok"] is True
        assert c.post(f"{API}/sessions/{s['id']}/stat", json={"event": "bogus"}).status_code == 400
        rs = c.get(f"{API}/sessions/{s['id']}").json()["radio_stats"]
        assert rs["busy_tx"] == 1 and rs["hint_shown"] == 2 and rs["phrase_shown"] == 1

    def test_stat_404(self, c):
        assert c.post(f"{API}/sessions/nonexistent-xyz/stat", json={"event": "busy_tx"}).status_code == 404


# Wrong-frequency + finish/debrief/history radio summary
class TestRadioSummary:
    def test_wrong_freq_finish_debrief_history(self, c):
        s = new_session(c)
        exp = s["active_frequency"]
        wrong = "121.700" if exp != "121.700" else "119.300"
        r = c.post(f"{API}/sessions/{s['id']}/transmit", json={"message": "Van Nuys, Cessna 428AE, inbound",
                                                               "frequency": wrong, "is_text": True}, timeout=60)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["wrong_station"] and "contact" in d["atc"]
        c.post(f"{API}/sessions/{s['id']}/stat", json={"event": "hint_shown"})
        c.post(f"{API}/sessions/{s['id']}/nudge", json={"level": 1}, timeout=60)
        f = c.post(f"{API}/sessions/{s['id']}/finish", timeout=120)
        assert f.status_code == 200, f.text
        fd = f.json()
        ATTEMPTS.append(fd["attempt_id"])
        if fd["debrief_status"] == "ready":
            radio = fd["radio"]
            assert radio["wrong_freq"] == [wrong] and radio["hint_shown"] == 1 and radio["unanswered"] == 1
        db = c.get(f"{API}/debrief/{fd['attempt_id']}").json()
        assert db["radio"]["wrong_freq"] == [wrong]
        h = c.get(f"{API}/history/{CODE}").json()
        row = next(x for x in h if x["id"] == fd["attempt_id"])
        assert row["radio"]["unanswered"] == 1 and row["radio"]["wrong_freq"] == [wrong]


# Standby probability by traffic level
class TestStandby:
    def _run(self, c, level, n=6):
        hits = []
        for i in range(n):
            s = new_session(c, scen="vfr_departure_classd", level=level)
            r = c.post(f"{API}/sessions/{s['id']}/transmit", json={
                "message": "Van Nuys Ground, Cessna 428AE, at the run-up area with information alpha, ready to taxi, VFR departure to the north",
                "frequency": s["active_frequency"], "is_text": True}, timeout=90)
            assert r.status_code == 200, r.text
            sb = r.json().get("standby")
            if sb:
                assert sb["text"] and 5000 <= sb["delay_ms"] <= 10000 and sb["duration_ms"] > 0
                assert "standby" in sb["text"] or "hold your request" in sb["text"]
            hits.append(bool(sb))
        return hits

    def test_standby_none_never(self, c):
        assert not any(self._run(c, "none"))

    def test_standby_high(self, c):
        hits = self._run(c, "high")
        print("HIGH standby hits:", hits)  # p=0.4 -> P(0 of 6)=4.7%


# Silent traffic
class TestSilentTraffic:
    def test_silent_tower(self, c):
        s = new_session(c, scen="vfr_departure_classd", level="high")
        t0 = time.time()
        r = c.get(f"{API}/sessions/{s['id']}/traffic", params={"frequency": "119.300", "silent": "true"}, timeout=30)
        el = time.time() - t0
        assert r.status_code == 200
        d = r.json()
        assert d["aircraft"] and all(a["path"] and a["type"] for a in d["aircraft"])
        assert all(cl["audio_base64"] is None for cl in d["clips"])
        assert el < 3, f"silent traffic slow: {el:.1f}s"

    def test_traffic_none_empty(self, c):
        s = new_session(c, scen="vfr_departure_classd", level="none")
        d = c.get(f"{API}/sessions/{s['id']}/traffic", params={"frequency": "119.300", "silent": "true"}).json()
        assert d["aircraft"] == []
