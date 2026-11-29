"""Iteration 18 - ATC Trainer Phase 1: airports, packs, charts, random freq, ATIS/ASOS, traffic, KOSU flow, KVTA CTAF, classic smoke."""
import os
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/atc/trainer"
CODE = "AEROREVIEW"
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")
CREATED = []
STATION_FREQS = {"118.450", "121.700", "119.300", "134.200", "121.350", "118.800", "125.950", "121.125", "122.700"}


@pytest.fixture(scope="module")
def c():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if MONGO_URL:
        cl = MongoClient(MONGO_URL)
        for sid in CREATED:
            cl[DB_NAME].atc_sessions_v2.delete_one({"id": sid})
        cl.close()


def new_session(c, scen):
    r = c.post(f"{API}/sessions", json={"scenario_id": scen, "access_code": CODE, "mode": "guided", "text_mode": True})
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED.append(d["id"])
    return d


# Airports & packs
class TestAirports:
    def test_airports(self, c):
        d = c.get(f"{API}/airports").json()
        m = {a["icao"]: a for a in d}
        assert set(m) == {"KVNY", "KOSU", "KVTA"}
        assert m["KVNY"]["towered"] and m["KOSU"]["towered"] and not m["KVTA"]["towered"]
        for a in d:
            assert a["pack_bytes"] > 10000

    @pytest.mark.parametrize("icao", ["KVNY", "KOSU", "KVTA"])
    def test_pack(self, c, icao):
        r = c.get(f"{API}/airports/{icao}/pack")
        assert r.status_code == 200
        d = r.json()
        assert d["charts"] and all(ch["url"].startswith("/api/atc/trainer/chart/") and ch["bytes"] > 0 for ch in d["charts"])
        assert len(d["scenarios"]) >= 1 and all(s.get("objectives") for s in d["scenarios"])

    def test_pack_404(self, c):
        assert c.get(f"{API}/airports/KXXX/pack").status_code == 404

    def test_scenarios_by_airport(self, c):
        ids = lambda ap: {s["id"]: s for s in c.get(f"{API}/scenarios", params={"airport": ap}).json()}
        assert set(ids("KOSU")) == {"kosu_departure", "kosu_arrival"}
        assert set(ids("KVTA")) == {"ctaf_pattern_kvta"}
        kv = ids("KVNY")
        assert set(kv) == {"vfr_departure_classd", "vfr_arrival_classd", "flight_following"}
        assert kv["flight_following"]["playable"] is False

    @pytest.mark.parametrize("name,mt", [("kosu_ad", "image/png"), ("kvta_sat", "image/jpeg"),
                                         ("kvny_sec_detail", "image/jpeg"), ("kvny_tac", "image/jpeg")])
    def test_chart(self, c, name, mt):
        r = c.get(f"{API}/chart/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith(mt) and len(r.content) > 1000

    def test_chart_404(self, c):
        assert c.get(f"{API}/chart/nope").status_code == 404


# Session creation, ATIS, traffic
class TestSession:
    def test_random_freq_and_objectives(self, c):
        freqs = set()
        for _ in range(3):
            d = new_session(c, "kosu_departure")
            assert d["tuned_frequency"] not in STATION_FREQS
            assert 118.0 <= float(d["tuned_frequency"]) < 136.0
            freqs.add(d["tuned_frequency"])
            assert d["traffic_level"] in ("low", "medium", "high")
            for o in d["objectives"]:
                assert "instruction" in o and "say" in o
            assert any("{" not in o["say"] and o["say"] for o in d["objectives"])
        assert len(freqs) >= 2

    def test_atis_kosu(self, c):
        d = new_session(c, "kosu_departure")
        r = c.get(f"{API}/sessions/{d['id']}/atis").json()
        assert r["text"] and r["duration_ms"] > 0
        assert next(o for o in r["objectives"] if o["id"] == "atis")["status"] == "done"
        assert c.get(f"{API}/sessions/{d['id']}").json()["atis_obtained"] is True

    def test_asos_kvta(self, c):
        d = new_session(c, "ctaf_pattern_kvta")
        r = c.get(f"{API}/sessions/{d['id']}/atis").json()
        assert "automated weather observation" in r["text"].lower()

    def test_traffic(self, c):
        d = new_session(c, "kosu_departure")
        r = c.get(f"{API}/sessions/{d['id']}/traffic", params={"frequency": "121.700"}, timeout=60).json()
        assert len(r["lines"]) > 0 and r["duration_ms"] > 0
        e = c.get(f"{API}/sessions/{d['id']}/traffic", params={"frequency": "133.333"}).json()
        assert e["lines"] == []

    def test_traffic_ctaf(self, c):
        d = new_session(c, "ctaf_pattern_kvta")
        r = c.get(f"{API}/sessions/{d['id']}/traffic", params={"frequency": "122.700"}, timeout=60).json()
        assert r["lines"] and all(l["who"] == "pilot" for l in r["lines"])
        assert any("traffic" in l["text"].lower() for l in r["lines"])


# KOSU departure flow & KVTA CTAF
class TestFlows:
    def test_wrong_freq(self, c):
        d = new_session(c, "kosu_departure")
        r = c.post(f"{API}/sessions/{d['id']}/transmit", json={"message": "State Ground hello", "frequency": "119.300", "is_text": True}).json()
        assert r["no_response"] is True and "121.700" in r["instructor"]

    def test_kosu_departure_flow(self, c):
        d = new_session(c, "kosu_departure")
        sid = d["id"]
        c.get(f"{API}/sessions/{sid}/atis")
        T = lambda msg, fq, pos: c.post(f"{API}/sessions/{sid}/transmit", json={"message": msg, "frequency": fq, "is_text": True, "position": pos}, timeout=90).json()
        r1 = T("State Ground, Cessna 428 Alpha Echo, at the ramp, with information Alpha, VFR departure to the west, request taxi", "121.700", "Rampa")
        print("R1", r1.get("atc"), "|", r1.get("instructor"))
        assert r1["atc"]
        r2 = T(f"Taxi to runway 27L via the instructed route, Cessna 8 Alpha Echo. ATC said: {r1['atc'][:200]}", "121.700", "Rodaje")
        print("R2", r2.get("atc"), "|", r2.get("handoff"), "|", r2.get("instructor"))
        r3 = r2
        if not r2.get("handoff"):
            r3 = T("Holding short runway 27L, Cessna 8 Alpha Echo, ready for departure", "121.700", "Punto de espera 27L")
            print("R3", r3.get("atc"), "|", r3.get("handoff"))
        sess = c.get(f"{API}/sessions/{sid}").json()
        assert sess["active_frequency"] == "118.800", f"handoff not applied: {sess['active_frequency']} {sess['active_facility']}"
        r4 = T("State Tower, Cessna 428 Alpha Echo, holding short runway 27L, ready for departure, VFR to the west", "118.800", "Punto de espera 27L")
        print("R4", r4.get("atc"), "|", r4.get("session_complete"))
        if not r4["session_complete"]:
            r4 = T("Runway two seven left cleared for takeoff, wind two seven zero at eight, will report westbound departure, Cessna 428 Alpha Echo", "118.800", "Pista 27L")
            print("R5", r4.get("atc"), "|", r4.get("session_complete"))
        assert r4["session_complete"] is True

    def test_kvny_ground_handoff_regression(self, c):
        d = new_session(c, "vfr_departure_classd")
        sid = d["id"]
        T = lambda msg: c.post(f"{API}/sessions/{sid}/transmit", json={"message": msg, "frequency": "121.700", "is_text": True, "position": "Rampa"}, timeout=90).json()
        r1 = T("Van Nuys Ground, Cessna 428 Alpha Echo, at the ramp with information Alpha, VFR departure, request taxi")
        print("KVNY R1", r1.get("atc"))
        r2 = T(f"Readback: {r1['atc']}")
        print("KVNY R2", r2.get("atc"), r2.get("handoff"))
        assert r2.get("handoff") and r2["handoff"]["frequency"] == "119.300"

    def test_kvta_ctaf(self, c):
        d = new_session(c, "ctaf_pattern_kvta")
        sid = d["id"]
        c.get(f"{API}/sessions/{sid}/atis")
        r = c.post(f"{API}/sessions/{sid}/transmit", json={
            "message": "Licking County traffic, Cessna 428 Alpha Echo, taxiing from the ramp to runway 27, Licking County",
            "frequency": "122.700", "is_text": True, "position": "Rampa"}, timeout=90).json()
        print("CTAF", r)
        assert r["no_response"] is False and r["atc"] == "" and r["instructor"]
        st = {o["id"]: o["status"] for o in r["objectives"]}
        assert st["ctaf_taxi"] == "done"


# Classic simulator smoke
class TestClassic:
    def test_classic_scenarios(self, c):
        r = c.get(f"{BASE_URL}/api/atc/scenarios")
        assert r.status_code == 200 and isinstance(r.json(), (list, dict))

    def test_classic_simulate(self, c):
        r = c.post(f"{BASE_URL}/api/atc/simulate", json={"scenario_id": "startup", "session_id": "TEST_iter18_classic",
                   "pilot_message": "Ground, Cessna 123AB at the ramp, request startup"}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["atc_response"] and d["frequency"] and d["atc_facility"]
        c.post(f"{BASE_URL}/api/atc/reset-session", json={"session_id": "TEST_iter18_classic"})
