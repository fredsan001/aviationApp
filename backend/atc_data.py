"""ATC Trainer airports + scenarios (KVNY, KOSU, KVTA, KCMH Class C, KCVG Class B).

Frequencies are the real published FAA frequencies (Chart Supplement / airnav,
cycle 2612).  Ground routes are read off the geo-referenced FAA airport diagrams
(or aerial imagery for KVTA, which has no FAA diagram).  Training use only.
"""
import json
import math
import os
import re
from typing import Optional

CHART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atc_charts")
with open(os.path.join(CHART_DIR, "charts.json")) as _f:
    _TILE_CHARTS = json.load(_f)

# Geo-referenced FAA airport diagrams
KVNY_AD_BOUNDS = {"north": 34.224735, "south": 34.190048, "west": -118.503895, "east": -118.476660}
KVNY_APP_BOUNDS = {"north": 34.330, "south": 34.090, "west": -118.700, "east": -118.280}  # approx only
# KOSU AD: fitted to the 40°05'N / 83°05'W / 83°04'W graticule printed on the diagram
KOSU_AD_BOUNDS = {"north": 40.095558, "south": 40.063779, "west": -83.086991, "east": -83.059899}
# KCMH AD (rendered turned 90 deg so north is up): fitted to its 40°00'/39°59'N and 82°52'/82°53'/82°54'W graticule
KCMH_AD_BOUNDS = {"north": 40.010642, "south": 39.979894, "west": -82.920773, "east": -82.859440}
# KCVG AD: fitted to its 39°03'/39°02'N and 84°41'/84°40'/84°39'W graticule
KCVG_AD_BOUNDS = {"north": 39.083000, "south": 39.013770, "west": -84.699200, "east": -84.640850}


_W = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "niner", "L": "left", "R": "right", "C": "center"}


def rwy_words(r: str) -> str:
    return " ".join(_W.get(c, c) for c in r)


def freq_words(f: str) -> str:
    """'128.700' -> 'one two eight point seven'"""
    f = f.rstrip("0").rstrip(".") if "." in f else f
    return " ".join("point" if c == "." else _W.get(c, c) for c in f)


def wind_words(ap: dict) -> str:
    """Spoken wind taken from the airport weather, so traffic calls never contradict the ATIS."""
    m = re.search(r"Wind (\d{3}) at (\d+)", ap.get("weather", ""))
    if not m:
        return "calm"
    return f"{' '.join(_W[c] for c in m.group(1))} at {' '.join(_W[c] for c in m.group(2))}"


def _pt(lat, lon, alt, hdg, spd, label=""):
    return {"lat": round(lat, 6), "lon": round(lon, 6), "alt_ft": alt, "hdg": hdg, "spd_kt": spd, "label": label}


# ---- helpers to convert pixel positions on our reference crops to lat/lon ----
def _kvny(x, y):  # 900px-wide crop of kvny_ad: lon -118.4985..-118.4880, lat 34.2200..34.2140
    return 34.2200 - y / 619 * 0.006, -118.4985 + x / 900 * 0.0105


def _kosu(x, y):  # 1000px-wide crop of kosu_ad (rows 30%..68%)
    return 40.086027 - y * 2.0724e-5, -83.086991 + x * 2.7092e-5


_SAT = _TILE_CHARTS["KVTA"]["sat"]


def _kvta(x, y):  # 1100x700 downscale of kvta_sat.jpg
    return (_SAT["north"] - y / 700 * (_SAT["north"] - _SAT["south"]),
            _SAT["west"] + x / 1100 * (_SAT["east"] - _SAT["west"]))


def _g(fn, x, y, alt, hdg, spd, label=""):
    lat, lon = fn(x, y)
    return _pt(lat, lon, alt, hdg, spd, label)


# ---------------------------------------------------------------------------
# Airports
# ---------------------------------------------------------------------------
def _charts(icao, extra):
    k = icao.lower()
    t = _TILE_CHARTS[icao]
    layers = [
        {"name": f"{k}_sec_wide", "file": f"{k}_sec_wide.jpg", "kind": "sectional", "label": "Seccional", "bounds": t["sec_wide"], "min_zoom": 8, "max_zoom": 10.5},
        {"name": f"{k}_sec_detail", "file": f"{k}_sec_detail.jpg", "kind": "sectional", "label": "Seccional (detalle)", "bounds": t["sec_detail"], "min_zoom": 10.5, "max_zoom": 99},
    ]
    if "tac" in t:
        layers.append({"name": f"{k}_tac", "file": f"{k}_tac.jpg", "kind": "tac", "label": "Carta de área terminal (TAC)", "bounds": t["tac"], "min_zoom": 11.5, "max_zoom": 99})
    if "sat" in t:
        layers.append({"name": f"{k}_sat", "file": f"{k}_sat.jpg", "kind": "aerial", "label": "Vista aérea (KVTA no tiene diagrama FAA)" if icao == "KVTA" else "Vista aérea", "bounds": t["sat"], "min_zoom": 14, "max_zoom": 99})
    return layers + extra


AIRPORTS = {
    "KVNY": {
        "icao": "KVNY", "name": "Van Nuys", "atc_name": "Van Nuys", "city": "Los Ángeles, CA",
        "class": "D", "towered": True, "runway": "16L", "pattern_alt_ft": 1800, "field_elev_ft": 802,
        "approach_name": "SoCal", "atis_letter": "Bravo", "atis_time": "one eight five three zulu",
        "weather": "Wind 160 at 7, visibility 10, few clouds 4000, temperature 22, dew point 11, altimeter 29.95",
        "wx_spoken": "Wind one six zero at seven. Visibility one zero. Few clouds at four thousand. Temperature two two, dew point one one. Altimeter two niner niner five",
        "frequencies": {"ATIS": "118.450", "Ground": "121.700", "Tower": "119.300", "Approach": "134.200"},
        "center": {"lat": 34.2098, "lon": -118.4898},
        # visual reporting points the inbound traffic may mention (by the compass sector it comes from)
        "landmarks": {"north": "the Van Norman reservoir", "northeast": "Hansen Dam", "southeast": "Universal Studios",
                      "south": "the Sepulveda Pass", "west": "Chatsworth Reservoir"},
        "runways": [],
        "charts": _charts("KVNY", [
            {"name": "kvny_ad", "file": "kvny_ad.png", "kind": "airport_diagram", "label": "Diagrama de aeropuerto FAA", "bounds": KVNY_AD_BOUNDS, "min_zoom": 14, "max_zoom": 99},
            {"name": "kvny_ils16r", "file": "kvny_ils16r.png", "kind": "approach", "label": "Aproximación FAA ILS 16R", "bounds": KVNY_APP_BOUNDS, "approx": True},
        ]),
    },
    "KOSU": {
        "icao": "KOSU", "name": "Ohio State University", "atc_name": "State", "city": "Columbus, OH",
        "class": "D", "towered": True, "runway": "27L", "pattern_alt_ft": 1900, "field_elev_ft": 906,
        "approach_name": "Columbus", "atis_letter": "Delta", "atis_time": "one five five three zulu",
        "weather": "Wind 270 at 8, visibility 10, scattered 4500, temperature 14, dew point 6, altimeter 30.02",
        "wx_spoken": "Wind two seven zero at eight. Visibility one zero. Four thousand five hundred scattered. Temperature one four, dew point six. Altimeter three zero zero two",
        "frequencies": {"ATIS": "121.350", "Ground": "121.700", "Tower": "118.800", "Approach": "125.950"},
        "center": {"lat": 40.0795, "lon": -83.0732},
        "landmarks": {"north": "Powell", "northeast": "Westerville", "east": "Easton", "southeast": "the Ohio Stadium",
                      "south": "Upper Arlington", "southwest": "Hilliard", "west": "Plain City", "northwest": "Dublin"},
        "runways": [],
        "charts": _charts("KOSU", [
            {"name": "kosu_ad", "file": "kosu_ad.png", "kind": "airport_diagram", "label": "Diagrama de aeropuerto FAA", "bounds": KOSU_AD_BOUNDS, "min_zoom": 14, "max_zoom": 99, "approx": True},
            {"name": "kosu_rnav27l", "file": "kosu_rnav27l.png", "kind": "approach", "label": "Aproximación FAA RNAV (GPS) 27L"},
        ]),
    },
    "KVTA": {
        "icao": "KVTA", "name": "Newark-Heath (Licking County Rgnl)", "atc_name": "Licking County", "city": "Newark / Heath, OH",
        "class": "G/E", "towered": False, "runway": "27", "pattern_alt_ft": 1900, "field_elev_ft": 884,
        "approach_name": "Columbus", "atis_letter": "", "atis_time": "one six five five zulu",
        "weather": "Wind 270 at 6, visibility 10, sky clear, temperature 15, dew point 5, altimeter 30.01",
        "wx_spoken": "Wind two seven zero at six. Visibility one zero. Sky clear. Temperature one five, dew point five. Altimeter three zero zero one",
        "frequencies": {"ASOS": "121.125", "CTAF": "122.700", "Approach": "125.950"},
        "center": {"lat": 40.0247, "lon": -82.4618},
        "landmarks": {"northeast": "Newark", "southeast": "the Dawes Arboretum", "south": "Buckeye Lake", "west": "Pataskala",
                      "northwest": "Granville"},
        "runways": [],
        "charts": _charts("KVTA", [
            {"name": "kvta_rnav27", "file": "kvta_rnav27.png", "kind": "approach", "label": "Aproximación FAA RNAV (GPS) 27"},
        ]),
    },
    "KCMH": {
        "icao": "KCMH", "name": "John Glenn Columbus Intl", "atc_name": "Columbus", "city": "Columbus, OH",
        "class": "C", "towered": True, "runway": "28L", "pattern_alt_ft": 1800, "field_elev_ft": 815,
        "approach_name": "Columbus", "atis_letter": "Echo", "atis_time": "one seven five two zulu",
        "weather": "Wind 280 at 9, visibility 10, few clouds 5000, temperature 12, dew point 4, altimeter 30.08",
        "wx_spoken": "Wind two eight zero at niner. Visibility one zero. Few clouds at five thousand. Temperature one two, dew point four. Altimeter three zero zero eight",
        "atis_extra": "Readback of all runway hold short instructions required. VFR departures contact clearance delivery on one two six point three",
        "frequencies": {"ATIS": "124.600", "Clearance": "126.300", "Ground": "121.900", "Tower": "132.700", "Approach": "118.200"},
        "center": {"lat": 39.9980, "lon": -82.8919},
        "landmarks": {"north": "Westerville", "northeast": "New Albany", "east": "Blacklick", "southeast": "Reynoldsburg",
                      "south": "Groveport", "southwest": "downtown Columbus", "west": "the Ohio State campus"},
        "runways": [],
        # pattern / taxi words used by the scenarios and the simulated traffic
        "pattern": "left", "taxi_via": "Alpha, Alpha one", "in_via": "Romeo four", "lane": "Alpha",
        "exit_twy": "Alpha three", "exit_turn": "left", "hold_at": "Alpha one", "dep_dir": "west",
        "vfr_alt": "two thousand five hundred", "ramp_en": "general aviation ramp",
        "charts": _charts("KCMH", [
            {"name": "kcmh_ad", "file": "kcmh_ad.png", "kind": "airport_diagram", "label": "Diagrama de aeropuerto FAA", "bounds": KCMH_AD_BOUNDS, "min_zoom": 14, "max_zoom": 99, "approx": True},
            {"name": "kcmh_ils28l", "file": "kcmh_ils28l.png", "kind": "approach", "label": "Aproximación FAA ILS 28L"},
        ]),
    },
    "KCVG": {
        "icao": "KCVG", "name": "Cincinnati/Northern Kentucky Intl", "atc_name": "Cincinnati", "city": "Covington, KY",
        "class": "B", "towered": True, "runway": "36C", "pattern_alt_ft": 1900, "field_elev_ft": 896,
        "approach_name": "Cincinnati", "atis_letter": "Golf", "atis_time": "one four five two zulu",
        "weather": "Wind 360 at 8, visibility 10, scattered 6000, temperature 10, dew point 2, altimeter 30.12",
        "wx_spoken": "Wind three six zero at eight. Visibility one zero. Six thousand scattered. Temperature one zero, dew point two. Altimeter three zero one two",
        "atis_extra": "Readback of all runway hold short instructions required. VFR departures contact clearance delivery on one two zero point four",
        # Arrival ATIS 134.375 (departure ATIS 135.3 is set on the departure scenario); departure 128.7 = sector 181-360
        "frequencies": {"ATIS": "134.375", "Clearance": "120.400", "Ground": "121.700", "Tower": "118.300", "Approach": "119.700", "Departure": "128.700"},
        "center": {"lat": 39.0488, "lon": -84.6678},
        "landmarks": {"north": "the Ohio River", "northeast": "downtown Cincinnati", "east": "Covington", "southeast": "Florence",
                      "south": "Union", "southwest": "Burlington", "west": "Lawrenceburg", "northwest": "North Bend"},
        "runways": [],
        "pattern": "right", "taxi_via": "Mike, Delta", "in_via": "Mike", "lane": "Mike",
        "exit_twy": "Mike", "exit_turn": "right", "hold_at": "Delta", "dep_dir": "north",
        "vfr_alt": "three thousand", "ramp_en": "south ramp",
        "charts": _charts("KCVG", [
            {"name": "kcvg_ad", "file": "kcvg_ad.png", "kind": "airport_diagram", "label": "Diagrama de aeropuerto FAA", "bounds": KCVG_AD_BOUNDS, "min_zoom": 14, "max_zoom": 99, "approx": True},
            {"name": "kcvg_ils36c", "file": "kcvg_ils36c.png", "kind": "approach", "label": "Aproximación FAA ILS 36C"},
        ]),
    },
}

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
VNY_GROUND_ROUTE = [
    _g(_kvny, 180, 333, 802, 90, 0, "Rampa"),
    _g(_kvny, 500, 338, 802, 90, 10, "Rodaje por A3"),
    _g(_kvny, 540, 300, 802, 0, 10, "Calle de rodaje Alpha"),
    _g(_kvny, 540, 140, 802, 0, 10, "Alpha norte"),
    _g(_kvny, 575, 118, 802, 90, 8, "Rodaje por Charlie (cruce 16R)"),
    _g(_kvny, 700, 118, 802, 90, 0, "Punto de espera 16L"),
    _g(_kvny, 748, 128, 802, 164, 0, "Alineado 16L"),
    _pt(34.213323, -118.489272, 802, 164, 55, "Carrera de despegue"),
    _pt(34.208281, -118.489017, 950, 164, 70, "Rotación"),
    _pt(34.196000, -118.488500, 1600, 164, 85, "Ascenso inicial"),
]
VNY_ARRIVAL_ROUTE = [
    _pt(34.2150, -118.3000, 2500, 270, 110, "10 mi Este"),
    _pt(34.2150, -118.4300, 1800, 270, 100, "Entrada circuito"),
    _pt(34.2080, -118.4820, 1800, 340, 95, "Viento en cola izq"),
    _pt(34.2320, -118.4810, 1600, 340, 90, "Mitad viento en cola"),
    _pt(34.2360, -118.4900, 1300, 250, 85, "Base"),
    _pt(34.2286, -118.4954, 1000, 160, 75, "Final 16L"),
    _pt(34.2140, -118.4930, 802, 160, 65, "Toma 16L"),
]
VNY_TRAFFIC = [{"id": "traffic1", "label": "Tráfico (Cessna)", "path": [
    {"lat": 34.2000, "lon": -118.5200}, {"lat": 34.2150, "lon": -118.5000},
    {"lat": 34.2300, "lon": -118.4850}, {"lat": 34.2450, "lon": -118.4700}]}]

OSU_GROUND_ROUTE = [
    _g(_kosu, 400, 520, 906, 0, 0, "Rampa FBO"),
    _g(_kosu, 420, 484, 906, 20, 10, "Calle de rodaje Alpha"),
    _g(_kosu, 650, 472, 906, 87, 12, "Alpha este"),
    _g(_kosu, 790, 466, 906, 87, 12, "Alpha"),
    _g(_kosu, 842, 438, 906, 45, 8, "Alpha final"),
    _g(_kosu, 850, 420, 906, 0, 0, "Punto de espera 27L"),
    _g(_kosu, 860, 398, 906, 267, 0, "Alineado 27L"),
    _g(_kosu, 600, 409, 906, 267, 55, "Carrera de despegue"),
    _g(_kosu, 420, 417, 1050, 267, 70, "Rotación"),
    _g(_kosu, -300, 448, 1700, 267, 85, "Ascenso inicial"),
]
OSU_ARRIVAL_ROUTE = [
    _pt(39.9800, -83.2000, 2500, 45, 110, "10 mi Suroeste"),
    _pt(40.0500, -83.1050, 1900, 45, 100, "Entrada 45° al circuito"),
    _pt(40.0620, -83.0900, 1900, 90, 95, "Viento en cola izq 27L"),
    _pt(40.0620, -83.0720, 1900, 90, 90, "Mitad viento en cola"),
    _pt(40.0620, -83.0450, 1600, 0, 85, "Base"),
    _pt(40.0779, -83.0450, 1300, 270, 75, "Final 27L"),
    _pt(40.0778, -83.0634, 906, 270, 65, "Toma 27L"),
]

VTA_PATTERN_ROUTE = [
    _g(_kvta, 480, 392, 884, 0, 0, "Rampa"),
    _g(_kvta, 505, 378, 884, 60, 10, "Calle de rodaje paralela"),
    _g(_kvta, 700, 368, 884, 87, 12, "Rodaje al este"),
    _g(_kvta, 835, 358, 884, 87, 10, "Rodaje"),
    _g(_kvta, 850, 342, 884, 0, 0, "Punto de espera 27"),
    _pt(40.02495, -82.45400, 884, 267, 0, "Alineado 27"),
    _pt(40.02465, -82.46200, 884, 267, 55, "Carrera de despegue"),
    _pt(40.02445, -82.46700, 950, 267, 65, "Despegue"),
    _pt(40.02400, -82.48000, 1400, 267, 75, "Ascenso inicial"),
    _pt(40.02380, -82.48700, 1600, 180, 80, "Viento cruzado"),
    _pt(40.01000, -82.48700, 1900, 90, 90, "Viento en cola"),
    _pt(40.01000, -82.46200, 1900, 90, 90, "Mitad viento en cola"),
    _pt(40.01000, -82.44200, 1600, 0, 85, "Base"),
    _pt(40.02500, -82.44200, 1300, 270, 75, "Final 27"),
    _pt(40.02497, -82.45350, 884, 267, 60, "Toma 27"),
    _pt(40.02470, -82.46100, 884, 267, 15, "Carrera de aterrizaje"),
    _g(_kvta, 510, 355, 884, 180, 8, "Pista libre"),
    _g(_kvta, 505, 378, 884, 180, 8, "Rodaje a rampa"),
    _g(_kvta, 480, 392, 884, 200, 0, "Rampa"),
]

# KCMH 28L / KCVG 36C: ground routes follow the OpenStreetMap taxiway centrelines (checked against the FAA
# airport diagrams); the arrival pattern is built in the runway frame (left traffic south of 28L, right traffic east of 36C)
CMH_GROUND_ROUTE = [
    _pt(39.990780, -82.893450, 815, 91, 0, "Rampa de aviación general (FBO)"),
    _pt(39.990751, -82.892313, 815, 6, 14, "Calle de rodaje R4"),
    _pt(39.991326, -82.892226, 815, 40, 14, ""),
    _pt(39.991505, -82.892024, 815, 71, 14, ""),
    _pt(39.991571, -82.891767, 815, 94, 14, "Calle de rodaje Alpha"),
    _pt(39.990901, -82.879959, 815, 104, 14, ""),
    _pt(39.990786, -82.879380, 815, 113, 14, ""),
    _pt(39.990206, -82.877665, 815, 94, 14, "Alpha este"),
    _pt(39.989990, -82.873941, 815, 72, 14, ""),
    _pt(39.990053, -82.873683, 815, 39, 14, ""),
    _pt(39.990236, -82.873485, 815, 6, 14, "Alpha One"),
    _pt(39.990930, -82.873388, 815, 6, 0, "Punto de espera 28L"),
    _pt(39.991645, -82.873492, 815, 274, 0, "Alineado 28L"),
    _pt(39.991912, -82.878463, 815, 274, 55, "Carrera de despegue"),
    _pt(39.992225, -82.884311, 950, 274, 70, "Rotación"),
    _pt(39.993259, -82.903611, 1500, 274, 85, "Ascenso inicial"),
]
CMH_HOLD_IDX = 11
CMH_ARRIVAL_ROUTE = [
    _pt(39.811750, -83.124221, 3500, 45, 110, "15 mi Suroeste"),
    _pt(39.970563, -82.916994, 2300, 45, 100, "Entrada 45° al viento en cola"),
    _pt(39.979731, -82.903228, 1800, 94, 95, "Viento en cola izq 28L"),
    _pt(39.979152, -82.892427, 1800, 94, 90, "Mitad viento en cola"),
    _pt(39.977248, -82.856881, 1500, 184, 85, "Base"),
    _pt(39.990627, -82.854485, 1200, 274, 75, "Final 28L"),
    _pt(39.991830, -82.876942, 815, 274, 65, "Toma 28L"),
]
CMH_PLAN_ARR_TAIL = [_pt(39.991667, -82.873901, 815, 274, 60, "Umbral 28L"), _pt(39.991880, -82.877878, 815, 274, 45, "Toma"), _pt(39.992594, -82.891205, 815, 274, 15, "Carrera"), _pt(39.992436, -82.891362, 815, 180, 10, "Salida de pista A3")]
CMH_PLAN_IN = [
    _pt(39.992436, -82.891362, 815, 180, 10, ""),
    _pt(39.992189, -82.891236, 815, 190, 10, "Espera en A3"),
    _pt(39.991800, -82.891302, 815, 200, 10, ""),
    _pt(39.991619, -82.891539, 815, 200, 10, ""),
    _pt(39.991418, -82.892150, 815, 200, 10, ""),
    _pt(39.990751, -82.892313, 815, 200, 10, ""),
    _pt(39.990780, -82.893450, 815, 250, 6, "Rampa de aviación general (FBO)"),
]
CVG_GROUND_ROUTE = [
    _pt(39.043950, -84.662650, 896, 354, 0, "Rampa sur (FBO)"),
    _pt(39.044493, -84.662722, 896, 0, 14, "Conector a Mike"),
    _pt(39.045080, -84.662719, 896, 311, 14, ""),
    _pt(39.045196, -84.662889, 896, 270, 14, "Calle de rodaje Mike"),
    _pt(39.045207, -84.666975, 896, 234, 14, ""),
    _pt(39.045038, -84.667278, 896, 180, 14, "Calle de rodaje Delta"),
    _pt(39.035064, -84.667339, 896, 200, 14, ""),
    _pt(39.034786, -84.667473, 896, 239, 14, "Delta sur"),
    _pt(39.034659, -84.667756, 896, 239, 0, "Punto de espera 36C"),
    _pt(39.034782, -84.668749, 896, 0, 0, "Alineado 36C"),
    _pt(39.038600, -84.668749, 896, 0, 55, "Carrera de despegue"),
    _pt(39.043092, -84.668749, 1030, 0, 70, "Rotación"),
    _pt(39.057914, -84.668749, 1600, 0, 85, "Ascenso inicial"),
]
CVG_HOLD_IDX = 8
CVG_ARRIVAL_ROUTE = [
    _pt(38.909770, -84.437006, 3500, 315, 110, "15 mi Sureste"),
    _pt(39.068583, -84.641559, 2400, 225, 100, "Entrada 45° al viento en cola"),
    _pt(39.058702, -84.654288, 1900, 180, 95, "Viento en cola der 36C"),
    _pt(39.049648, -84.654290, 1900, 180, 90, "Mitad viento en cola"),
    _pt(39.021083, -84.654296, 1600, 270, 85, "Base"),
    _pt(39.020185, -84.668749, 1300, 0, 75, "Final 36C"),
    _pt(39.037432, -84.668749, 896, 0, 65, "Toma 36C"),
]
CVG_PLAN_ARR_TAIL = [_pt(39.035097, -84.668749, 896, 0, 60, "Umbral 36C"), _pt(39.038151, -84.668749, 896, 0, 45, "Toma"), _pt(39.045200, -84.668749, 896, 0, 15, "Carrera"), _pt(39.045209, -84.667799, 896, 90, 10, "Salida de pista por Mike")]
CVG_PLAN_IN = [
    _pt(39.045209, -84.667799, 896, 90, 10, ""),
    _pt(39.045209, -84.667394, 896, 90, 10, "Espera en Mike"),
    _pt(39.045191, -84.662847, 896, 90, 10, ""),
    _pt(39.045080, -84.662719, 896, 90, 10, ""),
    _pt(39.044493, -84.662722, 896, 90, 10, ""),
    _pt(39.043950, -84.662650, 896, 180, 6, "Rampa sur (FBO)"),
]


# ---------------------------------------------------------------------------
# Flows (director prompt)
# ---------------------------------------------------------------------------
ARRIVAL_FLOW = (
    "1) Pilot obtains ATIS.\n"
    "2) Pilot makes initial call to {atc} Tower ({twr}) with position, altitude, intentions and ATIS code.\n"
    "3) Tower instructs to enter left downwind runway {runway}; pilot reads back.\n"
    "4) Pilot reports midfield left downwind.\n"
    "5) Tower clears to land runway {runway}; pilot reads back. (FINAL step)\n"
    "The pilot starts about 10 miles out at 2500 ft. Only Tower is used in this exercise."
)
GROUND_FLOW = (
    "1) Pilot obtains ATIS.\n"
    "2) Pilot contacts {atc} Ground ({gnd}) from the ramp and requests taxi for a VFR departure.\n"
    "3) Ground issues taxi to runway {runway} via {taxi}; pilot reads back the route, any runway crossing and the hold short.\n"
    "4) Ground then hands off: 'contact {atc} Tower on {twr}'. The pilot calls Tower holding short, ready for departure.\n"
    "5) Tower clears for takeoff runway {runway}; pilot reads back. (FINAL step)\n"
    "The pilot starts parked at the ramp. Ground first, then Tower. While talking to Ground, speak as Ground."
)

def _obj(oid, title, detail, instruction, say):
    return {"id": oid, "title": title, "detail": detail, "instruction": instruction, "say": say}


def _atis_obj(wx_name, freq):
    return _obj("atis", f"Obtener {wx_name}", f"Escucha el {wx_name} y anota la información vigente.",
                f"Sintoniza el {wx_name} en {freq}: escribe la frecuencia en STANDBY y pulsa ⇄. Escucha la información.", "")


def _departure_scenario(sid, ap, route, taxi_es, taxi_en, hold_idx):
    f = ap["frequencies"]
    a = ap["atc_name"]
    rwy_sp = rwy_words(ap["runway"])
    return {
        "id": sid, "airport_icao": ap["icao"],
        "name": "Rodaje y Despegue — Clase D",
        "objective": "Pedir rodaje a Superficie, rodar a la pista, pasar a Torre y recibir autorización de despegue.",
        "operation": "Rodaje / Salida VFR",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "difficulty": "Básico", "est_minutes": 5, "playable": True,
        "briefing": (
            f"Estás estacionado en la rampa de {ap['name']} ({ap['icao']}). Primero escucha el ATIS ({f['ATIS']}), luego llama a "
            f"Superficie ({a} Ground {f['Ground']}) y pide rodaje para una salida VFR. Lee de vuelta la ruta de rodaje "
            f"({taxi_es}) y el 'hold short'. Cuando Superficie te pase a Torre, cambia a {f['Tower']}, avisa que estás listo "
            f"y lee de vuelta la autorización de despegue de la pista {ap['runway']}. Cartas FAA reales — solo para entrenamiento."
        ),
        "geo_route": route, "geo_traffic": [], "map_type": "faa_charts", "initial_zoom": 15,
        "route_holds": [{"until": "taxi_readback", "idx": 0}, {"until": "takeoff", "idx": hold_idx}],
        "close_chart": f"{ap['icao'].lower()}_ad",
        "flow": GROUND_FLOW, "taxi": taxi_en,
        "critical": "taxi_readback, takeoff",
        "objectives": [
            _atis_obj("ATIS", f["ATIS"]),
            _obj("taxi_request", "Pedir rodaje a Superficie", "Llama a Ground: matrícula, posición (rampa), salida VFR e información ATIS.",
                 f"Cambia a {a} Ground en {f['Ground']} y pide rodaje para una salida VFR.",
                 f"{a} Ground, {{acft}} {{cs}}, at the ramp with information {ap['atis_letter']}, request taxi for VFR departure."),
            _obj("taxi_readback", "Lectura de rodaje", f"Lee de vuelta la pista, la ruta ({taxi_es}) y el 'hold short'.",
                 "Lee de vuelta la autorización de rodaje completa: pista, ruta, cruces y 'hold short'.",
                 f"Runway {rwy_sp}, taxi via {taxi_en}, {{acft}} {{cs}}."),
            _obj("tower_contact", "Contactar a Torre", f"Cambia a {f['Tower']} y avisa a Torre que estás en espera, listo para salir.",
                 f"Cambia a {a} Tower en {f['Tower']} y avisa que estás listo en el punto de espera.",
                 f"{a} Tower, {{acft}} {{cs}}, holding short runway {rwy_sp}, ready for departure, VFR."),
            _obj("takeoff", "Lectura de despegue", f"Lee de vuelta 'runway {rwy_sp}, cleared for takeoff'.",
                 "Lee de vuelta la autorización de despegue.",
                 f"Runway {rwy_sp}, cleared for takeoff, {{acft}} {{cs}}."),
        ],
        "expected": {"facility": f"{a} Ground", "frequency": f["Ground"]},
    }


def _arrival_scenario(sid, ap, route, start_pos_en, traffic, close_chart, zoom):
    f = ap["frequencies"]
    a = ap["atc_name"]
    rwy_sp = rwy_words(ap["runway"])
    return {
        "id": sid, "airport_icao": ap["icao"],
        "name": "Llegada VFR — Espacio Clase D",
        "objective": "Contactar a la torre e integrarte al circuito para aterrizar en un aeropuerto Clase D.",
        "operation": "Llegada VFR",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "difficulty": "Básico", "est_minutes": 7, "playable": True,
        "briefing": (
            f"Vuelas una aeronave de aviación general e ingresas al espacio aéreo Clase D de {ap['name']} ({ap['icao']}). "
            f"Estás {start_pos_en[1]} a 2500 pies. Primero obtén el ATIS ({f['ATIS']}), luego contacta a {a} Tower ({f['Tower']}), "
            f"integra el circuito por viento en cola izquierdo a la pista {ap['runway']} y aterriza. Cartas FAA reales — solo para entrenamiento."
        ),
        "geo_route": route, "geo_traffic": traffic, "map_type": "faa_charts", "initial_zoom": zoom,
        "route_holds": [],
        "close_chart": close_chart,
        "flow": ARRIVAL_FLOW, "critical": "initial_call, landing",
        "objectives": [
            _atis_obj("ATIS", f["ATIS"]),
            _obj("initial_call", "Llamada inicial a Torre", "Reporta posición, altitud, intención y la información ATIS.",
                 f"Cambia a {a} Tower en {f['Tower']} y haz tu llamada inicial.",
                 f"{a} Tower, {{acft}} {{cs}}, {start_pos_en[0]}, two thousand five hundred, inbound for landing with information {ap['atis_letter']}."),
            _obj("pattern_entry", "Lectura de entrada al circuito", f"Lee de vuelta la instrucción de ingreso (viento en cola izquierdo pista {ap['runway']}).",
                 "Lee de vuelta la instrucción de entrada al circuito.",
                 f"Enter left downwind runway {rwy_sp}, {{acft}} {{cs}}."),
            _obj("midfield", "Reporte en viento en cola", "Reporta a mitad de viento en cola izquierdo.",
                 "Cuando estés a mitad del viento en cola, repórtalo a la Torre.",
                 f"{a} Tower, {{acft}} {{cs}}, midfield left downwind runway {rwy_sp}."),
            _obj("landing", "Lectura de autorización de aterrizaje", f"Lee de vuelta 'cleared to land runway {rwy_sp}'.",
                 "Lee de vuelta la autorización de aterrizaje.",
                 f"Runway {rwy_sp}, cleared to land, {{acft}} {{cs}}."),
        ],
        "expected": {"facility": f"{a} Tower", "frequency": f["Tower"]},
    }


def _ctaf_scenario(ap):
    f = ap["frequencies"]
    t = f"{ap['atc_name']} traffic"
    end = ap["atc_name"]

    def say(body):
        return f"{t}, {{acft}} {{cs}}, {body}, {end}."
    objs = [
        _atis_obj("ASOS", f["ASOS"]),
        _obj("ctaf_taxi", "Anuncio de rodaje", "En la CTAF: aeropuerto + traffic, matrícula, rodando de la rampa a la pista 27, aeropuerto.",
             f"Cambia a la CTAF {f['CTAF']} y anuncia que ruedas de la rampa a la pista 27.",
             say("taxiing from the ramp to runway two seven")),
        _obj("ctaf_departure", "Anuncio de despegue", "En el punto de espera: anuncia que entras a la pista 27 y despegas, permaneciendo en el circuito.",
             "En el punto de espera, anuncia que entras a la pista 27 para despegar (permaneces en el circuito).",
             say("departing runway two seven, remaining in the pattern")),
        _obj("ctaf_crosswind", "Anuncio viento cruzado", "Al girar a viento cruzado, anúncialo.",
             "Al virar a viento cruzado (izquierda), anúncialo en la CTAF.",
             say("left crosswind runway two seven")),
        _obj("ctaf_downwind", "Anuncio viento en cola", "En el tramo de viento en cola, anúncialo.",
             "En el viento en cola izquierdo, anúncialo en la CTAF.",
             say("left downwind runway two seven, full stop")),
        _obj("ctaf_base", "Anuncio de base", "Al virar a base, anúncialo.",
             "Al virar a base, anúncialo en la CTAF.",
             say("left base runway two seven")),
        _obj("ctaf_final", "Anuncio de final", "En final, anúncialo.",
             "En final, anúncialo en la CTAF.",
             say("final runway two seven, full stop")),
        _obj("ctaf_clear", "Pista libre", "Al salir de la pista, anuncia 'clear of runway 27'.",
             "Tras aterrizar, anuncia que dejaste libre la pista 27.",
             say("clear of runway two seven, taxiing to the ramp")),
    ]
    return {
        "id": "ctaf_pattern_kvta", "airport_icao": ap["icao"],
        "name": "Circuito sin Torre — CTAF",
        "objective": "Salir, volar el circuito y aterrizar haciendo autoanuncios en un aeropuerto no controlado.",
        "operation": "Circuito no controlado",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "difficulty": "Básico", "est_minutes": 9, "playable": True,
        "briefing": (
            f"Estás en la rampa de {ap['name']} ({ap['icao']}), un aeropuerto sin torre. Escucha el ASOS en {f['ASOS']} "
            f"y cambia a la CTAF {f['CTAF']}. No hay controlador: tú anuncias cada fase (rodaje, despegue, viento cruzado, "
            f"viento en cola, base, final y pista libre). Formato: '{t}', matrícula, posición, intención y '{end}' al final. "
            "Atento a otras aeronaves que también se anuncian. Solo entrenamiento."
        ),
        "geo_route": VTA_PATTERN_ROUTE, "geo_traffic": [], "map_type": "faa_charts", "initial_zoom": 15,
        "route_holds": [{"until": "ctaf_taxi", "idx": 0}, {"until": "ctaf_departure", "idx": 4}, {"until": "ctaf_clear", "idx": 16}],
        "close_chart": "kvta_sat",
        "flow": "", "critical": "ctaf_departure, ctaf_final",
        "objectives": objs, "ctaf": True,
        "expected": {"facility": f"{ap['atc_name']} Traffic", "frequency": f["CTAF"]},
    }

# ---------------------------------------------------------------------------
# Class C / Class B airports (KCMH, KCVG): Clearance Delivery -> Ground -> Tower, and Approach -> Tower.
# "{sq}" stays in the texts: every session gets its own transponder code (filled in by atc_trainer).
# ---------------------------------------------------------------------------
def _vfr_clearance(ap: dict) -> str:
    f = ap["frequencies"]
    dep = freq_words(f.get("Departure", f["Approach"]))
    out = f"cleared out of the {ap['atc_name']} Class Bravo airspace, fly runway heading, " if ap["class"] == "B" else ""
    return f"{out}maintain VFR at or below {ap['vfr_alt']}, departure frequency {dep}, squawk {{sq}}"


def _cb_departure_scenario(sid, ap, route, hold_idx, taxi_es, taxi_en):
    f = ap["frequencies"]
    a, cls, L = ap["atc_name"], ap["class"], ap["atis_letter"]
    rwy_sp = rwy_words(ap["runway"])
    clr = _vfr_clearance(ap)
    dep_f = f.get("Departure", f["Approach"])
    bravo = cls == "B"
    flow = (
        "1) Pilot obtains ATIS.\n"
        f"2) Pilot calls {a} Clearance Delivery ({f['Clearance']}) from the {ap['ramp_en']} and requests a VFR departure to the {ap['dep_dir']}.\n"
        f"3) Clearance issues the VFR clearance: '<callsign>, {clr}.' The squawk code is ALWAYS exactly {{sq}}. Pilot reads it back "
        f"(altitude, departure frequency and squawk{', and the Class Bravo clearance' if bravo else ''} are required).\n"
        f"4) After a correct readback Clearance says: 'readback correct, contact {a} Ground on {freq_words(f['Ground'])} when ready to taxi'.\n"
        f"5) Pilot calls {a} Ground ({f['Ground']}) ready to taxi; Ground: 'runway {rwy_sp}, taxi via {taxi_en}'. Pilot reads back the route and the hold short.\n"
        f"6) Ground hands off: 'contact {a} Tower on {freq_words(f['Tower'])}'. Pilot calls Tower holding short runway {rwy_sp} at {ap['hold_at']}, ready for departure.\n"
        f"7) Tower clears for takeoff runway {rwy_sp} (may add 'fly runway heading'); pilot reads back. (FINAL step)\n"
        f"The pilot starts parked at the {ap['ramp_en']}. This is a Class {cls} airport. Speak as whichever controller the pilot is talking to "
        "(Clearance Delivery, Ground or Tower); Clearance never issues taxi or takeoff instructions."
    )
    return {
        "id": sid, "airport_icao": ap["icao"],
        "name": f"Salida VFR — Clase {cls}",
        "objective": "Pedir la autorización VFR a Clearance Delivery, colacionarla (con el código de transpondedor), rodar con Ground y despegar con Torre.",
        "operation": "Autorización + rodaje + salida VFR",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "difficulty": "Avanzado" if bravo else "Intermedio", "est_minutes": 9, "playable": True,
        "briefing": (
            f"Estás en la {('rampa de aviación general' if ap['icao'] == 'KCMH' else 'rampa sur')} de {ap['name']} ({ap['icao']}), espacio aéreo "
            f"Clase {cls}. Escucha el ATIS ({f['ATIS']}) y llama a Clearance Delivery ({a} Clearance {f['Clearance']}) para pedir una salida VFR. "
            f"Te darán {'la autorización para salir del espacio Clase Bravo, rumbo de pista, ' if bravo else ''}altitud máxima, frecuencia de "
            f"salida ({dep_f}) y un código de transpondedor: colaciónalo todo y pon el código en el XPDR. Luego Ground ({f['Ground']}) te da "
            f"el rodaje ({taxi_es}) y Torre ({f['Tower']}) el despegue de la pista {ap['runway']}. Cartas FAA reales — solo para entrenamiento."
        ),
        "geo_route": route, "geo_traffic": [], "map_type": "faa_charts", "initial_zoom": 15,
        "route_holds": [{"until": "taxi_readback", "idx": 0}, {"until": "takeoff", "idx": hold_idx}],
        "close_chart": f"{ap['icao'].lower()}_ad",
        "flow": flow, "taxi": taxi_en, "squawk": True,
        "critical": "clearance_readback, taxi_readback, takeoff",
        "objectives": [
            _atis_obj("ATIS", f["ATIS"]),
            _obj("clearance_request", "Pedir autorización VFR", "Llama a Clearance Delivery: matrícula, posición, salida VFR, dirección y la información ATIS.",
                 f"Sintoniza {a} Clearance en {f['Clearance']} y pide tu salida VFR.",
                 f"{a} Clearance, {{acft}} {{cs}}, at the {ap['ramp_en']} with information {L}, request VFR departure to the {ap['dep_dir']}."),
            _obj("clearance_readback", "Colacionar la autorización",
                 ("Lee de vuelta la autorización para salir del Clase Bravo, el rumbo, la altitud, la frecuencia de salida y el código." if bravo else
                  "Lee de vuelta la altitud, la frecuencia de salida y el código de transpondedor."),
                 "Colaciona la autorización completa y pon el código asignado en el transpondedor (XPDR).",
                 clr[0].upper() + clr[1:] + ", {acft} {cs}."),
            _obj("taxi_request", "Pedir rodaje a Ground", "Llama a Ground: matrícula, posición, información ATIS y listo para rodar.",
                 f"Cambia a {a} Ground en {f['Ground']} y avisa que estás listo para rodar.",
                 f"{a} Ground, {{acft}} {{cs}}, at the {ap['ramp_en']} with information {L}, ready to taxi."),
            _obj("taxi_readback", "Lectura de rodaje", f"Lee de vuelta la pista, la ruta ({taxi_es}) y el 'hold short'.",
                 "Lee de vuelta la autorización de rodaje completa: pista, ruta y 'hold short'.",
                 f"Runway {rwy_sp}, taxi via {taxi_en}, {{acft}} {{cs}}."),
            _obj("tower_contact", "Contactar a Torre", f"Cambia a {f['Tower']} y avisa a Torre que estás en espera, listo para salir.",
                 f"Cambia a {a} Tower en {f['Tower']} y avisa que estás listo en el punto de espera.",
                 f"{a} Tower, {{acft}} {{cs}}, holding short runway {rwy_sp} at {ap['hold_at']}, ready for departure."),
            _obj("takeoff", "Lectura de despegue", f"Lee de vuelta 'runway {rwy_sp}, cleared for takeoff'.",
                 "Lee de vuelta la autorización de despegue.",
                 f"Runway {rwy_sp}, cleared for takeoff, {{acft}} {{cs}}."),
        ],
        "expected": {"facility": f"{a} Clearance", "frequency": f["Clearance"]},
    }


def _cb_arrival_scenario(sid, ap, route, start_en, start_es, dir_en):
    f = ap["frequencies"]
    a, cls, L, pat = ap["atc_name"], ap["class"], ap["atis_letter"], ap["pattern"]
    app = ap["approach_name"]
    rwy_sp = rwy_words(ap["runway"])
    bravo = cls == "B"
    pat_es = "izquierdo" if pat == "left" else "derecho"
    enter = "cleared into the Class Bravo airspace, " if bravo else ""
    flow = (
        "1) Pilot obtains ATIS.\n"
        f"2) Pilot calls {app} Approach ({f['Approach']}) with position, altitude, intention (landing at {a}) and the ATIS code.\n"
        f"3) Approach answers with the callsign and assigns a code: '<callsign>, squawk {{sq}}' (ALWAYS exactly this code). Pilot reads back the code.\n"
        f"4) Approach: '<callsign>, radar contact, <distance> miles {dir_en} of {a}, {enter}expect {pat} downwind runway {rwy_sp}, "
        f"contact {a} Tower on {freq_words(f['Tower'])}'. Pilot reads back.\n"
        f"5) Pilot makes the initial call to {a} Tower ({f['Tower']}) with position, altitude and the ATIS code.\n"
        f"6) Tower: 'enter {pat} downwind runway {rwy_sp}, report midfield'; pilot reads back.\n"
        f"7) Pilot reports midfield {pat} downwind.\n"
        f"8) Tower clears to land runway {rwy_sp}; pilot reads back. (FINAL step)\n"
        f"The pilot starts about 15 miles {dir_en} at 3500 ft, outside the Class {cls}. "
        + ("A VFR aircraft may NOT enter the Class Bravo until Approach says 'cleared into the Class Bravo airspace'. " if bravo else
           "Two-way radio contact with Approach (Approach answers with the callsign) is required before entering the Class C. ")
        + "Speak as Approach until the hand-off, then as Tower."
    )
    return {
        "id": sid, "airport_icao": ap["icao"],
        "name": f"Llegada VFR — Clase {cls}",
        "objective": f"Contactar a Approach, recibir código y {'autorización Clase Bravo' if bravo else 'contacto radar'}, pasar a Torre y aterrizar.",
        "operation": "Llegada VFR con Approach",
        "environment": "Diurno, VMC (aeropuerto real — material de entrenamiento)",
        "difficulty": "Avanzado" if bravo else "Intermedio", "est_minutes": 10, "playable": True,
        "briefing": (
            f"Vuelas una aeronave de aviación general hacia {ap['name']} ({ap['icao']}), espacio aéreo Clase {cls}. Estás {start_es} a 3500 pies. "
            f"Obtén el ATIS ({f['ATIS']}) y llama a {app} Approach ({f['Approach']}). Te asignarán un código de transpondedor: colaciónalo y "
            f"ponlo en el XPDR. " + ("No entres al Clase Bravo hasta oír 'cleared into the Class Bravo airspace'. " if bravo else "")
            + f"Approach te pasará a Torre ({f['Tower']}): integra el circuito por viento en cola {pat_es} a la pista {ap['runway']} y aterriza. "
            "Cartas FAA reales — solo para entrenamiento."
        ),
        "geo_route": route, "geo_traffic": [], "map_type": "faa_charts", "initial_zoom": 11,
        "route_holds": [],
        "close_chart": f"{ap['icao'].lower()}_ad",
        "flow": flow, "squawk": True, "handoff_objs": ["approach_handoff"],
        "critical": "squawk_readback, initial_call, landing",
        "objectives": [
            _atis_obj("ATIS", f["ATIS"]),
            _obj("approach_call", "Llamada inicial a Approach", "Reporta posición, altitud, intención (aterrizar) y la información ATIS.",
                 f"Sintoniza {app} Approach en {f['Approach']} y haz tu llamada inicial.",
                 f"{app} Approach, {{acft}} {{cs}}, {start_en}, three thousand five hundred, landing {a} with information {L}."),
            _obj("squawk_readback", "Colacionar el código", "Lee de vuelta el código de transpondedor asignado y ponlo en el XPDR.",
                 "Lee de vuelta el código (squawk) y ajústalo en el transpondedor.",
                 "Squawk {sq}, {acft} {cs}."),
            _obj("approach_handoff", "Contacto radar y cambio a Torre",
                 ("Lee de vuelta 'cleared into the Class Bravo', la entrada esperada y la frecuencia de Torre." if bravo else
                  "Lee de vuelta la entrada esperada y la frecuencia de Torre."),
                 "Colaciona la instrucción de Approach y cambia a la frecuencia de Torre.",
                 f"{enter[0].upper() + enter[1:] if enter else ''}{'e' if enter else 'E'}xpect {pat} downwind runway {rwy_sp}, "
                 f"Tower {freq_words(f['Tower'])}, {{acft}} {{cs}}."),
            _obj("initial_call", "Llamada inicial a Torre", "Reporta posición, altitud y la información ATIS.",
                 f"Cambia a {a} Tower en {f['Tower']} y haz tu llamada inicial.",
                 f"{a} Tower, {{acft}} {{cs}}, {dir_en} of the airport, two thousand five hundred, with information {L}."),
            _obj("pattern_entry", "Lectura de entrada al circuito", f"Lee de vuelta la instrucción de ingreso (viento en cola {pat_es} pista {ap['runway']}).",
                 "Lee de vuelta la instrucción de entrada al circuito.",
                 f"Enter {pat} downwind runway {rwy_sp}, {{acft}} {{cs}}."),
            _obj("midfield", "Reporte en viento en cola", f"Reporta a mitad del viento en cola {pat_es}.",
                 "Cuando estés a mitad del viento en cola, repórtalo a la Torre.",
                 f"{a} Tower, {{acft}} {{cs}}, midfield {pat} downwind runway {rwy_sp}."),
            _obj("landing", "Lectura de autorización de aterrizaje", f"Lee de vuelta 'cleared to land runway {rwy_sp}'.",
                 "Lee de vuelta la autorización de aterrizaje.",
                 f"Runway {rwy_sp}, cleared to land, {{acft}} {{cs}}."),
        ],
        "expected": {"facility": f"{app} Approach", "frequency": f["Approach"]},
    }


KVNY, KOSU, KVTA = AIRPORTS["KVNY"], AIRPORTS["KOSU"], AIRPORTS["KVTA"]
KCMH, KCVG = AIRPORTS["KCMH"], AIRPORTS["KCVG"]
# KCVG has separate arrival / departure ATIS: the departure scenario uses 135.3
KCVG_DEP = {**KCVG, "frequencies": {**KCVG["frequencies"], "ATIS": "135.300"}}
SCENARIOS = {}
for _s in [
    _departure_scenario("vfr_departure_classd", KVNY, VNY_GROUND_ROUTE, "Alpha, cruzando la 16R",
                        "Alpha and Charlie, cross runway one six right, hold short runway one six left", 5),
    _arrival_scenario("vfr_arrival_classd", KVNY, VNY_ARRIVAL_ROUTE, ("ten miles east", "10 millas al este"), VNY_TRAFFIC, "kvny_ils16r", 12),
    _departure_scenario("kosu_departure", KOSU, OSU_GROUND_ROUTE, "Alpha",
                        "Alpha, hold short runway two seven left", 5),
    _arrival_scenario("kosu_arrival", KOSU, OSU_ARRIVAL_ROUTE, ("ten miles southwest", "10 millas al suroeste"), [], "kosu_ad", 12),
    _ctaf_scenario(KVTA),
    _cb_departure_scenario("kcmh_departure", KCMH, CMH_GROUND_ROUTE, CMH_HOLD_IDX, "Alpha, Alpha One",
                           "Alpha, Alpha one, hold short runway two eight left"),
    _cb_arrival_scenario("kcmh_arrival", KCMH, CMH_ARRIVAL_ROUTE, "fifteen miles southwest", "15 millas al suroeste", "southwest"),
    {**_cb_departure_scenario("kcvg_departure", KCVG_DEP, CVG_GROUND_ROUTE, CVG_HOLD_IDX, "Mike, Delta",
                              "Mike, Delta, hold short runway three six center"), "_ap": KCVG_DEP},
    _cb_arrival_scenario("kcvg_arrival", KCVG, CVG_ARRIVAL_ROUTE, "fifteen miles southeast", "15 millas al sureste", "southeast"),
]:
    SCENARIOS[_s["id"]] = _s
SCENARIOS["flight_following"] = {
    "id": "flight_following", "airport_icao": "KVNY", "name": "Flight Following (VFR)",
    "objective": "Solicitar y mantener seguimiento de tránsito.", "operation": "En ruta",
    "environment": "Diurno, VMC", "difficulty": "Intermedio", "est_minutes": 8, "playable": False,
}
for _s in SCENARIOS.values():
    _s["airport"] = _s.pop("_ap", None) or AIRPORTS[_s["airport_icao"]]

# ---------------------------------------------------------------------------
# Ambient radio traffic (other aircraft).  Ambient only: never changes the
# student's clearances.  ("atc"|"p1"|"p2"|"p3", text)
# ---------------------------------------------------------------------------
def _shift(route, dlat=0.0, dlon=0.0):
    return [{**p, "lat": round(p["lat"] + dlat, 6), "lon": round(p["lon"] + dlon, 6)} for p in route]


def _rev(route):
    return [{**p, "spd_kt": 10} for p in reversed(route)]


# Map paths for ambient traffic (approximate, consistent with what each aircraft reports)
TRAFFIC_PATHS = {
    "KVNY": {
        "taxi": VNY_GROUND_ROUTE[:6], "parking": _rev(VNY_GROUND_ROUTE[1:6]),
        "departing": VNY_GROUND_ROUTE[6:] + [_pt(34.15, -118.487, 2500, 164, 95)],
        "inbound": VNY_ARRIVAL_ROUTE, "pattern": VNY_ARRIVAL_ROUTE[2:],
        "overfly": [_pt(34.21, -118.40, 3500, 270, 120), _pt(34.21, -118.60, 3500, 270, 120)],
    },
    "KOSU": {
        "taxi": OSU_GROUND_ROUTE[:6], "parking": _rev(OSU_GROUND_ROUTE[1:6]),
        "departing": OSU_GROUND_ROUTE[6:] + [_pt(40.085, -83.20, 2500, 267, 95)],
        "inbound": OSU_ARRIVAL_ROUTE, "pattern": OSU_ARRIVAL_ROUTE[2:],
        "overfly": [_pt(40.08, -82.98, 3500, 270, 120), _pt(40.08, -83.18, 3500, 270, 120)],
    },
    "KVTA": {
        "taxi": VTA_PATTERN_ROUTE[:5], "parking": VTA_PATTERN_ROUTE[15:],
        "departing": VTA_PATTERN_ROUTE[5:9] + [_pt(40.10, -82.50, 2500, 340, 95)],
        "inbound": [_pt(39.88, -82.47, 2500, 0, 110)] + VTA_PATTERN_ROUTE[10:15],
        "pattern": VTA_PATTERN_ROUTE[10:16],
        "overfly": [_pt(40.03, -82.36, 3000, 270, 120), _pt(40.03, -82.56, 3000, 270, 120)],
    },
}


def _lerp(a, b, t, **kw):
    return {**a, "lat": round(a["lat"] + (b["lat"] - a["lat"]) * t, 6), "lon": round(a["lon"] + (b["lon"] - a["lon"]) * t, 6), **kw}


# AI arrivals at the Class C/B airports start ~8 NM out at 2500 ft (the student starts 15 NM out at 3500 ft)
CMH_PLAN_ARR = [_lerp(CMH_ARRIVAL_ROUTE[1], CMH_ARRIVAL_ROUTE[0], 0.6, alt_ft=2500, label="8 mi Suroeste")] + CMH_ARRIVAL_ROUTE[1:6] + CMH_PLAN_ARR_TAIL
CVG_PLAN_ARR = [_lerp(CVG_ARRIVAL_ROUTE[1], CVG_ARRIVAL_ROUTE[0], 0.6, alt_ft=2600, label="8 mi Sureste")] + CVG_ARRIVAL_ROUTE[1:6] + CVG_PLAN_ARR_TAIL
CMH_DEP = CMH_GROUND_ROUTE[CMH_HOLD_IDX + 1:] + [_pt(40.02, -83.10, 3000, 274, 100, "Salida")]
CVG_DEP = CVG_GROUND_ROUTE[CVG_HOLD_IDX + 1:] + [_pt(39.22, -84.669, 3000, 0, 100, "Salida")]
TRAFFIC_PATHS["KCMH"] = {
    "taxi": CMH_GROUND_ROUTE[:CMH_HOLD_IDX + 1], "parking": CMH_PLAN_IN,
    "departing": CMH_DEP, "inbound": CMH_PLAN_ARR[:8], "pattern": CMH_PLAN_ARR[2:8],
    "overfly": [_pt(40.06, -82.72, 4500, 250, 130), _pt(39.94, -83.06, 4500, 250, 130)],   # talking to Approach, above the pattern
}
TRAFFIC_PATHS["KCVG"] = {
    "taxi": CVG_GROUND_ROUTE[:CVG_HOLD_IDX + 1], "parking": CVG_PLAN_IN,
    "departing": CVG_DEP, "inbound": CVG_PLAN_ARR[:8], "pattern": CVG_PLAN_ARR[2:8],
    "overfly": [_pt(39.12, -84.50, 4500, 240, 130), _pt(38.98, -84.84, 4500, 240, 130)],
}


def traffic_scripts(ap: dict) -> dict:
    """{facility: [{"cs","voice","path","lines":[(who,text)]}]} — who is "atc" or "pilot"."""
    a = ap["atc_name"]
    r = rwy_words(ap["runway"])

    def ex(cs, voice, path, *lines):
        return {"cs": cs, "voice": voice, "path": path, "lines": list(lines)}
    if not ap["towered"]:
        t = f"{a} traffic"
        return {"CTAF": [
            ex("N32V", "p1", "inbound", ("pilot", f"{t}, Skyhawk three two victor, ten miles south, inbound for landing, will enter left downwind runway {r}, {a}.")),
            ex("N84T", "p2", "departing", ("pilot", f"{t}, Cherokee eight four tango, departing runway {r}, departing to the north, {a}.")),
            ex("N71D", "p3", "overfly", ("pilot", f"{t}, Bonanza seven one delta, five miles east at three thousand, overflying the field to the west, {a}.")),
            ex("N32V", "p1", "pattern", ("pilot", f"{t}, Skyhawk three two victor, left downwind runway {r}, full stop, {a}.")),
            ex("N29K", "p4", "parking", ("pilot", f"{t}, Archer two niner kilo, clear of runway {r}, taxiing to the ramp, {a}.")),
            ex("N84T", "p2", "taxi", ("pilot", f"{t}, Cherokee eight four tango, taxiing from the ramp to runway {r}, {a}.")),
        ]}
    via, lane, lp = ap.get("taxi_via", "Alpha"), ap.get("lane", "Alpha"), ap.get("pattern", "left")
    out = {
        "Ground": [
            ex("N32V", "p1", "taxi",
               ("pilot", f"{a} Ground, Skyhawk three two victor, at the ramp, request taxi for VFR departure."),
               ("atc", f"Skyhawk three two victor, {a} Ground, runway {r}, taxi via {via}, hold short runway {r}."),
               ("pilot", f"Runway {r}, taxi via {via}, hold short, Skyhawk three two victor.")),
            ex("N84T", "p2", "parking",
               ("pilot", f"{a} Ground, Cherokee eight four tango, clear of runway {r}, taxi to parking."),
               ("atc", f"Cherokee eight four tango, taxi to parking via {ap.get('in_via', 'Alpha')}."),
               ("pilot", f"{ap.get('in_via', 'Alpha')} to parking, eight four tango.")),
            ex("N55G", "p5", "taxi",
               ("pilot", f"{a} Ground, Cirrus five five golf, at the ramp with information {ap['atis_letter']}, ready to taxi."),
               ("atc", f"Cirrus five five golf, runway {r}, taxi via {lane}."),
               ("pilot", f"Runway {r} via {lane}, five five golf.")),
        ],
        "Tower": [
            ex("N71D", "p3", "inbound",
               ("pilot", f"{a} Tower, Bonanza seven one delta, ten miles out, two thousand five hundred, inbound for landing with information {ap['atis_letter']}."),
               ("atc", f"Bonanza seven one delta, {a} Tower, enter {lp} downwind runway {r}, report midfield."),
               ("pilot", f"{lp.capitalize()} downwind runway {r}, report midfield, seven one delta.")),
            ex("N84T", "p2", "departing",
               ("atc", f"Cherokee eight four tango, runway {r}, cleared for takeoff."),
               ("pilot", f"Cleared for takeoff runway {r}, eight four tango.")),
            ex("N29K", "p4", "pattern",
               ("pilot", f"{a} Tower, Archer two niner kilo, midfield {lp} downwind."),
               ("atc", "Archer two niner kilo, number two following a Cessna on base, cleared to land."),
               ("pilot", "Number two, cleared to land, two niner kilo.")),
        ],
        "Approach": [
            ex("N32V", "p1", "overfly",
               ("pilot", "Approach, Skyhawk three two victor, request flight following."),
               ("atc", "Skyhawk three two victor, squawk four five two one."),
               ("pilot", "Four five two one, three two victor.")),
            ex("N71D", "p3", "inbound",
               ("atc", "Bonanza seven one delta, traffic twelve o'clock, five miles, opposite direction, altitude indicates four thousand five hundred."),
               ("pilot", "Looking for traffic, seven one delta.")),
        ],
    }
    f = ap["frequencies"]
    if "Clearance" in f:
        depw = freq_words(f.get("Departure", f["Approach"]))
        alt = ap.get("vfr_alt", "two thousand five hundred")
        bravo = f"cleared out of the {a} Class Bravo airspace, fly runway heading, " if ap["class"] == "B" else ""
        out["Clearance"] = [
            ex("N55G", "p5", "taxi",
               ("pilot", f"{a} Clearance, Cirrus five five golf, at the {ap.get('ramp_en', 'ramp')} with information {ap['atis_letter']}, request VFR departure to the south."),
               ("atc", f"Cirrus five five golf, {bravo}maintain VFR at or below {alt}, departure frequency {depw}, squawk four two six one."),
               ("pilot", f"{bravo[0].upper() + bravo[1:] if bravo else ''}{'m' if bravo else 'M'}aintain VFR at or below {alt}, departure {depw}, squawk four two six one, five five golf."),
               ("atc", f"Cirrus five five golf, readback correct, contact Ground {freq_words(f['Ground'])} when ready to taxi.")),
            ex("N29K", "p4", "taxi",
               ("pilot", f"{a} Clearance, Archer two niner kilo, request VFR departure to the east, three thousand five hundred."),
               ("atc", f"Archer two niner kilo, {bravo}maintain VFR at or below {alt}, departure frequency {depw}, squawk four two seven three."),
               ("pilot", f"At or below {alt}, departure {depw}, squawk four two seven three, two niner kilo.")),
        ]
    if "Departure" in f:
        out["Departure"] = out["Approach"]
    return out


# ---------------------------------------------------------------------------
# Traffic lifecycle plan (client simulates aircraft; each phase talks on its frequency)
# ---------------------------------------------------------------------------
FLEET = [
    {"cs": "N32V", "type": "Skyhawk", "words": "three two victor", "voice": "p1"},
    {"cs": "N84T", "type": "Cherokee", "words": "eight four tango", "voice": "p2"},
    {"cs": "N71D", "type": "Bonanza", "words": "seven one delta", "voice": "p3"},
    {"cs": "N29K", "type": "Archer", "words": "two niner kilo", "voice": "p4"},
    {"cs": "N55G", "type": "Cirrus", "words": "five five golf", "voice": "p5"},
    {"cs": "N16M", "type": "Skyhawk", "words": "one six mike", "voice": "p3"},
]

_PLAN_PATHS = {
    "KVNY": {
        "out": VNY_GROUND_ROUTE[:6],
        "dep": VNY_GROUND_ROUTE[6:] + [_pt(34.05, -118.485, 3500, 164, 100, "Salida")],
        "arr": VNY_ARRIVAL_ROUTE[:3] + [
            _pt(34.2250, -118.4790, 1800, 340, 95, "Mitad viento en cola"),
            _pt(34.2400, -118.4800, 1600, 250, 85, "Base"),
            _pt(34.2350, -118.4905, 1300, 164, 75, "Final 16L"),
            _g(_kvny, 748, 115, 802, 164, 65, "Umbral 16L"),
            _g(_kvny, 760, 250, 802, 164, 45, "Toma"),
            _g(_kvny, 775, 330, 802, 164, 15, "Carrera"),
            _g(_kvny, 700, 335, 802, 270, 10, "Salida de pista D")],
        "in": [_g(_kvny, 700, 335, 802, 270, 10), _g(_kvny, 600, 335, 802, 270, 10),
               _g(_kvny, 540, 335, 802, 270, 10, "Espera en D"), _g(_kvny, 500, 338, 802, 270, 10), _g(_kvny, 180, 333, 802, 270, 6, "Rampa")],
        "mid": 3, "final": 5, "exit": 8, "wait": 2, "conflict": 1,
    },
    "KOSU": {
        "out": OSU_GROUND_ROUTE[:6],
        "dep": OSU_GROUND_ROUTE[6:] + [_pt(40.10, -83.30, 3500, 267, 100, "Salida")],
        "arr": OSU_ARRIVAL_ROUTE + [_g(_kosu, 700, 404, 906, 267, 45, "Toma"), _g(_kosu, 470, 414, 906, 267, 15, "Carrera"),
                                    _g(_kosu, 455, 440, 906, 180, 10, "Salida de pista")],
        "in": [_g(_kosu, 455, 440, 906, 180, 10), _g(_kosu, 440, 478, 906, 180, 10, "Espera en Alpha"),
               _g(_kosu, 420, 484, 906, 200, 8), _g(_kosu, 400, 520, 906, 180, 6, "Rampa")],
        "mid": 3, "final": 5, "exit": 8, "wait": 1, "conflict": 1,
    },
    "KVTA": {
        "out": VTA_PATTERN_ROUTE[:5],
        "dep": VTA_PATTERN_ROUTE[5:9] + [_pt(40.03, -82.65, 3000, 267, 100, "Salida")],
        "arr": [_pt(39.88, -82.47, 2500, 0, 110, "10 mi sur")] + VTA_PATTERN_ROUTE[10:16] + [_g(_kvta, 510, 355, 884, 180, 10, "Pista libre")],
        "in": [_g(_kvta, 510, 355, 884, 180, 10), _g(_kvta, 505, 378, 884, 180, 8, "Espera"), _g(_kvta, 480, 392, 884, 200, 6, "Rampa")],
        "down": 1, "base": 3, "final": 4, "exit": 6, "wait": 1, "conflict": 1,
    },
    # arr: 0 start, 1 entry, 2 downwind, 3 midfield, 4 base, 5 final, 6 threshold, 7 touchdown, 8 roll-out, 9 off the runway
    "KCMH": {
        "out": CMH_GROUND_ROUTE[:CMH_HOLD_IDX + 1], "dep": CMH_DEP, "arr": CMH_PLAN_ARR, "in": CMH_PLAN_IN,
        "mid": 3, "final": 5, "exit": 8, "wait": 1, "conflict": 3,    # shared ramp lane: ramp -> R4 -> Alpha
    },
    "KCVG": {
        "out": CVG_GROUND_ROUTE[:CVG_HOLD_IDX + 1], "dep": CVG_DEP, "arr": CVG_PLAN_ARR, "in": CVG_PLAN_IN,
        "mid": 3, "final": 5, "exit": 8, "wait": 1, "conflict": 3,    # shared lane: ramp -> connector -> Mike
    },
}


def _loop_path(icao):
    """Touch-and-go / go-around: from the runway back to the start of the downwind."""
    p = _PLAN_PATHS[icao]
    arr = p["arr"]
    t, d = arr[p["final"] + 2], arr[p["down"]]
    thr, fin = arr[p["final"] + 1], arr[p["final"]]
    up = {**t, "lat": t["lat"] + (t["lat"] - thr["lat"]) * 3, "lon": t["lon"] + (t["lon"] - thr["lon"]) * 3,
          "alt_ft": t["alt_ft"] + 700, "spd_kt": 80, "label": "Ascenso"}
    xw = {**up, "lat": up["lat"] + (d["lat"] - fin["lat"]), "lon": up["lon"] + (d["lon"] - fin["lon"]), "alt_ft": d["alt_ft"], "label": "Viento cruzado"}
    return [{**t, "spd_kt": 60}, up, xw, d]


for _k, _v in _PLAN_PATHS.items():
    _v.setdefault("down", 2)
    _v["ovf"] = TRAFFIC_PATHS[_k]["overfly"]
    _v["loop"] = _loop_path(_k)

H = "hold"
_TOWERED = {
    "dep:std": [("out", 0, "dep_gnd", "Ground"), ("out", 3, "dep_monitor", "Ground"), ("hold", H, "dep_twr", "Tower"), ("dep", 3, "dep_fca", "Tower")],
    "dep:intersect": [("out", 0, "dep_gnd_int", "Ground"), ("hold", H, "dep_twr_int", "Tower")],
    "dep:rberr": [("out", 0, "dep_gnd_err", "Ground"), ("hold", H, "dep_twr", "Tower")],
    "dep:prog": [("out", 0, "gnd_prog", "Ground"), ("out", 2, "gnd_prog2", "Ground"), ("hold", H, "dep_twr", "Tower")],
    "dep:cross": [("out", 0, "dep_gnd_cross", "Ground"), ("out", 4, "gnd_cross", "Ground"), ("hold", H, "dep_twr", "Tower")],
    "dep:luaw": [("out", 0, "dep_gnd", "Ground"), ("hold", H, "dep_luaw", "Tower")],
    "arr:full": [("arr", 0, "arr_twr", "Tower"), ("arr", "mid", "arr_mid", "Tower"), ("arr", "exit", "arr_exit", "Tower"), ("in", 0, "arr_gnd", "Ground")],
    "arr:saya": [("arr", 0, "arr_saya", "Tower"), ("arr", "mid", "arr_mid", "Tower"), ("arr", "exit", "arr_exit", "Tower"), ("in", 0, "arr_gnd", "Ground")],
    "arr:touchgo": [("arr", 0, "arr_tg", "Tower"), ("arr", "mid", "arr_option", "Tower"), ("loop", 2, "arr_follow", "Tower"),
                    ("arr", "exit", "arr_exit", "Tower"), ("in", 0, "arr_gnd", "Ground")],
    "arr:goaround": [("arr", 0, "arr_twr", "Tower"), ("arr", "mid", "arr_mid", "Tower"), ("arr", "final", "arr_ga", "Tower"),
                     ("loop", 2, "arr_ga2", "Tower"), ("arr", "exit", "arr_exit", "Tower"), ("in", 0, "arr_gnd", "Ground")],
    "ovf:transit": [("ovf", 0, "ovf_req", "Tower"), ("ovf", 1, "ovf_fca", "Tower")],
}
_CTAF = {
    "dep:std": [("out", 0, "ctaf_taxi", "CTAF"), ("hold", H, "ctaf_dep", "CTAF")],
    "dep:wait": [("out", 0, "ctaf_taxi", "CTAF"), ("hold", H, "ctaf_wait", "CTAF")],
    "arr:full": [("arr", 0, "ctaf_in", "CTAF"), ("arr", "down", "ctaf_down", "CTAF"), ("arr", "base", "ctaf_base", "CTAF"),
                 ("arr", "final", "ctaf_final", "CTAF"), ("in", 0, "ctaf_clear", "CTAF")],
    "arr:follow": [("arr", 0, "ctaf_in45", "CTAF"), ("arr", "down", "ctaf_follow", "CTAF"), ("arr", "final", "ctaf_final", "CTAF"), ("in", 0, "ctaf_clear", "CTAF")],
    "arr:touchgo": [("arr", 0, "ctaf_in", "CTAF"), ("arr", "final", "ctaf_tg", "CTAF"), ("loop", 2, "ctaf_down", "CTAF"),
                    ("arr", "final", "ctaf_final", "CTAF"), ("in", 0, "ctaf_clear", "CTAF")],
    "ovf:transit": [("ovf", 0, "ctaf_ovf", "CTAF")],
}


# ---------------------------------------------------------------------------
# Arrival variety: different entries into the pattern (geometry derived from the base arrival route)
# ---------------------------------------------------------------------------
def _brg(a, b):
    dy = b["lat"] - a["lat"]
    dx = (b["lon"] - a["lon"]) * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return (math.degrees(math.atan2(dx, dy)) + 360) % 360


def _off(pt, brg, nm, **kw):
    return {**pt, "lat": round(pt["lat"] + nm * math.cos(math.radians(brg)) / 60, 6),
            "lon": round(pt["lon"] + nm * math.sin(math.radians(brg)) / (60 * math.cos(math.radians(pt["lat"]))), 6), **kw}


def arrival_variants(icao: str, towered: bool) -> dict:
    """name -> {"arr": path, "final": idx, "exit": idx, ...}. Indices follow _PLAN_PATHS conventions (events use exit-1)."""
    p = _PLAN_PATHS[icao]
    arr, fin, ex = p["arr"], p["final"], p["exit"]
    T, F = arr[fin + 2], arr[fin]
    out = {}
    # Straight-in along the extended centreline
    back = _brg(T, F)
    hd = int((back + 180) % 360)
    path = [_off(F, back, 9.0, alt_ft=2500, spd_kt=110, hdg=hd, label="10 mi directo"),
            _off(F, back, 2.0, alt_ft=1500, spd_kt=95, hdg=hd, label="3 mi final")] + arr[fin:]
    out["straightin"] = {"arr": path, "final": 2, "exit": ex - (fin - 2)}
    # 45-degree entry to the downwind, from the outside of the pattern
    j = p.get("mid", 3) if towered else p["down"]
    hdw = _brg(arr[j - 1], arr[j]) if towered else _brg(arr[j], arr[j + 1])
    hx, hy = math.sin(math.radians(hdw)), math.cos(math.radians(hdw))
    vx = (T["lon"] - arr[j]["lon"]) * math.cos(math.radians(T["lat"]))
    vy = T["lat"] - arr[j]["lat"]
    left = hx * vy - hy * vx > 0
    beta = (hdw + (135 if left else -135)) % 360
    s_pt = _off(arr[j], beta, 9.5, alt_ft=2500, spd_kt=110, hdg=int((beta + 180) % 360), label="10 mi (entrada 45)")
    off = j - 1
    out["entry45"] = {"arr": [s_pt, arr[j]] + arr[j + 1:], "final": fin - off, "exit": ex - off, "mid": 1}
    # Join the downwind from behind (along its line), coming from the opposite side of the airport
    b2 = (hdw + 180) % 360
    out["dwjoin"] = {"arr": [_off(arr[j], b2, 9.5, alt_ft=2500, spd_kt=110, hdg=int(hdw), label="10 mi (viento en cola)"), arr[j]] + arr[j + 1:],
                     "final": fin - off, "exit": ex - off, "mid": 1}
    # Cross midfield from the side away from the pattern, then a teardrop onto the downwind (at or above pattern + 500)
    ap = AIRPORTS[icao]
    patt = ap["pattern_alt_ft"]
    x_alt = int(round((patt + 500) / 100.0) * 100)
    outward = (hdw + 90) % 360 if left else (hdw - 90) % 360
    ctr = ap["center"]
    jd = p["down"]
    far = (outward + 180) % 360
    xm = [_off(ctr, far, 9.5, alt_ft=x_alt + 500, spd_kt=110, hdg=int(outward), label="10 mi (cruce mitad de campo)"),
          {"lat": ctr["lat"], "lon": ctr["lon"], "alt_ft": x_alt, "hdg": int(outward), "spd_kt": 100, "label": "Cruce mitad de campo"},
          _off(_off(arr[jd], outward, 1.0), (hdw + 180) % 360, 1.0, alt_ft=patt, spd_kt=95, hdg=int((hdw + 180) % 360), label="Incorporación (lágrima)")]
    sh = len(xm) - jd
    out["crossmid"] = {"arr": xm + arr[jd:], "final": fin + sh, "exit": ex + sh, "mid": p.get("mid", 3) + sh}
    if towered:
        # Base entry from the approach-end side: extended base leg (2 NM) -> base -> final
        hb = _brg(arr[fin - 1], arr[fin])
        rev = (hb + 180) % 360
        diff = ((back - rev + 540) % 360) - 180
        b0 = (rev + math.copysign(30, diff)) % 360
        s_alt = int(round((patt + 700) / 500.0) * 500)
        bpath = [_off(arr[fin - 1], b0, 9.5, alt_ft=s_alt, spd_kt=110, hdg=int((b0 + 180) % 360), label="10 mi (entrada a base)"),
                 _off(arr[fin - 1], rev, 2.0, alt_ft=patt, spd_kt=95, hdg=int(hb), label="Base 2 mi")]
        out["base"] = {"arr": bpath + arr[fin - 1:], "final": 3, "exit": ex - fin + 3}
        # Extended downwind: the base turn comes ~1.3 NM later
        e = _off(arr[j], hdw, 1.3, label="Viento en cola extendido")
        bp = _off(arr[fin - 1], hdw, 1.3, label="Base (extendida)")
        out["extend"] = {"arr": arr[:j + 1] + [e, bp] + arr[fin:], "final": j + 3, "exit": ex + (j + 3 - fin), "mid": j}
        # Spacing 360 (left) at the pattern entry
        h = _brg(arr[0], arr[1])
        ctr = _off(arr[1], (h - 90) % 360, 0.45)
        circ = [_off(ctr, (h + 90 - th) % 360, 0.45, label="360", alt_ft=arr[1]["alt_ft"], hdg=int((h - th) % 360)) for th in range(30, 361, 30)]
        out["spacing360"] = {"arr": arr[:2] + circ + arr[2:], "final": fin + len(circ), "exit": ex + len(circ), "mid": j + len(circ)}
    return out


_COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]


def _arr_path(ap: dict, flavor: str) -> list:
    return arrival_variants(ap["icao"], ap["towered"]).get(flavor, {}).get("arr") or _PLAN_PATHS[ap["icao"]]["arr"]


def arr_dir_words(ap: dict, flavor: str) -> str:
    return _COMPASS[int(((_brg(ap["center"], _arr_path(ap, flavor)[0]) + 22.5) % 360) // 45)]


_NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen"]


def alt_words(ft) -> str:
    """2500 -> 'two thousand five hundred' (rounded to the hundred, as pilots say it)."""
    ft = int(round(float(ft) / 100.0) * 100)
    th, h = divmod(ft, 1000)
    w = f"{_NUM[th]} thousand" if th else ""
    if h:
        w = (w + " " if w else "") + f"{_NUM[h // 100]} hundred"
    return w or "zero"


def arr_start_words(ap: dict, flavor: str, dist_nm=None) -> dict:
    """What an inbound aircraft says on first contact: distance/direction (+ landmark), altitude, cross-midfield altitude."""
    path = _arr_path(ap, flavor)
    d = arr_dir_words(ap, flavor)
    n = 10 if dist_nm is None else max(3, min(15, int(round(float(dist_nm)))))
    return {"dir": d, "nm": _NUM[n], "alt": alt_words(path[0].get("alt_ft", 2500)),
            "xalt": alt_words(path[1].get("alt_ft", 2300)) if flavor == "crossmid" and len(path) > 1 else "",
            "lm": (ap.get("landmarks") or {}).get(d, "")}



def traffic_plan(ap: dict) -> dict:
    p = _PLAN_PATHS[ap["icao"]]
    lib = _TOWERED if ap["towered"] else _CTAF
    if ap["icao"] != "KVNY":
        lib = {k: v for k, v in lib.items() if k not in ("dep:cross", "dep:luaw")}
    if ap["class"] in ("B", "C"):
        # busy airline airport: no touch-and-go, no Class D transitions, no intersection/progressive taxi scripts
        lib = {k: v for k, v in lib.items() if k in ("dep:std", "arr:full", "arr:saya", "arr:goaround")}
    idx = {"mid": p.get("mid", 3), "exit": p["exit"] - 1, "final": p["final"], "down": p["down"], "base": p.get("base", p["final"] - 1)}
    events = {k: [{"stage": st, "idx": None if i == H else (idx[i] if isinstance(i, str) else i), "key": key, "fac": fac}
                  for st, i, key, fac in v] for k, v in lib.items()}
    towered = ap["towered"]
    V = arrival_variants(ap["icao"], towered)

    def ev(stage, i, key, fac):
        return {"stage": stage, "idx": i, "key": key, "fac": fac}
    if towered:
        tw, gd = "Tower", "Ground"
        si, e45, ext, s360 = V["straightin"], V["entry45"], V["extend"], V["spacing360"]
        events["arr:straightin"] = [ev("arr", 0, "arr_si", tw), ev("arr", 1, "arr_si3", tw), ev("arr", si["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        events["arr:entry45"] = [ev("arr", 0, "arr_45", tw), ev("arr", 1, "arr_mid", tw), ev("arr", e45["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        dj = V["dwjoin"]
        events["arr:dwjoin"] = [ev("arr", 0, "arr_twr", tw), ev("arr", 1, "arr_mid", tw), ev("arr", dj["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        events["arr:extend"] = [ev("arr", 0, "arr_twr", tw), ev("arr", ext["mid"], "arr_ext", tw), ev("arr", ext["mid"] + 1, "arr_ext2", tw),
                                ev("arr", ext["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        events["arr:spacing360"] = [ev("arr", 0, "arr_twr", tw), ev("arr", 1, "arr_360", tw), ev("arr", s360["mid"], "arr_mid", tw),
                                    ev("arr", s360["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        xm, bs = V["crossmid"], V["base"]
        if ap["class"] not in ("B", "C"):   # no overflying an airline airport at pattern altitude + 500
            events["arr:crossmid"] = [ev("arr", 0, "arr_xmid", tw), ev("arr", xm["mid"], "arr_mid", tw), ev("arr", xm["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        events["arr:base"] = [ev("arr", 0, "arr_base", tw), ev("arr", 1, "arr_base2", tw), ev("arr", bs["exit"] - 1, "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
        events["arr:follow"] = [ev("arr", 0, "arr_seq", tw), ev("arr", idx["mid"], "arr_mid", tw), ev("arr", idx["exit"], "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
    else:
        ct = "CTAF"
        si, e45 = V["straightin"], V["entry45"]
        events["arr:straightin"] = [ev("arr", 0, "ctaf_si", ct), ev("arr", si["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
        dj = V["dwjoin"]
        events["arr:dwjoin"] = [ev("arr", 0, "ctaf_in", ct), ev("arr", 1, "ctaf_down", ct), ev("arr", dj["final"] - 1, "ctaf_base", ct),
                                ev("arr", dj["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
        xm = V["crossmid"]
        events["arr:crossmid"] = [ev("arr", 0, "ctaf_xmid", ct), ev("arr", 3, "ctaf_down", ct), ev("arr", xm["final"] - 1, "ctaf_base", ct),
                                  ev("arr", xm["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
        events["arr:entry45"] = [ev("arr", 0, "ctaf_in45", ct), ev("arr", 1, "ctaf_down", ct), ev("arr", e45["final"] - 1, "ctaf_base", ct),
                                 ev("arr", e45["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
    return {**{k: p[k] for k in ("out", "dep", "arr", "in", "loop", "ovf", "final", "wait", "conflict")},
            "td": p["final"] + 2, "down": p["down"], "mid": p.get("mid", 3), "fleet": FLEET, "events": events, "center": ap["center"],
            "arr_variants": {k: {"arr": v["arr"], "final": v["final"], "exit": v["exit"], **({"mid": v["mid"]} if "mid" in v else {})}
                             for k, v in V.items()}}


import random as _rnd  # noqa: E402


def traffic_lines(ap: dict, key: str, ac: dict, give_way: bool, gnd_words: str, ctx: Optional[dict] = None) -> list:
    ctx = ctx or {}
    fl = ctx.get("flavor") or "full"
    st = arr_start_words(ap, fl, ctx.get("nm"))
    dirw = ctx.get("dir") or st["dir"]
    # first-contact position: "ten miles west" / "nine miles northeast, over Hansen Dam" (a landmark only now and then)
    POS = f"{st['nm']} miles {dirw}" + (f", approaching {st['lm']}" if st["lm"] and _rnd.random() < 0.5 else "")
    ALT, XALT = st["alt"], st["xalt"] or alt_words(ap["pattern_alt_ft"] + 500)
    A, R, L = ap["atc_name"], rwy_words(ap["runway"]), ap["atis_letter"]
    T, C = ac["type"], ac["words"]
    S = " ".join(C.split()[-2:])                      # abbreviated callsign after first contact
    t = f"{A} traffic"
    w = wind_words(ap)
    x = ap.get("exit_twy") or ("Delta" if ap["icao"] == "KVNY" else "Alpha")
    VIA, IN, LANE = ap.get("taxi_via", "Alpha"), ap.get("in_via", "Alpha"), ap.get("lane", "Alpha")
    LP, XT = ap.get("pattern", "left"), ap.get("exit_turn", "left")
    LP_ = LP.capitalize()
    bc = ap.get("class") in ("B", "C")
    fq = ap["frequencies"]
    depw = freq_words(fq.get("Departure", fq.get("Approach", "")))
    P, G = "pilot", "atc"
    m = {
        "dep_gnd": [[(P, f"{A} Ground, {T} {C}, at the ramp with information {L}, request taxi for VFR departure."),
                     (G, f"{T} {S}, {A} Ground, runway {R}, taxi via {VIA}, hold short runway {R}."),
                     (P, f"Runway {R}, taxi via {VIA}, hold short, {S}.")],
                    [(P, f"Ground, {T} {C}, VFR to the north with {L}, ready to taxi."),
                     (G, f"{T} {S}, runway {R}, taxi via {VIA}."),
                     (P, f"{VIA} to {R}, {S}.")]],
        "dep_gnd_err": [[(P, f"{A} Ground, {T} {C}, at the ramp with {L}, request taxi."),
                         (G, f"{T} {S}, runway {R}, taxi via Alpha, hold short of Alpha three."),
                         (P, f"Runway {R} via Alpha, cross Alpha three, {S}."),
                         (G, f"{T} {S}, negative, hold short of Alpha three."),
                         (P, f"Hold short of Alpha three, {S}.")]],
        "dep_gnd_int": [[(P, f"{A} Ground, {T} {C}, at the ramp with {L}, request departure from Alpha three."),
                         (G, f"{T} {S}, runway {R} at Alpha three, taxi via Alpha."),
                         (P, f"Runway {R} at Alpha three via Alpha, {S}.")]],
        "dep_gnd_cross": [[(P, f"{A} Ground, {T} {C}, at the ramp with {L}, request taxi."),
                           (G, f"{T} {S}, runway one six left, taxi via Alpha, hold short of runway one six right at Charlie."),
                           (P, f"Hold short one six right at Charlie, {S}.")]],
        "gnd_cross": [[(G, f"{T} {S}, cross runway one six right at Charlie, hold short runway one six left."),
                       (P, f"Cross one six right, hold short one six left, {S}.")]],
        "gnd_prog": [[(P, f"{A} Ground, {T} {C}, new to the airport, at the self serve, request progressive taxi to runway {R}."),
                      (G, f"{T} {S}, runway {R}, turn right out of parking, then left on Alpha."),
                      (P, f"Right out of parking, left on Alpha, {S}.")],
                     [(P, f"Ground, {T} {C}, request taxi to the self serve fuel, then departure."),
                      (G, f"{T} {S}, taxi to the fuel via Alpha, advise when ready."),
                      (P, f"Fuel via Alpha, {S}.")]],
        "gnd_prog2": [[(G, f"{T} {S}, hold position, give way to the Cherokee exiting at {x}."),
                       (P, f"Holding position, {S}."),
                       (G, f"{T} {S}, continue taxi via Alpha."),
                       (P, f"Continue via Alpha, {S}.")]],
        "gnd_hold": [[(G, f"{T} {S}, hold position, give way to the taxiing traffic on {LANE}."), (P, f"Holding position, {S}.")]],
        "gnd_resume_in": [[(G, f"{T} {S}, continue taxi to parking via {IN}."), (P, f"Continue to parking, {S}.")]],
        "gnd_hold_out": [[(G, f"{T} {S}, hold position, give way to the aircraft taxiing in on {LANE}."), (P, f"Holding position, {S}.")]],
        "gnd_resume_out": [[(G, f"{T} {S}, continue taxi via {VIA}, hold short runway {R}."), (P, f"Continue via {VIA}, hold short {R}, {S}.")]],
        "twr_hold": [[(P, f"{A} Tower, {T} {C}, holding short runway {R}, ready for departure."),
                      (G, f"{T} {S}, hold short runway {R}, traffic on final."), (P, f"Holding short {R}, {S}.")],
                     [(P, f"{A} Tower, {T} {C}, ready for departure runway {R}."),
                      (G, f"{T} {S}, hold short runway {R}, landing traffic."), (P, f"Holding short, {S}.")]],
        "twr_hold_dep": [[(P, f"{A} Tower, {T} {C}, holding short runway {R}, ready for departure."),
                          (G, f"{T} {S}, hold short runway {R}, number two, traffic departing."), (P, f"Holding short {R}, {S}.")]],
        "twr_cancel_tko": [[(G, f"{T} {S}, hold position, cancel takeoff clearance, traffic on short final."), (P, f"Holding position, {S}.")],
                           [(G, f"{T} {S}, takeoff clearance cancelled, hold short runway {R}, landing traffic."), (P, f"Holding short {R}, {S}.")]],
        "dep_twr_hw": [[(G, f"{T} {S}, wind {w}, runway {R}, cleared for takeoff."), (P, f"Cleared for takeoff runway {R}, {S}.")]],
        "dep_monitor": [[(G, f"{T} {S}, monitor Tower one one niner point three." if ap["icao"] == "KVNY" else f"{T} {S}, monitor Tower."),
                         (P, f"Monitor Tower, {S}.")]],
        "dep_twr": [[(P, f"{A} Tower, {T} {C}, holding short runway {R}, ready for departure."),
                     (G, f"{T} {S}, {A} Tower, wind {w}, runway {R}, cleared for takeoff."),
                     (P, f"Cleared for takeoff runway {R}, {S}.")],
                    [(P, f"Tower, {T} {C}, ready at {R}, VFR northbound."),
                     (G, f"{T} {S}, runway {R}, cleared for takeoff, right turn approved."),
                     (P, f"Cleared for takeoff {R}, right turn, {S}.")]],
        "dep_twr_int": [[(P, f"{A} Tower, {T} {C}, at Alpha three, ready for departure."),
                         (G, f"{T} {S}, runway {R} at Alpha three, cleared for takeoff."),
                         (P, f"Runway {R} at Alpha three, cleared for takeoff, {S}.")]],
        "dep_luaw": [[(P, f"{A} Tower, {T} {C}, holding short one six left, ready."),
                      (G, f"{T} {S}, runway one six left, line up and wait, traffic landing one six right."),
                      (P, f"Line up and wait one six left, {S}."),
                      (G, f"{T} {S}, wind {w}, runway one six left, cleared for takeoff."),
                      (P, f"Cleared for takeoff, {S}.")]],
        "dep_fca": ([[(G, f"{T} {S}, contact departure {depw}."), (P, f"Departure {depw}, {S}.")]] if bc else
                    [[(P, f"{A} Tower, {T} {S}, request frequency change."), (G, f"{T} {S}, frequency change approved."), (P, f"Good day, {S}.")]]),
        "arr_twr": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound for landing with information {L}."),
                     (G, f"{T} {S}, {A} Tower, enter {LP} downwind runway {R}, report midfield."),
                     (P, f"{LP_} downwind {R}, report midfield, {S}.")],
                    [(P, f"{A} Tower, {T} {C}, {POS} at {ALT}, landing with {L}."),
                     (G, f"{T} {S}, {A} Tower, make {LP} traffic runway {R}, report midfield downwind."),
                     (P, f"{LP_} traffic {R}, report midfield, {S}.")],
                    [(P, f"Tower, {T} {C}, {POS}, inbound full stop with {L}."),
                     (G, f"{T} {S}, {A} Tower, enter {LP} downwind runway {R}, report midfield, wind {w}."),
                     (P, f"{LP_} downwind {R}, report midfield, {S}.")],
                    [(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, with information {L}, request full stop."),
                     (G, f"{T} {S}, {A} Tower, proceed inbound, enter {LP} downwind runway {R}, report midfield."),
                     (P, f"Enter {LP} downwind {R}, report midfield, {S}.")]],
        "arr_saya": [[(P, f"{A} Tower, {T} {C}, {POS}, inbound with {L}."),
                      (G, "Station calling, you were blocked, say again."),
                      (P, f"{A} Tower, {T} {C}, {st['nm']} miles {dirw}, {ALT}, inbound for landing with {L}."),
                      (G, f"{T} {S}, enter {LP} downwind runway {R}, report midfield."),
                      (P, f"{LP_} downwind {R}, {S}.")],
                     [(P, f"{A} Tower, {T} {C}, {st['nm']} miles..."),
                      (G, f"Aircraft calling {A} Tower, say again your callsign."),
                      (P, f"{T} {C}, {POS}, {ALT}, landing with {L}."),
                      (G, f"{T} {S}, make {LP} traffic runway {R}, report midfield."),
                      (P, f"{LP_} traffic {R}, {S}.")]],
        "arr_xmid": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound for landing with information {L}."),
                      (G, f"{T} {S}, {A} Tower, cross midfield at or above {XALT}, enter {LP} downwind runway {R}, report midfield."),
                      (P, f"Cross midfield at or above {XALT}, {LP} downwind {R}, {S}.")],
                     [(P, f"{A} Tower, {T} {C}, {POS} at {ALT}, landing with {L}."),
                      (G, f"{T} {S}, {A} Tower, cross over the field at or above {XALT}, join {LP} downwind runway {R}, report midfield."),
                      (P, f"Over the field at or above {XALT}, join {LP} downwind {R}, {S}.")]],
        "arr_base": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound for landing with information {L}."),
                      (G, f"{T} {S}, {A} Tower, make {LP} base runway {R}, report two mile base."),
                      (P, f"{LP_} base {R}, report two mile base, {S}.")],
                     [(P, f"{A} Tower, {T} {C}, {POS}, with {L}, request {LP} base entry runway {R}."),
                      (G, f"{T} {S}, {A} Tower, {LP} base approved runway {R}, report two mile base."),
                      (P, f"{LP_} base, report two mile base, {S}.")]],
        "arr_base2": [[(P, f"{A} Tower, {T} {S}, two mile {LP} base runway {R}."), (G, f"{T} {S}, runway {R}, cleared to land."),
                       (P, f"Cleared to land {R}, {S}.")],
                      [(P, f"{T} {S}, two mile base."), (G, f"{T} {S}, wind {w}, runway {R}, cleared to land."),
                       (P, f"Cleared to land {R}, {S}.")]],
        "arr_ext_dep": [[(G, f"{T} {S}, extend downwind, I'll call your base, traffic departing."), (P, f"Extend downwind, {S}.")],
                        [(G, f"{T} {S}, extend your downwind for departing traffic, I'll call your base."), (P, f"Extending downwind, {S}.")],
                        [(G, f"{T} {S}, extend downwind, I have a departure off runway {R} ahead of you, I'll call your base."),
                         (P, f"Extending downwind, wait for your call, {S}.")]],
        "arr_base_now": [[(G, f"{T} {S}, turn base now, runway {R}, cleared to land."), (P, f"Turning base, cleared to land, {S}.")],
                         [(G, f"{T} {S}, turn base now, departing traffic is airborne."), (P, f"Turning base, {S}.")]],
        "arr_tg": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, request closed traffic for touch and go's."),
                    (G, f"{T} {S}, enter {LP} downwind runway {R}, report midfield."),
                    (P, f"{LP_} downwind {R}, {S}.")]],
        "arr_option": [[(P, f"{T} {S}, midfield {LP} downwind."), (G, f"{T} {S}, runway {R}, cleared for the option."), (P, f"Cleared for the option {R}, {S}.")]],
        "arr_follow": [[(G, f"{T} {S}, extend downwind, I'll call your base."), (P, f"Extend downwind, {S}.")]],
        "arr_mid": [[(P, f"{A} Tower, {T} {S}, midfield {LP} downwind."), (G, f"{T} {S}, runway {R}, cleared to land."), (P, f"Cleared to land {R}, {S}.")],
                    [(P, f"{T} {S}, midfield."), (G, f"{T} {S}, runway {R}, cleared to land."),
                     (P, f"Cleared to land {R}, {S}.")]],
        "arr_ga": [[(G, f"{T} {S}, go around, runway not clear."), (P, f"Going around, {S}."),
                    (G, f"{T} {S}, make {LP} traffic, reenter downwind runway {R}.")]],
        "arr_ga2": [[(P, f"{T} {S}, {LP} downwind again."), (G, f"{T} {S}, runway {R}, cleared to land."), (P, f"Cleared to land, {S}.")]],
        "arr_si": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound straight-in runway {R} with information {L}."),
                    (G, f"{T} {S}, {A} Tower, make straight-in runway {R}, report three mile final, wind {w}."),
                    (P, f"Straight-in {R}, report three mile final, {S}.")]],
        "arr_si3": [[(P, f"{A} Tower, {T} {S}, three mile final runway {R}."), (G, f"{T} {S}, runway {R}, cleared to land, wind {w}."),
                     (P, f"Cleared to land {R}, {S}.")]],
        "arr_45": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound for landing with information {L}."),
                    (G, f"{T} {S}, {A} Tower, make a forty five entry to {LP} downwind runway {R}, report midfield."),
                    (P, f"Forty five to {LP} downwind {R}, report midfield, {S}.")],
                   [(P, f"{A} Tower, {T} {C}, {POS} at {ALT}, landing with {L}."),
                    (G, f"{T} {S}, {A} Tower, enter {LP} downwind runway {R} on the forty five, report midfield."),
                    (P, f"Forty five entry, {LP} downwind {R}, {S}.")]],
        "arr_ext": [[(P, f"{A} Tower, {T} {S}, midfield {LP} downwind."), (G, f"{T} {S}, extend your downwind, I'll call your base."),
                     (P, f"Extending downwind, {S}.")]],
        "arr_ext2": [[(G, f"{T} {S}, turn base now, runway {R}, cleared to land."), (P, f"Turning base, cleared to land {R}, {S}.")]],
        "arr_360": [[(G, f"{T} {S}, make a left three sixty for spacing, report midfield downwind."),
                     (P, f"Left three sixty, report midfield downwind, {S}.")]],
        "arr_seq": [[(P, f"{A} Tower, {T} {C}, {POS}, {ALT}, inbound for landing with information {L}."),
                     (G, f"{T} {S}, {A} Tower, number two, follow the {ctx.get('ref_type') or 'traffic'} "
                         f"{('on ' + ctx['ref_leg']) if ctx.get('ref_leg') else 'ahead'}, report traffic in sight."),
                     (P, f"Traffic in sight, will follow, {S}.")]],
        "ctaf_si": [[(P, f"{t}, {T} {C}, {POS}, inbound straight-in runway {R}, {A}.")]],
        "arr_exit": [[(G, f"{T} {S}, turn {XT} at {x}, contact Ground {gnd_words}."), (P, f"{XT.capitalize()} at {x}, Ground {gnd_words}, {S}.")],
                     [(G, f"{T} {S}, turn off when able, contact Ground {gnd_words}."), (P, f"Ground {gnd_words}, {S}.")]],
        "arr_gnd": [[(P, f"{A} Ground, {T} {C}, clear of runway {R} at {x}, taxi to parking."),
                     (G, f"{T} {S}, hold position, give way to the departing traffic on {LANE}, then taxi to parking." if give_way
                      else f"{T} {S}, taxi to parking via {IN}."),
                     (P, f"Holding position, then parking, {S}." if give_way else f"Parking via {IN}, {S}.")]],
        "ovf_req": [[(P, f"{A} Tower, {T} {C}, five miles east, three thousand five hundred, request transition to the west."),
                     (G, f"{T} {S}, transition approved, remain at or above three thousand five hundred, report clear of the class delta."),
                     (P, f"Transition approved, at or above three thousand five hundred, {S}.")],
                    [(P, f"{A} Tower, {T} {C}, request transition westbound."),
                     (G, f"{T} {S}, remain outside the class delta, I'll call you back."),
                     (P, f"Remaining outside, {S}.")]],
        "ovf_fca": [[(P, f"{T} {S}, clear of the class delta to the west."), (G, f"{T} {S}, frequency change approved."), (P, f"Good day, {S}.")]],
        "ctaf_taxi": [[(P, f"{t}, {T} {C}, taxiing from the ramp to runway {R}, {A}.")]],
        "ctaf_dep": [[(P, f"{t}, {T} {C}, departing runway {R}, departing the area to the west, {A}.")]],
        "ctaf_wait": [[(P, f"{t}, {T} {C}, holding short runway {R}, will wait for the traffic on long final, {A}.")]],
        "ctaf_in": [[(P, f"{t}, {T} {C}, {POS}, {ALT}, inbound for landing, will enter {LP} downwind runway {R}, {A}.")],
                    [(P, f"{t}, {T} {C}, {POS}, landing {A}, will join the {LP} downwind for runway {R}, {A}.")]],
        "ctaf_xmid": [[(P, f"{t}, {T} {C}, {POS}, will cross midfield at {XALT} for {LP} downwind runway {R}, {A}.")]],
        "ctaf_in45": [[(P, f"{t}, {T} {C}, {POS}, will enter on the forty five for {LP} downwind runway {R}, {A}.")],
                      [(P, f"{t}, {T} {C}, {POS}, {ALT}, inbound, forty five entry {LP} downwind runway {R}, {A}.")]],
        "ctaf_down": [[(P, f"{t}, {T} {S}, {LP} downwind runway {R}, {A}.")], [(P, f"{t}, {T} {S}, midfield {LP} downwind {R}, full stop, {A}.")]],
        "ctaf_follow": [[(P, f"{t}, {T} {S}, {LP} downwind runway {R}, I have the traffic on base in sight, I'll follow, {A}.")]],
        "ctaf_base": [[(P, f"{t}, {T} {S}, {LP} base runway {R}, {A}.")], [(P, f"{t}, {T} {S}, turning {LP} base {R}, {A}.")]],
        "ctaf_final": [[(P, f"{t}, {T} {S}, final runway {R}, full stop, {A}.")]],
        "ctaf_tg": [[(P, f"{t}, {T} {S}, final runway {R}, touch and go, {A}.")]],
        "ctaf_clear": [[(P, f"{t}, {T} {S}, clear of runway {R}, taxiing to the ramp, {A}.")]],
        "ctaf_ovf": [[(P, f"{t}, {T} {C}, five miles east at three thousand, overflying the field westbound, {A}.")]],
    }
    return _rnd.choice(m[key])
