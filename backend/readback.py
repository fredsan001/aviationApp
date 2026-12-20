"""Readback challenge for the Path "Práctica" step.

Each card: a controller instruction (text + spoken words for TTS), four readbacks
(one correct, three with a typical mistake and the reason in Spanish) and the
route the instruction refers to, drawn over the airport's aerial image.
Everything is built from the ATC trainer airports, so values always match.
"""
import json
import math
import os
import random
import uuid

import atc_data as D

_HERE = os.path.dirname(os.path.abspath(__file__))
_CHARTS = json.load(open(os.path.join(_HERE, "atc_charts", "charts.json")))

# Runway centrelines from OpenStreetMap (first end, second end)
RUNWAYS = {
    "KVNY": [("16R/34L", (34.218915, -118.491256), (34.197001, -118.489184)),
             ("16L/34R", (34.208025, -118.488977), (34.218981, -118.490010))],
    "KOSU": [("05/23", (40.076282, -83.078458), (40.082718, -83.068909)),
             ("09R/27L", (40.077160, -83.081619), (40.077860, -83.063757)),
             ("09L/27R", (40.083116, -83.068223), (40.082701, -83.078897))],
    "KCMH": [("10L/28R", (40.003209, -82.907652), (40.001601, -82.879170)),
             ("10R/28L", (39.993660, -82.909192), (39.991630, -82.873199))],
    "KCVG": [("18L/36R", (39.055851, -84.646674), (39.028418, -84.646800)),
             ("36C/18C", (39.034558, -84.668749), (39.064738, -84.668625)),
             ("09/27", (39.046371, -84.695078), (39.046270, -84.652862)),
             ("36L/18R", (39.048937, -84.683828), (39.070872, -84.683744))],
}

# Per airport: the routes the cards reuse and the words Ground/Tower say there
AP = {
    "KVNY": {"ground": D.VNY_GROUND_ROUTE, "hold": 5, "pattern_m": 1300,
             "taxi": ["taxi via Alpha, Charlie", "cross runway 16R"], "taxi_key": "cross runway 16R",
             "taxi_bad": ("cross runway 16R", "hold short runway 16R"), "exit": "turn left next taxiway",
             "dep_hdg": "160", "parallel": True},
    "KOSU": {"ground": D.OSU_GROUND_ROUTE, "hold": 5, "pattern_m": 1300,
             "taxi": ["taxi via Alpha"], "taxi_key": None, "taxi_bad": ("taxi via Alpha", "taxi via Bravo"),
             "exit": "turn left next taxiway", "dep_hdg": "270", "parallel": True},
    "KCMH": {"ground": D.CMH_GROUND_ROUTE, "hold": D.CMH_HOLD_IDX, "pattern_m": 1700,
             "taxi": ["taxi via Alpha, Alpha One", "hold short runway 28L"], "taxi_key": "hold short runway 28L",
             "taxi_bad": ("Alpha, Alpha One", "Alpha, Alpha Two"), "exit": "turn left at Alpha Three",
             "dep_hdg": "280", "parallel": True},
    "KCVG": {"ground": D.CVG_GROUND_ROUTE, "hold": D.CVG_HOLD_IDX, "pattern_m": 2500,
             "taxi": ["taxi via Mike, Delta", "hold short runway 36C"], "taxi_key": "hold short runway 36C",
             "taxi_bad": ("Mike, Delta", "Mike, Bravo"), "exit": "turn right at Mike",
             "dep_hdg": "360", "parallel": True},
}

# Which instructions each level practises (by its video category)
BY_CATEGORY = {
    "CLEARANCE": ["squawk", "altimeter", "vfr_clearance", "contact_tower", "contact_ground"],
    "ATIS": ["taxi_out", "altimeter", "squawk", "contact_ground"],
    "GROUND": ["taxi_out", "exit_ground", "hold_position", "taxi_out", "contact_tower"],
    "TWR": ["lineup", "takeoff", "pattern_entry", "cleared_land", "go_around", "exit_ground"],
    "DEPARTURE": ["takeoff", "dep_heading", "contact_departure", "squawk"],
    "APPROACH": ["squawk_alt", "pattern_entry", "contact_tower", "cleared_land"],
    "EMERGENCIES": ["go_around", "hold_position", "traffic_turn", "cleared_land"],
}
ALL = sorted({t for v in BY_CATEGORY.values() for t in v})

_NATO = {"A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "G": "Golf",
         "H": "Hotel", "J": "Juliett", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November", "P": "Papa",
         "R": "Romeo", "S": "Sierra", "T": "Tango", "W": "Whiskey", "X": "X-ray", "Y": "Yankee", "Z": "Zulu"}
_TYPES = ["Cessna", "Cessna", "Skyhawk", "Cherokee", "Piper"]
_NUM = {**D._W}


def _digits(s: str) -> str:
    return " ".join(_NUM.get(c, c) for c in s if c.strip())


def _alt_words(ft: int) -> str:
    th, hu = divmod(ft, 1000)
    out = []
    if th:
        out.append(f"{_digits(str(th))} thousand")
    if hu:
        out.append(f"{_digits(str(hu // 100))} hundred")
    return " ".join(out)


def _alt_disp(ft: int) -> str:
    return f"{ft:,}"


def _freq_disp(f: str) -> str:
    return f.rstrip("0").rstrip(".") if "." in f else f


def _say(text: str) -> str:
    """Display text -> radio words ('runway 16L' -> 'runway one six left', '121.7' -> 'one two one point seven')."""
    import re
    def num(m):
        tok = m.group(0)
        if "," in tok:  # altitude 1,800
            return _alt_words(int(tok.replace(",", "")))
        if "." in tok:
            return D.freq_words(tok)
        return _digits(tok)
    t = re.sub(r"\b\d{1,2}[LRC]\b", lambda m: D.rwy_words(m.group(0)), text)
    t = re.sub(r"\d[\d,]*(?:\.\d+)?", num, t)
    return t.replace("Alpha One", "Alpha one")


class Callsign:
    def __init__(self, rnd: random.Random):
        self.type = rnd.choice(_TYPES)
        self.num = str(rnd.randint(1, 9)) + str(rnd.randint(0, 9)) + str(rnd.randint(1, 9))
        self.let = "".join(rnd.sample("ABCDEFGHJKLMPRSTWXYZ", 2))
        self.full = f"{self.type} {self.num}{self.let}"
        self.abbr = f"{self.type} {self.num[-1]}{self.let}"
        self.spoken = f"{self.type} {_digits(self.num)} {' '.join(_NATO[c] for c in self.let)}"


def _thresholds(icao: str) -> list:
    """Label points for every runway end: [{'ref': '16L', 'lat', 'lon'}]."""
    out = []
    for ref, a, b in RUNWAYS.get(icao, []):
        r1, r2 = ref.split("/")
        brg = math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0])) % 360
        a_is_r1 = abs(((int(r1[:2]) * 10 - brg) + 180) % 360 - 180) < 90
        out.append({"ref": r1, "lat": (a if a_is_r1 else b)[0], "lon": (a if a_is_r1 else b)[1]})
        out.append({"ref": r2, "lat": (b if a_is_r1 else a)[0], "lon": (b if a_is_r1 else a)[1]})
    return out


def _other_parallel(rwy: str) -> str:
    if rwy[-1] == "L":
        return rwy[:-1] + "R"
    if rwy[-1] == "R":
        return rwy[:-1] + "L"
    if rwy[-1] == "C":
        return rwy[:-1] + "L"
    return f"{(int(rwy) + 18 - 1) % 36 + 1:02d}"  # reciprocal


def _runway_frame(icao: str, rwy: str):
    """Threshold of `rwy`, unit vector along the landing direction (east, north) and length in metres."""
    th = {t["ref"]: t for t in _thresholds(icao)}
    a = th[rwy]
    num = int(rwy[:2])
    opp = f"{(num + 18 - 1) % 36 + 1:02d}" + {"L": "R", "R": "L", "C": "C"}.get(rwy[2:], "")
    b = th[opp]
    k = math.cos(math.radians(a["lat"]))
    de, dn = (b["lon"] - a["lon"]) * 111320 * k, (b["lat"] - a["lat"]) * 111320
    L = math.hypot(de, dn)
    return a, (de / L, dn / L), L, k


def _pattern(icao: str, ap: dict) -> dict:
    """Traffic pattern built in the runway frame (x along the landing direction, y towards the pattern side)."""
    T, (ue, un), L, k = _runway_frame(icao, ap["runway"])
    s = -1 if ap.get("pattern", "left") == "left" else 1  # right of the landing direction = +1
    ve, vn = un * s, -ue * s                              # unit vector towards the pattern side
    d = AP[icao]["pattern_m"]

    def P(x, y, label=""):
        e, n = ue * x + ve * y, un * x + vn * y
        return {"lat": T["lat"] + n / 111320, "lon": T["lon"] + e / (111320 * k), "label": label}

    far = [P(L / 2 + 2600, d + 2600), P(L / 2 + 1800, d + 1800)]
    entry = [P(L / 2 + 900, d + 900), P(L / 2, d, "Midfield")]
    down = [P(0, d), P(-1100, d), P(-1550, d * 0.85)]
    base = [P(-1800, d * 0.5), P(-1700, d * 0.12), P(-1400, 0)]
    final = [P(-700, 0), P(0, 0), P(350, 0, "Toma")]
    roll = [P(L * 0.55, 0), P(L * 0.55 + 90, -s * 70), P(L * 0.55 + 140, -s * 180, "Salida")]
    climb = [P(L, 0), P(L + 1600, 0)]
    return {"far": far, "entry": entry, "down": down, "base": base, "final": final, "roll": roll, "climb": climb,
            "turn_vec": (ue, un, ve, vn), "P": P, "L": L, "d": d}


def _pts(route) -> list:
    return [[round(p["lat"], 6), round(p["lon"], 6)] for p in route]


def _extend(route, factor=1.6) -> list:
    a, b = route[-2], route[-1]
    return route + [{"lat": b["lat"] + (b["lat"] - a["lat"]) * factor, "lon": b["lon"] + (b["lon"] - a["lon"]) * factor}]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# ---------------------------------------------------------------------------
# Templates. Each returns: station, facility, elements (ATC, display), readback
# elements, specific mistakes [(readback elements, kind, title, reason)], route.
# ---------------------------------------------------------------------------
def _t_taxi_out(ap, a, rnd):
    rwy = ap["runway"]
    els = [f"runway {rwy}"] + a["taxi"]
    bad = []
    if a["taxi_key"]:
        bad.append(([e for e in els if e != a["taxi_key"]], "missing",
                    f"Faltó \"{a['taxi_key']}\"",
                    "Las instrucciones de cruzar o mantenerse antes de una pista siempre se leen de vuelta."))
    old, new = a["taxi_bad"]
    bad.append(([e.replace(old, new) for e in els], "wrong_value", "Ruta de rodaje equivocada",
                f"La torre dijo {old}, no {new}."))
    bad.append(([e.replace(rwy, _other_parallel(rwy)) if e.startswith("runway") else e for e in els], "wrong_value",
                "Pista equivocada", f"La pista de salida es la {rwy}."))
    return dict(station="Ground", facility="ground", els=els, rb=els, bad=bad,
                route=a["ground"][: a["hold"] + 1], ac=(0, 1), focus="ground", hl=rwy,
                ok="Pista, ruta y matrícula completa.")


def _t_lineup(ap, a, rnd):
    rwy = ap["runway"]
    els = [f"runway {rwy}", "line up and wait"]
    bad = [(["line up and wait"], "missing", "Faltó la pista",
            "Toda autorización para entrar a una pista se lee de vuelta con el número de pista."),
           ([f"runway {_other_parallel(rwy)}", "line up and wait"], "wrong_value", "Pista equivocada",
            f"La torre dijo {rwy}.")]
    h = a["hold"]
    return dict(station="Tower", facility="tower", els=els, rb=els, bad=bad,
                route=a["ground"][max(0, h - 2): h + 2], ac=(0.5, 1), focus="ground", hl=rwy,
                ok="Pista, instrucción y matrícula completa.")


def _t_takeoff(ap, a, rnd):
    rwy = ap["runway"]
    extra = rnd.choice([[], ["fly runway heading"]])
    els = [f"runway {rwy}"] + extra + ["cleared for takeoff"]
    bad = [([e for e in els if not e.startswith("runway")], "missing", "Faltó la pista",
            "La autorización de despegue siempre se lee con la pista."),
           ([f"runway {_other_parallel(rwy)}"] + extra + ["cleared for takeoff"], "wrong_value", "Pista equivocada",
            f"La torre dijo {rwy}: despegar por la otra pista es una incursión.")]
    if extra:
        bad.append(([f"runway {rwy}", "cleared for takeoff"], "missing", "Faltó el rumbo",
                    "\"Fly runway heading\" es una instrucción: también se lee de vuelta."))
    h = a["hold"]
    return dict(station="Tower", facility="tower", els=els, rb=els, bad=bad,
                route=a["ground"][h + 1:], ac=(0, 1), focus="air", hl=rwy,
                ok="Pista, autorización y matrícula completa.")


def _t_pattern_entry(ap, a, rnd):
    rwy, side = ap["runway"], ap.get("pattern", "left")
    other = "right" if side == "left" else "left"
    els = [f"enter {side} downwind runway {rwy}", "report midfield"]
    bad = [([f"enter {other} downwind runway {rwy}", "report midfield"], "wrong_value", "Lado equivocado",
            f"La torre dijo {side} downwind: el circuito es por el otro lado."),
           ([f"enter {side} downwind runway {_other_parallel(rwy)}", "report midfield"], "wrong_value",
            "Pista equivocada", f"La torre dijo {rwy}.")]
    p = _pattern(ap["icao"], ap)
    route = p["far"][1:] + p["entry"] + p["down"] + p["base"] + p["final"]
    # the aircraft flies the 45° entry up to midfield while Tower talks; the rest of the pattern is shown ahead
    return dict(station="Tower", facility="tower", els=els, rb=els, bad=bad,
                route=route, ac=(0, 2 / (len(route) - 1)), focus="air", hl=rwy,
                mark=2, mark_label="Midfield", ok="Lado, pista, notificación y matrícula completa.")


def _t_cleared_land(ap, a, rnd):
    rwy = ap["runway"]
    els = [f"runway {rwy}", "cleared to land"]
    bad = [(["cleared to land"], "missing", "Faltó la pista",
            "La autorización de aterrizaje se lee siempre con la pista."),
           ([f"runway {_other_parallel(rwy)}", "cleared to land"], "wrong_value", "Pista equivocada",
            f"La torre dijo {rwy}.")]
    p = _pattern(ap["icao"], ap)
    return dict(station="Tower", facility="tower", els=els, rb=els, bad=bad,
                route=p["down"][1:] + p["base"] + p["final"], ac=(0.2, 1), focus="air", hl=rwy,
                ok="Pista, autorización y matrícula completa.")


def _t_go_around(ap, a, rnd):
    rwy, alt = ap["runway"], ap["pattern_alt_ft"]
    els = ["go around", "fly runway heading", f"climb and maintain {_alt_disp(alt)}"]
    rb = ["going around", "runway heading", f"climb and maintain {_alt_disp(alt)}"]
    bad = [(["going around"], "missing", "Faltaron rumbo y altitud",
            "En un motor y al aire, rumbo y altitud asignados se leen de vuelta."),
           (["going around", "runway heading", f"climb and maintain {_alt_disp(alt + 1000)}"], "wrong_value",
            "Altitud equivocada", f"La torre dijo {_alt_disp(alt)} pies.")]
    p = _pattern(ap["icao"], ap)
    return dict(station="Tower", facility="tower", els=els, rb=rb, bad=bad,
                route=p["base"][2:] + p["final"][:2] + p["climb"], ac=(0, 1), focus="air", hl=rwy,
                ok="Motor y al aire, rumbo, altitud y matrícula completa.")


def _t_exit_ground(ap, a, rnd):
    gnd = _freq_disp(ap["frequencies"]["Ground"])
    wrong = gnd[:-1] + ("9" if gnd[-1] != "9" else "7")
    turn = a["exit"]
    els = [turn, f"contact Ground {gnd}"]
    rb = [turn, f"Ground {gnd}"]
    opp = turn.replace("left", "@").replace("right", "left").replace("@", "right")
    bad = [([turn, f"Ground {wrong}"], "wrong_value", "Frecuencia equivocada", f"La frecuencia de Ground es {gnd}."),
           ([opp, f"Ground {gnd}"], "wrong_value", "Giro equivocado", f"La torre dijo \"{turn}\".")]
    p = _pattern(ap["icao"], ap)
    return dict(station="Tower", facility="tower", els=els, rb=rb, bad=bad,
                route=p["final"][1:] + p["roll"], ac=(0, 1), focus="ground", hl=ap["runway"],
                ok="Salida, frecuencia y matrícula completa.")


def _t_hold_position(ap, a, rnd):
    els = ["hold position"]
    rb = ["holding position"]
    bad = [(["roger"], "wilco", "\"Roger\" no basta",
            "Una orden de detenerse se lee de vuelta: \"holding position\".")]
    g = a["ground"]
    i = max(1, a["hold"] - 3)
    return dict(station="Ground", facility="ground", els=els, rb=rb, bad=bad,
                route=g[i - 1: i + 1], ac=(1, 1), focus="ground", hl=ap["runway"],
                ok="Confirmas que te detienes y dices tu matrícula completa.")


def _t_contact_tower(ap, a, rnd):
    twr = _freq_disp(ap["frequencies"]["Tower"])
    wrong = twr[:-1] + str((int(twr[-1]) + 5) % 10)
    els = [f"contact {ap['atc_name']} Tower {twr}"]
    rb = [f"{ap['atc_name']} Tower {twr}"]
    bad = [([f"{ap['atc_name']} Tower {wrong}"], "wrong_value", "Frecuencia equivocada", f"La frecuencia es {twr}."),
           (["switching to Tower"], "missing", "Faltó la frecuencia",
            "Lee la frecuencia de vuelta para confirmar que la copiaste bien.")]
    p = _pattern(ap["icao"], ap)
    return dict(station=f"{ap['approach_name']} Approach", facility="approach", els=els, rb=rb, bad=bad,
                route=p["far"] + p["entry"], ac=(0, 0.4), focus="air", hl=ap["runway"], ok="Frecuencia y matrícula completa.",
                own_station=True)


def _t_contact_ground(ap, a, rnd):
    gnd = _freq_disp(ap["frequencies"]["Ground"])
    wrong = gnd[:-1] + ("9" if gnd[-1] != "9" else "7")
    els = [f"contact Ground {gnd}"]
    rb = [f"Ground {gnd}"]
    bad = [([f"Ground {wrong}"], "wrong_value", "Frecuencia equivocada", f"La frecuencia de Ground es {gnd}.")]
    station = "Clearance" if "Clearance" in ap["frequencies"] else "Tower"
    return dict(station=station, facility="ground" if station == "Clearance" else "tower", els=els, rb=rb, bad=bad,
                route=a["ground"][0:2], ac=(0, 0), focus="ground", hl=ap["runway"], ok="Frecuencia y matrícula completa.")


def _squawk(rnd):
    while True:
        s = "".join(str(rnd.randint(0, 7)) for _ in range(4))
        if s not in ("1200", "7500", "7600", "7700") and len(set(s)) >= 3 and s[0] != "0":
            return s


def _t_squawk(ap, a, rnd):
    sq = _squawk(rnd)
    swap = sq[0] + sq[2] + sq[1] + sq[3]
    els = [f"squawk {sq}"]
    bad = [([f"squawk {swap}"], "wrong_value", "Código equivocado", f"El código es {sq}: cambiaste el orden de los dígitos.")]
    p = _pattern(ap["icao"], ap)
    return dict(station=f"{ap['approach_name']} Approach", facility="approach", els=els, rb=els, bad=bad,
                route=p["far"] + p["entry"][:1], ac=(0, 0.5), focus="air", hl=ap["runway"], ok="Código y matrícula completa.",
                own_station=True)


def _t_squawk_alt(ap, a, rnd):
    sq, alt = _squawk(rnd), ap["pattern_alt_ft"] + 700
    els = [f"squawk {sq}", f"maintain VFR at or below {_alt_disp(alt)}"]
    bad = [([f"squawk {sq}"], "missing", "Faltó la altitud",
            "Las restricciones de altitud siempre se leen de vuelta."),
           ([f"squawk {sq}", f"maintain VFR at or below {_alt_disp(alt + 1000)}"], "wrong_value", "Altitud equivocada",
            f"La restricción es {_alt_disp(alt)} pies.")]
    p = _pattern(ap["icao"], ap)
    return dict(station=f"{ap['approach_name']} Approach", facility="approach", els=els, rb=els, bad=bad,
                route=p["far"] + p["entry"][:1], ac=(0, 0.5), focus="air", hl=ap["runway"], ok="Código, altitud y matrícula completa.",
                own_station=True)


def _t_altimeter(ap, a, rnd):
    import re
    m = re.search(r"altimeter (\d{2})\.(\d{2})", ap["weather"])
    alt = f"{m.group(1)}.{m.group(2)}"
    wrong = f"{m.group(1)}.{m.group(2)[::-1]}" if m.group(2)[0] != m.group(2)[1] else f"{m.group(1)}.92"
    els = [f"altimeter {alt}"]
    bad = [([f"altimeter {wrong}"], "wrong_value", "Altímetro equivocado", f"El reglaje es {alt}.")]
    return dict(station="Ground", facility="ground", els=els, rb=els, bad=bad,
                route=a["ground"][0:2], ac=(0, 0), focus="ground", hl=ap["runway"], ok="Reglaje y matrícula completa.")


def _t_vfr_clearance(ap, a, rnd):
    f = ap["frequencies"]
    dep = _freq_disp(f.get("Departure", f["Approach"]))
    alt = 2500 if ap["class"] == "C" else 3000
    sq = _squawk(rnd)
    els = [f"maintain VFR at or below {_alt_disp(alt)}", f"departure frequency {dep}", f"squawk {sq}"]
    rb = [f"at or below {_alt_disp(alt)}", f"departure {dep}", f"squawk {sq}"]
    bad = [([f"at or below {_alt_disp(alt)}", f"departure {dep}"], "missing", "Faltó el código",
            "En una autorización se lee todo: altitud, frecuencia y código."),
           ([f"at or below {_alt_disp(alt + 1000)}", f"departure {dep}", f"squawk {sq}"], "wrong_value",
            "Altitud equivocada", f"La restricción es {_alt_disp(alt)} pies.")]
    return dict(station="Clearance", facility="ground", els=els, rb=rb, bad=bad,
                route=a["ground"][0:2], ac=(0, 0), focus="ground", hl=ap["runway"],
                ok="Altitud, frecuencia, código y matrícula completa.")


def _t_dep_heading(ap, a, rnd):
    hdg = a["dep_hdg"]
    turn = f"{(int(hdg) + rnd.choice([30, -30])) % 360 or 360:03d}"
    alt = ap["pattern_alt_ft"] + 700
    els = [f"fly heading {turn}", f"maintain VFR at or below {_alt_disp(alt)}"]
    rb = [f"heading {turn}", f"at or below {_alt_disp(alt)}"]
    bad = [([f"heading {turn}"], "missing", "Faltó la altitud", "Rumbo y altitud se leen siempre los dos."),
           ([f"heading {turn[::-1] if turn[::-1] != turn else '090'}", f"at or below {_alt_disp(alt)}"], "wrong_value",
            "Rumbo equivocado", f"El rumbo asignado es {turn}.")]
    h = a["hold"]
    return dict(station="Tower", facility="tower", els=els, rb=rb, bad=bad,
                route=a["ground"][h + 1:], ac=(0.3, 1), focus="air", hl=ap["runway"],
                ok="Rumbo, altitud y matrícula completa.")


def _t_contact_departure(ap, a, rnd):
    f = ap["frequencies"]
    dep = _freq_disp(f.get("Departure", f["Approach"]))
    name = f"{ap['approach_name']} Departure"
    wrong = dep[:-1] + str((int(dep[-1]) + 3) % 10)
    els = [f"contact {name} {dep}"]
    rb = [f"{name} {dep}"]
    bad = [([f"{name} {wrong}"], "wrong_value", "Frecuencia equivocada", f"La frecuencia es {dep}."),
           (["switching"], "missing", "Faltó la frecuencia", "Lee la frecuencia de vuelta para confirmarla.")]
    h = a["hold"]
    return dict(station="Tower", facility="tower", els=els, rb=rb, bad=bad,
                route=a["ground"][h + 1:], ac=(0.5, 1), focus="air", hl=ap["runway"], ok="Frecuencia y matrícula completa.")


def _t_traffic_turn(ap, a, rnd):
    side = rnd.choice(["right", "left"])
    other = "left" if side == "right" else "right"
    hdg = f"{rnd.choice([3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33]) * 10:03d}"
    els = ["traffic alert", f"turn {side} immediately heading {hdg}"]
    rb = [f"{side} heading {hdg}"]
    bad = [([f"{other} heading {hdg}"], "wrong_value", "Giro al lado contrario",
            f"La torre dijo {side}: girar al otro lado te acerca al tráfico."),
           ([f"heading {hdg}"], "missing", "Faltó la dirección del giro",
            "En una alerta di siempre hacia dónde giras.")]
    p = _pattern(ap["icao"], ap)
    a0, a1 = p["entry"][1], p["down"][0]   # flying downwind
    he, hn = (a1["lon"] - a0["lon"]) * math.cos(math.radians(a0["lat"])), a1["lat"] - a0["lat"]
    m = math.hypot(he, hn)
    he, hn = he / m, hn / m
    re_, rn = (hn, -he) if side == "right" else (-hn, he)
    k = math.cos(math.radians(a0["lat"]))
    def off(pt, fe, fn, metres):
        return {"lat": pt["lat"] + fn * metres / 111320, "lon": pt["lon"] + fe * metres / (111320 * k)}
    mid = off(a0, he, hn, 500)
    turn = [off(mid, (he + re_) / 1.414, (hn + rn) / 1.414, 350), off(off(mid, he, hn, 350), re_, rn, 900)]
    return dict(station="Tower", facility="tower", els=els, rb=rb, bad=bad,
                route=p["entry"] + [mid] + turn, ac=(0.25, 1), focus="air", hl=ap["runway"],
                ok="Dirección, rumbo y matrícula completa.")


TEMPLATES = {k[3:]: v for k, v in globals().items() if k.startswith("_t_")}


def _card(t: str, icao: str, rnd: random.Random) -> dict:
    ap, a = D.AIRPORTS[icao], AP[icao]
    spec = TEMPLATES[t](ap, a, rnd)
    cs = Callsign(rnd)
    station = spec["station"] if spec.get("own_station") else f"{ap['atc_name']} {spec['station']}"
    body = ", ".join(spec["els"])
    atc_text = f"{cs.full}, {station}, {body}."
    atc_spoken = f"{cs.spoken}, {_say(station)}, {_say(body)}."

    def rb_text(els, callsign):
        return _cap(", ".join(els)) + (f", {callsign}." if callsign else ".")

    correct = {"text": rb_text(spec["rb"], cs.full), "correct": True, "kind": "ok",
               "title": "¡Correcto!", "reason": "Correcta: " + spec["ok"].lower()}
    pool = [{"text": rb_text(els, cs.full), "correct": False, "kind": k, "title": ti, "reason": r}
            for els, k, ti, r in spec["bad"]]
    generic = [
        {"text": rb_text(spec["rb"], cs.abbr), "correct": False, "kind": "abbrev", "title": "Matrícula mal abreviada",
         "reason": "Solo abrevias la matrícula después de que el controlador lo haga."},
        {"text": f"Wilco, {cs.full}.", "correct": False, "kind": "wilco", "title": "\"Wilco\" no es un readback",
         "reason": "Hay que repetir los datos de la instrucción, no solo decir que cumplirás."},
        {"text": rb_text(spec["rb"], None), "correct": False, "kind": "no_callsign", "title": "Faltó tu matrícula",
         "reason": "Termina siempre el readback con tu matrícula, para que el controlador sepa quién respondió."},
    ]
    rnd.shuffle(generic)
    seen = {correct["text"]}
    wrong = []
    for o in pool[:2] + generic + pool[2:]:
        if o["text"] not in seen and len(wrong) < 3:
            seen.add(o["text"])
            wrong.append(o)
    options = [correct] + wrong
    rnd.shuffle(options)

    freq_key = {"ground": "Ground", "tower": "Tower", "approach": "Approach"}[spec["facility"]]
    if spec["station"] == "Clearance":
        freq_key = "Clearance"
    if spec["station"].endswith("Departure"):
        freq_key = "Departure"
    freq = _freq_disp(ap["frequencies"].get(freq_key) or ap["frequencies"].get("Tower", ""))
    label = {"Ground": "GROUND", "Tower": "TORRE", "Approach": "APROXIMACIÓN", "Clearance": "AUTORIZACIONES",
             "Departure": "SALIDAS"}[freq_key]

    route = spec["route"]
    rb = _CHARTS.get(icao, {}).get("rb")
    return {
        "id": uuid.uuid4().hex[:10],
        "template": t,
        "airport": {"icao": icao, "name": ap["name"]},
        "facility": spec["facility"],
        "freq_label": f"{label} · {freq}",
        "callsign": cs.full,
        "atc_text": atc_text,
        "atc_spoken": atc_spoken,
        "options": options,
        "map": {
            "chart": f"{icao.lower()}_rb" if rb else None,
            "bounds": rb,
            "path": _pts(route),
            # aircraft animation while the controller talks: from/to as fractional point indices
            "ac": [round(f * (len(route) - 1), 3) for f in spec["ac"]],
            "focus": spec["focus"],
            "runway": spec["hl"],
            "thresholds": _thresholds(icao),
            "mark": ({"index": spec["mark"], "label": spec["mark_label"]} if "mark" in spec else None),
        },
    }


def build_quiz(category: str, n: int = 8, seed=None) -> list:
    rnd = random.Random(seed)
    kinds = BY_CATEGORY.get((category or "").upper(), ALL)
    airports = list(AP)
    order = kinds[:]
    rnd.shuffle(order)
    cards, last_ap = [], None
    i = 0
    while len(cards) < n and i < n * 4:
        t = order[i % len(order)]
        i += 1
        choices = [x for x in airports if x != last_ap]
        if t == "vfr_clearance":
            choices = [x for x in choices if D.AIRPORTS[x]["class"] in ("B", "C")] or ["KCMH"]
        icao = rnd.choice(choices)
        cards.append(_card(t, icao, rnd))
        last_ap = icao
    return cards
