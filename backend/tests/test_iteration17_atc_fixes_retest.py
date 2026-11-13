"""Iteration 17 - ATC Trainer retest: facility/frequency consistency (Fix 1), hi-res charts (Fix 4),
cross runway 16R in taxi (Fix 11, soft), catalog/arrival regression."""
import os
import struct
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("EXPO_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/atc/trainer"
ACCESS_CODE = "AEROREVIEW"
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")

CREATED_SESSIONS = []
CREATED_ATTEMPTS = []
FREQ_OF = {"Van Nuys Ground": "121.700", "Van Nuys Tower": "119.300"}


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if not MONGO_URL:
        return
    c = MongoClient(MONGO_URL)
    db = c[DB_NAME]
    for sid in CREATED_SESSIONS:
        db.atc_sessions_v2.delete_one({"id": sid})
    for aid in CREATED_ATTEMPTS:
        for coll in ("atc_attempts_v2", "atc_attempts"):
            db[coll].delete_one({"id": aid})
    c.close()


# --- Catalog regression
class TestCatalog:
    def test_order_ground_first(self, client):
        d = client.get(f"{API}/scenarios").json()
        assert d[0]["id"] == "vfr_departure_classd" and d[0]["playable"] is True
        assert d[1]["id"] == "vfr_arrival_classd" and d[1]["playable"] is True

    def test_arrival_label_short(self, client):
        d = client.get(f"{API}/scenarios/vfr_arrival_classd").json()
        assert d["close_chart"]["label"] == "Aproximación FAA ILS 16R"
        assert d["close_chart"]["approx"] is True

    def test_ground_taxi_objective_mentions_16r(self, client):
        d = client.get(f"{API}/scenarios/vfr_departure_classd").json()
        tx = next(o for o in d["objectives"] if o["id"] == "taxi_readback")
        assert "16R" in tx["detail"]


# --- Fix 4: hi-res chart PNGs
class TestCharts:
    @pytest.mark.parametrize("name", ["kvny_ad", "kvny_ils16r"])
    def test_chart_hires(self, client, name):
        r = client.get(f"{API}/chart/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/png")
        w, h = struct.unpack(">II", r.content[16:24])
        print(name, w, h, len(r.content))
        assert w >= 2500 and h >= 3800
        assert len(r.content) > 500_000


# --- Fix 1: facility always equals session active_facility, freq consistent
class TestGroundFlowConsistency:
    state = {"saw_cross": False}

    def _tx(self, client, msg, freq):
        before = client.get(f"{API}/sessions/{self.state['sid']}").json()
        r = client.post(f"{API}/sessions/{self.state['sid']}/transmit",
                        json={"message": msg, "frequency": freq, "is_text": True}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        after = client.get(f"{API}/sessions/{self.state['sid']}").json()
        print(f"TX[{freq}] {msg[:40]} -> {d['facility']}/{d['frequency']} | ATC: {d['atc']} | handoff={d.get('handoff')}")
        # responder facility == pre-transmit active facility
        assert d["facility"] == before["active_facility"]
        assert d["frequency"] == before["active_frequency"]
        # post state always internally consistent
        assert FREQ_OF[after["active_facility"]] == after["active_frequency"], after
        if not d.get("handoff"):
            assert after["active_facility"] == before["active_facility"]
            assert after["active_frequency"] == before["active_frequency"]
        # transcript atc entries tagged with responder facility
        atc_entries = [m for m in after["transcript"] if m["role"] == "atc"]
        if d["atc"]:
            assert atc_entries[-1]["facility"] == d["facility"]
        if "cross" in (d["atc"] or "").lower() and ("one six right" in d["atc"].lower() or "16r" in d["atc"].lower()):
            self.state["saw_cross"] = True
        return d

    def test_01_create(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": ACCESS_CODE, "scenario_id": "vfr_departure_classd",
            "callsign": "N428AE", "aircraft_type": "Cessna 172", "mode": "guided", "text_mode": True})
        assert r.status_code == 200, r.text
        d = r.json()
        CREATED_SESSIONS.append(d["id"])
        self.state["sid"] = d["id"]
        assert d["active_facility"] == "Van Nuys Ground" and d["active_frequency"] == "121.700"
        client.get(f"{API}/sessions/{d['id']}/atis")

    def test_02_ground_taxi_and_handoff(self, client):
        d = self._tx(client, "Van Nuys Ground, Cessna four two eight alpha echo, at the ramp, VFR departure, with information Bravo, request taxi", "121.700")
        assert d["facility"] == "Van Nuys Ground"
        handoff = d.get("handoff")
        tries = 0
        while not handoff and tries < 3:
            tries += 1
            d = self._tx(client, "Taxi runway one six left via Alpha, cross runway one six right, hold short runway one six left, Cessna four two eight alpha echo", "121.700")
            assert d["facility"] == "Van Nuys Ground"
            handoff = d.get("handoff")
        assert handoff, "Ground never handed off to Tower"
        assert handoff == {"facility": "Van Nuys Tower", "frequency": "119.300"}
        s = client.get(f"{API}/sessions/{self.state['sid']}").json()
        assert s["active_facility"] == "Van Nuys Tower" and s["active_frequency"] == "119.300"

    def test_03_tower_takeoff(self, client):
        d = self._tx(client, "Van Nuys Tower, Cessna four two eight alpha echo, holding short runway one six left, ready for departure, VFR", "119.300")
        assert d["facility"] == "Van Nuys Tower" and d["frequency"] == "119.300"
        tries = 0
        while not d["session_complete"] and tries < 3:
            tries += 1
            d = self._tx(client, "Runway one six left, cleared for takeoff, Cessna four two eight alpha echo", "119.300")
            assert d["facility"] == "Van Nuys Tower"
        assert d["session_complete"] is True

    def test_04_cross_runway_soft(self, client):
        # Fix 11 is LLM-nondeterministic: report, don't fail hard
        print("SAW 'cross runway one six right' in Ground clearance:", self.state["saw_cross"])
        if not self.state["saw_cross"]:
            pytest.xfail("Ground taxi clearance did not include 'cross runway one six right' (LLM nondeterministic)")

    def test_05_finish(self, client):
        r = client.post(f"{API}/sessions/{self.state['sid']}/finish", timeout=150)
        assert r.status_code == 200, r.text
        aid = r.json().get("attempt_id")
        if aid:
            CREATED_ATTEMPTS.append(aid)
        assert aid


# --- Arrival regression
class TestArrival:
    def test_arrival_tower(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": ACCESS_CODE, "scenario_id": "vfr_arrival_classd", "mode": "guided", "text_mode": True})
        assert r.status_code == 200
        sid = r.json()["id"]
        CREATED_SESSIONS.append(sid)
        r = client.post(f"{API}/sessions/{sid}/transmit", json={
            "message": "Van Nuys Tower, Cessna four two eight alpha echo, ten miles east, two thousand five hundred, inbound for landing with Bravo",
            "frequency": "119.300", "is_text": True}, timeout=90)
        d = r.json()
        print("ARR:", d["atc"])
        assert d["no_response"] is False and d["atc"]
        assert d["facility"] == "Van Nuys Tower" and d["frequency"] == "119.300"
