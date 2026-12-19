"""Iteration 22 - Class D situation library: traffic-plan events, radio-clip per key, phrase variants, standby."""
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
SCEN = {"KVNY": "vfr_departure_classd", "KOSU": "kosu_departure", "KVTA": "ctaf_pattern_kvta"}
TOWERED_KEYS = {"dep:std", "dep:intersect", "dep:rberr", "dep:prog", "dep:cross", "dep:luaw",
                "arr:full", "arr:saya", "arr:touchgo", "arr:goaround", "ovf:transit"}
CTAF_KEYS = {"dep:std", "dep:wait", "arr:full", "arr:follow", "arr:touchgo", "ovf:transit"}
GROUND_PREFIX = ("dep_gnd", "gnd_")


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


@pytest.fixture(scope="module")
def plans(c):
    out = {}
    for ap, scen in SCEN.items():
        s = new_session(c, scen)
        r = c.get(f"{API}/sessions/{s['id']}/traffic-plan")
        assert r.status_code == 200, r.text
        out[ap] = (s["id"], r.json())
    return out


# traffic-plan events dict
class TestPlanEvents:
    def test_kvny_events(self, plans):
        p = plans["KVNY"][1]
        assert set(p["events"].keys()) == TOWERED_KEYS

    def test_kosu_excludes_cross_luaw(self, plans):
        p = plans["KOSU"][1]
        assert set(p["events"].keys()) == TOWERED_KEYS - {"dep:cross", "dep:luaw"}

    def test_kvta_ctaf_only(self, plans):
        p = plans["KVTA"][1]
        assert set(p["events"].keys()) == CTAF_KEYS
        for evs in p["events"].values():
            assert all(e["key"].startswith("ctaf_") and e["fac"] == "CTAF" for e in evs)

    @pytest.mark.parametrize("ap", ["KVNY", "KOSU", "KVTA"])
    def test_paths_and_indices(self, plans, ap):
        p = plans[ap][1]
        for k in ("loop", "ovf", "out", "dep", "arr", "in"):
            assert isinstance(p[k], list) and len(p[k]) >= 2, k
        assert isinstance(p["td"], int) and p["td"] < len(p["arr"])
        assert isinstance(p["down"], int) and p["down"] < p["final"]
        for kind, evs in p["events"].items():
            for e in evs:
                if e["stage"] == "hold":
                    assert e["idx"] is None
                else:
                    assert 0 <= e["idx"] < len(p[e["stage"]]), (ap, kind, e)


def _expected_fac(ap, key):
    if key.startswith("ctaf"):
        return "Licking County Traffic"
    name = {"KVNY": "Van Nuys", "KOSU": "State"}[ap]
    if key.startswith(GROUND_PREFIX) or key in ("arr_gnd", "dep_monitor"):
        return f"{name} Ground"
    return f"{name} Tower"


# radio-clip for every event key
class TestRadioClips:
    @pytest.mark.parametrize("ap", ["KVNY", "KOSU", "KVTA"])
    def test_every_key(self, c, plans, ap):
        sid, p = plans[ap]
        keys = sorted({e["key"] for evs in p["events"].values() for e in evs})
        bad = []
        for k in keys:
            r = c.post(f"{API}/sessions/{sid}/radio-clip", json={"key": k, "cs": p["fleet"][1]["cs"], "give_way": False})
            if r.status_code != 200:
                bad.append((k, r.status_code, r.text[:100]))
                continue
            d = r.json()
            if not d["lines"] or not all(l["text"] for l in d["lines"]):
                bad.append((k, "no lines"))
            if d["facility"] != _expected_fac(ap, k):
                bad.append((k, d["facility"], _expected_fac(ap, k)))
        assert not bad, bad

    @pytest.mark.parametrize("key", ["dep_gnd", "dep_twr", "arr_twr", "arr_mid", "arr_exit", "gnd_prog", "ovf_req"])
    def test_variants(self, c, plans, key):
        sid, p = plans["KVNY"]
        seen = set()
        for _ in range(14):
            r = c.post(f"{API}/sessions/{sid}/radio-clip", json={"key": key, "cs": p["fleet"][0]["cs"]})
            assert r.status_code == 200
            seen.add(" | ".join(l["text"] for l in r.json()["lines"]))
            if len(seen) > 1:
                break
        assert len(seen) > 1, f"{key} only one variant: {seen}"

    def test_kvny_phrases(self, c, plans):
        sid, p = plans["KVNY"]
        cs = p["fleet"][0]["cs"]
        def txt(k, gw=False):
            return " ".join(l["text"] for l in c.post(f"{API}/sessions/{sid}/radio-clip", json={"key": k, "cs": cs, "give_way": gw}).json()["lines"]).lower()
        assert "negative" in txt("dep_gnd_err") and "alpha three" in txt("dep_gnd_err")
        assert "give way" in txt("gnd_prog2")
        assert "cross runway one six right" in txt("gnd_cross")
        assert "line up and wait" in txt("dep_luaw")
        assert "cleared for the option" in txt("arr_option")
        assert "follow the skyhawk" in txt("arr_follow")
        assert "go around" in txt("arr_ga")
        t = ""
        for _ in range(12):
            t += txt("ovf_req")
        assert "transition approved" in t or "remain outside" in t

    def test_kvta_follow(self, c, plans):
        sid, p = plans["KVTA"]
        r = c.post(f"{API}/sessions/{sid}/radio-clip", json={"key": "ctaf_follow", "cs": p["fleet"][0]["cs"]}).json()
        assert "i'll follow him" in r["lines"][0]["text"].lower()

    def test_unknown_key_400(self, c, plans):
        sid, p = plans["KVNY"]
        r = c.post(f"{API}/sessions/{sid}/radio-clip", json={"key": "nope", "cs": "x"})
        assert r.status_code == 400
