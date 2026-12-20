"""ATC Trainer airports + scenarios (Phase 1: KVNY, KOSU, KVTA).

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


_W = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "niner", "L": "left", "R": "right", "C": "center"}


def rwy_words(r: str) -> str:
    return " ".join(_W.get(c, c) for c in r)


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
        layers.append({"name": f"{k}_sat", "file": f"{k}_sat.jpg", "kind": "aerial", "label": "Vista aérea (KVTA no tiene diagrama FAA)", "bounds": t["sat"], "min_zoom": 14, "max_zoom": 99})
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
        "runways": [],
        "charts": _charts("KVTA", [
            {"name": "kvta_rnav27", "file": "kvta_rnav27.png", "kind": "approach", "label": "Aproximación FAA RNAV (GPS) 27"},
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


KVNY, KOSU, KVTA = AIRPORTS["KVNY"], AIRPORTS["KOSU"], AIRPORTS["KVTA"]
SCENARIOS = {}
for _s in [
    _departure_scenario("vfr_departure_classd", KVNY, VNY_GROUND_ROUTE, "Alpha, cruzando la 16R",
                        "Alpha and Charlie, cross runway one six right, hold short runway one six left", 5),
    _arrival_scenario("vfr_arrival_classd", KVNY, VNY_ARRIVAL_ROUTE, ("ten miles east", "10 millas al este"), VNY_TRAFFIC, "kvny_ils16r", 12),
    _departure_scenario("kosu_departure", KOSU, OSU_GROUND_ROUTE, "Alpha",
                        "Alpha, hold short runway two seven left", 5),
    _arrival_scenario("kosu_arrival", KOSU, OSU_ARRIVAL_ROUTE, ("ten miles southwest", "10 millas al suroeste"), [], "kosu_ad", 12),
    _ctaf_scenario(KVTA),
]:
    SCENARIOS[_s["id"]] = _s
SCENARIOS["flight_following"] = {
    "id": "flight_following", "airport_icao": "KVNY", "name": "Flight Following (VFR)",
    "objective": "Solicitar y mantener seguimiento de tránsito.", "operation": "En ruta",
    "environment": "Diurno, VMC", "difficulty": "Intermedio", "est_minutes": 8, "playable": False,
}
for _s in SCENARIOS.values():
    _s["airport"] = AIRPORTS[_s["airport_icao"]]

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
    return {
        "Ground": [
            ex("N32V", "p1", "taxi",
               ("pilot", f"{a} Ground, Skyhawk three two victor, at the ramp, request taxi for VFR departure."),
               ("atc", f"Skyhawk three two victor, {a} Ground, runway {r}, taxi via Alpha, hold short runway {r}."),
               ("pilot", f"Runway {r}, taxi via Alpha, hold short, Skyhawk three two victor.")),
            ex("N84T", "p2", "parking",
               ("pilot", f"{a} Ground, Cherokee eight four tango, clear of runway {r}, taxi to parking."),
               ("atc", "Cherokee eight four tango, taxi to parking via Alpha."),
               ("pilot", "Alpha to parking, eight four tango.")),
            ex("N55G", "p5", "taxi",
               ("pilot", f"{a} Ground, Cirrus five five golf, at the ramp with information {ap['atis_letter']}, ready to taxi."),
               ("atc", f"Cirrus five five golf, runway {r}, taxi via Alpha."),
               ("pilot", f"Runway {r} via Alpha, five five golf.")),
        ],
        "Tower": [
            ex("N71D", "p3", "inbound",
               ("pilot", f"{a} Tower, Bonanza seven one delta, ten miles out, two thousand five hundred, inbound for landing with information {ap['atis_letter']}."),
               ("atc", f"Bonanza seven one delta, {a} Tower, enter left downwind runway {r}, report midfield."),
               ("pilot", f"Left downwind runway {r}, report midfield, seven one delta.")),
            ex("N84T", "p2", "departing",
               ("atc", f"Cherokee eight four tango, runway {r}, cleared for takeoff."),
               ("pilot", f"Cleared for takeoff runway {r}, eight four tango.")),
            ex("N29K", "p4", "pattern",
               ("pilot", f"{a} Tower, Archer two niner kilo, midfield left downwind."),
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
    out["entry45"] = {"arr": [s_pt, arr[j]] + arr[j + 1:], "final": fin - off, "exit": ex - off}
    # Join the downwind from behind (along its line), coming from the opposite side of the airport
    b2 = (hdw + 180) % 360
    out["dwjoin"] = {"arr": [_off(arr[j], b2, 9.5, alt_ft=2500, spd_kt=110, hdg=int(hdw), label="10 mi (viento en cola)"), arr[j]] + arr[j + 1:],
                     "final": fin - off, "exit": ex - off}
    if towered:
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


def arr_dir_words(ap: dict, flavor: str) -> str:
    path = arrival_variants(ap["icao"], ap["towered"]).get(flavor, {}).get("arr") or _PLAN_PATHS[ap["icao"]]["arr"]
    return _COMPASS[int(((_brg(ap["center"], path[0]) + 22.5) % 360) // 45)]



def traffic_plan(ap: dict) -> dict:
    p = _PLAN_PATHS[ap["icao"]]
    lib = _TOWERED if ap["towered"] else _CTAF
    if ap["icao"] != "KVNY":
        lib = {k: v for k, v in lib.items() if k not in ("dep:cross", "dep:luaw")}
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
        events["arr:follow"] = [ev("arr", 0, "arr_seq", tw), ev("arr", idx["mid"], "arr_mid", tw), ev("arr", idx["exit"], "arr_exit", tw), ev("in", 0, "arr_gnd", gd)]
    else:
        ct = "CTAF"
        si, e45 = V["straightin"], V["entry45"]
        events["arr:straightin"] = [ev("arr", 0, "ctaf_si", ct), ev("arr", si["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
        dj = V["dwjoin"]
        events["arr:dwjoin"] = [ev("arr", 0, "ctaf_in", ct), ev("arr", 1, "ctaf_down", ct), ev("arr", dj["final"] - 1, "ctaf_base", ct),
                                ev("arr", dj["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
        events["arr:entry45"] = [ev("arr", 0, "ctaf_in45", ct), ev("arr", 1, "ctaf_down", ct), ev("arr", e45["final"] - 1, "ctaf_base", ct),
                                 ev("arr", e45["final"], "ctaf_final", ct), ev("in", 0, "ctaf_clear", ct)]
    return {**{k: p[k] for k in ("out", "dep", "arr", "in", "loop", "ovf", "final", "wait", "conflict")},
            "td": p["final"] + 2, "down": p["down"], "fleet": FLEET, "events": events, "center": ap["center"],
            "arr_variants": {k: {"arr": v["arr"], "final": v["final"], "exit": v["exit"]} for k, v in V.items()}}


import random as _rnd  # noqa: E402


def traffic_lines(ap: dict, key: str, ac: dict, give_way: bool, gnd_words: str, ctx: Optional[dict] = None) -> list:
    ctx = ctx or {}
    dirw = ctx.get("dir") or arr_dir_words(ap, "full")
    A, R, L = ap["atc_name"], rwy_words(ap["runway"]), ap["atis_letter"]
    T, C = ac["type"], ac["words"]
    S = " ".join(C.split()[-2:])                      # abbreviated callsign after first contact
    t = f"{A} traffic"
    w = wind_words(ap)
    x = "Delta" if ap["icao"] == "KVNY" else "Alpha"
    P, G = "pilot", "atc"
    m = {
        "dep_gnd": [[(P, f"{A} Ground, {T} {C}, at the ramp with information {L}, request taxi for VFR departure."),
                     (G, f"{T} {S}, {A} Ground, runway {R}, taxi via Alpha, hold short runway {R}."),
                     (P, f"Runway {R}, taxi via Alpha, hold short, {S}.")],
                    [(P, f"Ground, {T} {C}, VFR to the north with {L}, ready to taxi."),
                     (G, f"{T} {S}, runway {R}, taxi via Alpha."),
                     (P, f"Alpha to {R}, {S}.")]],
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
        "gnd_hold": [[(G, f"{T} {S}, hold position, give way to the taxiing traffic on Alpha."), (P, f"Holding position, {S}.")]],
        "gnd_resume_in": [[(G, f"{T} {S}, continue taxi to parking via Alpha."), (P, f"Continue to parking, {S}.")]],
        "gnd_hold_out": [[(G, f"{T} {S}, hold position, give way to the aircraft taxiing in on Alpha."), (P, f"Holding position, {S}.")]],
        "gnd_resume_out": [[(G, f"{T} {S}, continue taxi via Alpha, hold short runway {R}."), (P, f"Continue via Alpha, hold short {R}, {S}.")]],
        "twr_hold": [[(P, f"{A} Tower, {T} {C}, holding short runway {R}, ready for departure."),
                      (G, f"{T} {S}, hold short runway {R}, traffic on final."), (P, f"Holding short {R}, {S}.")]],
        "twr_hold_dep": [[(P, f"{A} Tower, {T} {C}, holding short runway {R}, ready for departure."),
                          (G, f"{T} {S}, hold short runway {R}, number two, traffic departing."), (P, f"Holding short {R}, {S}.")]],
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
        "dep_fca": [[(P, f"{A} Tower, {T} {S}, request frequency change."), (G, f"{T} {S}, frequency change approved."), (P, f"Good day, {S}.")]],
        "arr_twr": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, two thousand five hundred, inbound for landing with information {L}."),
                     (G, f"{T} {S}, {A} Tower, enter left downwind runway {R}, report midfield."),
                     (P, f"Left downwind {R}, report midfield, {S}.")],
                    [(P, f"Tower, {T} {C}, one zero miles, inbound full stop with {L}."),
                     (G, f"{T} {S}, make left traffic runway {R}, report midfield downwind."),
                     (P, f"Left traffic {R}, {S}.")]],
        "arr_saya": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, inbound with {L}."),
                      (G, "Station calling, you were blocked, say again."),
                      (P, f"{A} Tower, {T} {C}, ten miles {dirw}, two thousand five hundred, inbound for landing with {L}."),
                      (G, f"{T} {S}, enter left downwind runway {R}, report midfield."),
                      (P, f"Left downwind {R}, {S}.")]],
        "arr_tg": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, request closed traffic for touch and go's."),
                    (G, f"{T} {S}, enter left downwind runway {R}, report midfield."),
                    (P, f"Left downwind {R}, {S}.")]],
        "arr_option": [[(P, f"{T} {S}, midfield left downwind."), (G, f"{T} {S}, runway {R}, cleared for the option."), (P, f"Cleared for the option {R}, {S}.")]],
        "arr_follow": [[(G, f"{T} {S}, extend downwind, I'll call your base."), (P, f"Extend downwind, {S}.")]],
        "arr_mid": [[(P, f"{A} Tower, {T} {S}, midfield left downwind."), (G, f"{T} {S}, runway {R}, cleared to land."), (P, f"Cleared to land {R}, {S}.")],
                    [(P, f"{T} {S}, midfield."), (G, f"{T} {S}, runway {R}, cleared to land."),
                     (P, f"Cleared to land {R}, {S}.")]],
        "arr_ga": [[(G, f"{T} {S}, go around, runway not clear."), (P, f"Going around, {S}."),
                    (G, f"{T} {S}, make left traffic, reenter downwind runway {R}.")]],
        "arr_ga2": [[(P, f"{T} {S}, left downwind again."), (G, f"{T} {S}, runway {R}, cleared to land."), (P, f"Cleared to land, {S}.")]],
        "arr_si": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, inbound straight-in runway {R} with information {L}."),
                    (G, f"{T} {S}, {A} Tower, make straight-in runway {R}, report three mile final, wind {w}."),
                    (P, f"Straight-in {R}, report three mile final, {S}.")]],
        "arr_si3": [[(P, f"{A} Tower, {T} {S}, three mile final runway {R}."), (G, f"{T} {S}, runway {R}, cleared to land, wind {w}."),
                     (P, f"Cleared to land {R}, {S}.")]],
        "arr_45": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, inbound for landing with information {L}."),
                    (G, f"{T} {S}, {A} Tower, make a forty five entry to left downwind runway {R}, report midfield."),
                    (P, f"Forty five to left downwind {R}, report midfield, {S}.")]],
        "arr_ext": [[(P, f"{A} Tower, {T} {S}, midfield left downwind."), (G, f"{T} {S}, extend your downwind, I'll call your base."),
                     (P, f"Extending downwind, {S}.")]],
        "arr_ext2": [[(G, f"{T} {S}, turn base now, runway {R}, cleared to land."), (P, f"Turning base, cleared to land {R}, {S}.")]],
        "arr_360": [[(G, f"{T} {S}, make a left three sixty for spacing, report midfield downwind."),
                     (P, f"Left three sixty, report midfield downwind, {S}.")]],
        "arr_seq": [[(P, f"{A} Tower, {T} {C}, ten miles {dirw}, inbound for landing with information {L}."),
                     (G, f"{T} {S}, {A} Tower, number two, follow the {ctx.get('ref_type') or 'traffic'} "
                         f"{('on ' + ctx['ref_leg']) if ctx.get('ref_leg') else 'ahead'}, report traffic in sight."),
                     (P, f"Traffic in sight, will follow, {S}.")]],
        "ctaf_si": [[(P, f"{t}, {T} {C}, ten miles {dirw}, inbound straight-in runway {R}, {A}.")]],
        "arr_exit": [[(G, f"{T} {S}, turn left at {x}, contact Ground {gnd_words}."), (P, f"Left at {x}, Ground {gnd_words}, {S}.")],
                     [(G, f"{T} {S}, turn off when able, contact Ground {gnd_words}."), (P, f"Ground {gnd_words}, {S}.")]],
        "arr_gnd": [[(P, f"{A} Ground, {T} {C}, clear of runway {R} at {x}, taxi to parking."),
                     (G, f"{T} {S}, hold position, give way to the departing traffic on Alpha, then taxi to parking." if give_way
                      else f"{T} {S}, taxi to parking via Alpha."),
                     (P, f"Holding position, then parking, {S}." if give_way else f"Parking via Alpha, {S}.")]],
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
        "ctaf_in": [[(P, f"{t}, {T} {C}, ten miles south, inbound for landing, will enter left downwind runway {R}, {A}.")]],
        "ctaf_in45": [[(P, f"{t}, {T} {C}, eight miles northeast, will enter on the forty five for left downwind runway {R}, {A}.")]],
        "ctaf_down": [[(P, f"{t}, {T} {S}, left downwind runway {R}, {A}.")]],
        "ctaf_follow": [[(P, f"{t}, {T} {S}, left downwind runway {R}, I have the Skyhawk on base in sight, I'll follow him, {A}.")]],
        "ctaf_base": [[(P, f"{t}, {T} {S}, left base runway {R}, {A}.")]],
        "ctaf_final": [[(P, f"{t}, {T} {S}, final runway {R}, full stop, {A}.")]],
        "ctaf_tg": [[(P, f"{t}, {T} {S}, final runway {R}, touch and go, {A}.")]],
        "ctaf_clear": [[(P, f"{t}, {T} {S}, clear of runway {R}, taxiing to the ramp, {A}.")]],
        "ctaf_ovf": [[(P, f"{t}, {T} {C}, five miles east at three thousand, overflying the field westbound, {A}.")]],
    }
    return _rnd.choice(m[key])
