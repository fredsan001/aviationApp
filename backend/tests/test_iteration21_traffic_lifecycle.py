"""Iteration 21 - Traffic lifecycle plan, per-phase radio clips, static loops."""
import os
import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env')
load_dotenv('/app/backend/.env')
BASE_URL = os.environ.get("EXPO_PUBLIC_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/atc/trainer"
CODE = "AEROREVIEW"
SESSIONS = []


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
    cl.close()


def new_session(c, scen, level="high"):
    r = c.post(f"{API}/sessions", json={"scenario_id": scen, "access_code": CODE, "mode": "guided",
                                         "text_mode": True, "traffic_level": level})
    assert r.status_code == 200, r.text
    d = r.json()
    SESSIONS.append(d["id"])
    return d


# Traffic plan per airport
class TestTrafficPlan:
    @pytest.mark.parametrize("scen,towered", [("vfr_departure_classd", True), ("kosu_departure", True),
                                               ("ctaf_pattern_kvta", False)])
    def test_plan(self, c, scen, towered):
        s = new_session(c, scen)
        r = c.get(f"{API}/sessions/{s['id']}/traffic-plan")
        assert r.status_code == 200, r.text
        p = r.json()
        for k in ("out", "dep", "arr", "in"):
            assert isinstance(p[k], list) and len(p[k]) >= 2, k
            assert all("lat" in pt and "lon" in pt for pt in p[k])
        for k in ("final", "wait", "conflict"):
            assert isinstance(p[k], int)
        assert p["final"] < len(p["arr"]) and p["wait"] < len(p["in"]) and p["conflict"] < len(p["out"])
        assert len(p["fleet"]) == 6
        facs = {e["fac"] for e in p["dep_events"] + p["arr_events"]}
        if towered:
            assert facs == {"Ground", "Tower"}
            assert [e["key"] for e in p["dep_events"]] == ["dep_gnd", "dep_twr"]
            assert [e["key"] for e in p["arr_events"]] == ["arr_twr", "arr_mid", "arr_exit", "arr_gnd"]
        else:
            assert facs == {"CTAF"}
            assert all(e["key"].startswith("ctaf_") for e in p["dep_events"] + p["arr_events"])
        # idx must be inside path bounds
        for e in p["dep_events"] + p["arr_events"]:
            if e["stage"] != "hold":
                assert 0 <= e["idx"] < len(p[e["stage"]]), e
        # out path ends where dep path begins its runway part (continuity, < 200 m gap)
        print(scen, "out end", p["out"][-1], "dep start", p["dep"][0])

    def test_kvny_dep_heads_south_on_16l(self, c):
        s = new_session(c, "vfr_departure_classd")
        p = c.get(f"{API}/sessions/{s['id']}/traffic-plan").json()
        dep = p["dep"]
        assert dep[-1]["lat"] < dep[0]["lat"] - 0.1  # climbs out to the south
        arr = p["arr"]
        fin, thr = arr[p["final"]], arr[p["final"] + 1]
        assert thr["lat"] < fin["lat"]  # landing southbound


# Per-phase radio clips
class TestRadioClip:
    @pytest.mark.parametrize("key,fac", [("dep_gnd", "Van Nuys Ground"), ("dep_twr", "Van Nuys Tower"),
                                         ("arr_twr", "Van Nuys Tower"), ("arr_mid", "Van Nuys Tower"),
                                         ("arr_exit", "Van Nuys Tower"), ("arr_gnd", "Van Nuys Ground")])
    def test_kvny_keys(self, c, key, fac):
        s = new_session(c, "vfr_departure_classd")
        r = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": key, "cs": "N84T", "dist_nm": 3.0}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["facility"] == fac and d["cs"] == "N84T" and d["duration_ms"] > 0
        assert len(d["lines"]) >= 2
        assert any("eight four tango" in l["text"] for l in d["lines"])
        print(key, "audio:", bool(d["audio_base64"]), d["duration_ms"])

    def test_give_way_text(self, c):
        s = new_session(c, "vfr_departure_classd")
        a = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": "arr_gnd", "cs": "N32V", "give_way": True}, timeout=90).json()
        b = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": "arr_gnd", "cs": "N32V", "give_way": False}, timeout=90).json()
        ta = " ".join(l["text"] for l in a["lines"])
        tb = " ".join(l["text"] for l in b["lines"])
        assert "give way" in ta.lower() and "give way" not in tb.lower() and ta != tb

    def test_kosu_facility(self, c):
        s = new_session(c, "kosu_departure")
        d = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": "dep_twr", "cs": "N71D"}, timeout=90).json()
        assert d["facility"] == "State Tower", d["facility"]

    @pytest.mark.parametrize("key", ["ctaf_taxi", "ctaf_dep", "ctaf_in", "ctaf_down", "ctaf_base", "ctaf_final", "ctaf_clear"])
    def test_kvta_ctaf(self, c, key):
        s = new_session(c, "ctaf_pattern_kvta")
        r = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": key, "cs": "N55G", "cross": True, "dist_nm": 9}, timeout=90)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["facility"] == "Licking County Traffic", d["facility"]
        assert len(d["lines"]) == 1 and d["lines"][0]["text"].startswith("Licking County traffic")

    def test_unknown_key(self, c):
        s = new_session(c, "vfr_departure_classd")
        r = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": "bogus", "cs": "N84T"})
        assert r.status_code == 400

    def test_unknown_session(self, c):
        r = c.post(f"{API}/sessions/nope-xyz/radio-clip", json={"key": "dep_gnd", "cs": "N84T"})
        assert r.status_code == 404

    def test_level_none_no_audio(self, c):
        s = new_session(c, "vfr_departure_classd", level="none")
        d = c.post(f"{API}/sessions/{s['id']}/radio-clip", json={"key": "dep_gnd", "cs": "N84T"}, timeout=60).json()
        assert d["audio_base64"] is None and d["duration_ms"] > 0


# Static background loops
class TestStatic:
    @pytest.mark.parametrize("kind", ["station", "atis", "empty"])
    def test_static(self, c, kind):
        r = requests.get(f"{API}/static/{kind}", timeout=60)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("audio/mpeg")
        assert len(r.content) > 5000

    def test_static_unknown(self, c):
        assert requests.get(f"{API}/static/foo").status_code == 404
