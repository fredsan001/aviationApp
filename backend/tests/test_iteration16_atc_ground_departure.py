"""Iteration 16 - ATC Trainer: ground departure scenario, close charts, handoff Ground->Tower, arrival regression."""
import os
import time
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


# --- Catalog
class TestCatalog:
    def test_scenarios_order(self, client):
        r = client.get(f"{API}/scenarios")
        assert r.status_code == 200
        d = r.json()
        assert len(d) == 4
        assert d[0]["id"] == "vfr_departure_classd" and d[0]["playable"] is True
        assert d[0]["name"] == "Rodaje y Despegue — Clase D"
        assert d[1]["id"] == "vfr_arrival_classd" and d[1]["playable"] is True
        assert d[2]["playable"] is False and d[3]["playable"] is False

    def test_ground_detail(self, client):
        r = client.get(f"{API}/scenarios/vfr_departure_classd")
        assert r.status_code == 200
        d = r.json()
        assert d["initial_zoom"] == 15
        cc = d["close_chart"]
        assert cc["name"] == "kvny_ad" and cc["min_zoom"] == 14
        assert cc["bounds"]
        assert len(d["geo_route"]) == 7
        assert isinstance(d["route_holds"], list) and len(d["route_holds"]) == 2

    def test_arrival_detail(self, client):
        r = client.get(f"{API}/scenarios/vfr_arrival_classd")
        assert r.status_code == 200
        d = r.json()
        assert d["initial_zoom"] == 12
        assert d["close_chart"]["name"] == "kvny_ils16r"
        assert d["close_chart"]["min_zoom"] == 13
        assert d["close_chart"]["approx"] is True


# --- Chart images
class TestCharts:
    @pytest.mark.parametrize("name", ["kvny_ad", "kvny_ils16r"])
    def test_chart_png(self, client, name):
        r = client.get(f"{API}/chart/{name}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/png")
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(r.content) > 10000

    def test_chart_unknown(self, client):
        r = client.get(f"{API}/chart/nope_chart")
        assert r.status_code == 404

    def test_chart_traversal(self, client):
        r = client.get(f"{API}/chart/..%2F..%2Fetc%2Fpasswd")
        assert r.status_code == 404


# --- Ground flow
class TestGroundFlow:
    state = {}

    def _tx(self, client, msg, freq):
        r = client.post(f"{API}/sessions/{self.state['sid']}/transmit",
                        json={"message": msg, "frequency": freq, "is_text": True}, timeout=90)
        assert r.status_code == 200, r.text
        return r.json()

    def _sess(self, client):
        return client.get(f"{API}/sessions/{self.state['sid']}").json()

    def test_01_create(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": ACCESS_CODE, "scenario_id": "vfr_departure_classd",
            "callsign": "N428AE", "aircraft_type": "Cessna 172", "mode": "guided", "text_mode": True})
        assert r.status_code == 200, r.text
        d = r.json()
        CREATED_SESSIONS.append(d["id"])
        self.state["sid"] = d["id"]
        assert d["active_facility"] == "Van Nuys Ground"
        assert d["active_frequency"] == "121.700"
        assert "_id" not in d

    def test_02_atis(self, client):
        r = client.get(f"{API}/sessions/{self.state['sid']}/atis")
        assert r.status_code == 200
        d = r.json()
        assert "Bravo" in d["text"]
        assert next(o for o in d["objectives"] if o["id"] == "atis")["status"] == "done"

    def test_03_taxi_request_and_readback(self, client):
        d = self._tx(client, "Van Nuys Ground, Cessna four two eight alpha echo, at the ramp, VFR departure, with information Bravo, request taxi", "121.700")
        print("GND1:", d["atc"], "|", d["instructor"])
        assert d["no_response"] is False and d["atc"]
        handoff = d.get("handoff")
        tries = 0
        while not handoff and tries < 3:
            tries += 1
            d = self._tx(client, "Runway one six left, taxi via Alpha, hold short runway one six left, Cessna four two eight alpha echo", "121.700")
            print(f"GND{tries+1}:", d["atc"], "|", d.get("handoff"))
            handoff = d.get("handoff")
        s = self._sess(client)
        print("objectives:", [(o["id"], o["status"]) for o in s["objectives"]])
        assert handoff, "Ground never said 'contact Van Nuys Tower'"
        assert s["active_frequency"] == "119.300"
        assert s["active_facility"] == "Van Nuys Tower"

    def test_04_ground_freq_now_no_response(self, client):
        d = self._tx(client, "Van Nuys Ground, Cessna four two eight alpha echo, radio check", "121.700")
        assert d["no_response"] is True
        assert "119.300" in d["instructor"]

    def test_05_tower_takeoff(self, client):
        d = self._tx(client, "Van Nuys Tower, Cessna four two eight alpha echo, holding short runway one six left, ready for departure, VFR", "119.300")
        print("TWR1:", d["atc"], "|", d["instructor"])
        assert d["no_response"] is False and d["atc"]
        assert "tower" in d["facility"].lower()
        complete = d["session_complete"]
        tries = 0
        while not complete and tries < 3:
            tries += 1
            d = self._tx(client, "Runway one six left, cleared for takeoff, Cessna four two eight alpha echo", "119.300")
            print(f"TWR{tries+1}:", d["atc"], "|", d["session_complete"])
            complete = d["session_complete"]
        assert complete is True

    def test_06_finish_debrief(self, client):
        r = client.post(f"{API}/sessions/{self.state['sid']}/finish", timeout=150)
        assert r.status_code == 200, r.text
        d = r.json()
        print("finish keys:", list(d.keys()))
        aid = d.get("attempt_id") or d.get("id")
        if aid:
            CREATED_ATTEMPTS.append(aid)
        assert aid
        dr = client.get(f"{API}/debrief/{aid}", timeout=30)
        assert dr.status_code == 200
        body = dr.json()
        print("debrief keys:", list(body.keys()))
        assert body.get("debrief") or body.get("dimensions") or body.get("overall_rating")


# --- Arrival regression
class TestArrivalRegression:
    def test_arrival_initial_call(self, client):
        r = client.post(f"{API}/sessions", json={
            "access_code": ACCESS_CODE, "scenario_id": "vfr_arrival_classd", "mode": "guided", "text_mode": True})
        assert r.status_code == 200
        sid = r.json()["id"]
        CREATED_SESSIONS.append(sid)
        assert r.json()["active_frequency"] == "119.300"
        r = client.post(f"{API}/sessions/{sid}/transmit", json={
            "message": "Van Nuys Tower, Cessna four two eight alpha echo, ten miles east, two thousand five hundred, inbound for landing with Bravo",
            "frequency": "119.300", "is_text": True}, timeout=90)
        assert r.status_code == 200
        d = r.json()
        print("ARR:", d["atc"])
        assert d["no_response"] is False and d["atc"]
        assert "tower" in d["facility"].lower()

    def test_create_session_nonplayable(self, client):
        r = client.post(f"{API}/sessions", json={"access_code": ACCESS_CODE, "scenario_id": "flight_following"})
        assert r.status_code == 400
