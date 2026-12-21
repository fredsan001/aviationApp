"""One-off builder for the offline ATC Trainer chart packs.

Stitches FAA VFR Sectional / Terminal (TAC) tiles (and aerial imagery for airports
without an FAA airport diagram) into single Web-Mercator images, renders FAA d-TPP
PDFs, and writes exact geo bounds to charts.json.  Re-run on a new FAA cycle:
    python build_charts.py 2612            # every airport
    python build_charts.py 2612 KCMH KCVG  # only these (the others keep their entry in charts.json)
"""
import io
import json
import math
import os
import sys
import urllib.request

import pymupdf
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
ARCGIS = "https://tiles.arcgis.com/tiles/ssFJjBXIUyZDrSYZ/arcgis/rest/services"
IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
CYCLE = sys.argv[1] if len(sys.argv) > 1 else "2612"
ONLY = [a.upper() for a in sys.argv[2:]]

AIRPORTS = {
    "KVNY": {"lat": 34.2098, "lon": -118.4898, "tac": True, "sat": False,
             "pdfs": {}},  # kvny_ad / kvny_ils16r already rendered
    "KOSU": {"lat": 40.0795, "lon": -83.0732, "tac": False, "sat": False,
             "pdfs": {"kosu_ad": "05387AD", "kosu_rnav27l": "05387R27L"}},
    "KVTA": {"lat": 40.0247, "lon": -82.4618, "tac": False, "sat": True,
             "pdfs": {"kvta_rnav27": "05536R27"}},
    "KCMH": {"lat": 39.9980, "lon": -82.8919, "tac": False, "sat": True, "sat_span": (0.030, 0.012),
             "pdfs": {"kcmh_ad": ("00094AD", 270), "kcmh_ils28l": "00094IL28L"}},  # AD printed with north to the left
    "KCVG": {"lat": 39.0488, "lon": -84.6678, "tac": True, "sat": True, "sat_span": (0.032, 0.022),
             "pdfs": {"kcvg_ad": "00655AD", "kcvg_ils36c": "00655IL36C"}},
}


def tx(lon, z):
    return (lon + 180) / 360 * 2 ** z


def ty(lat, z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z


def x2lon(x, z):
    return x / 2 ** z * 360 - 180


def y2lat(y, z):
    n = math.pi * (1 - 2 * y / 2 ** z)
    return math.degrees(math.atan(math.sinh(n)))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def stitch(base, z, lat, lon, dlon, dlat, out, quality=82):
    x0, x1 = int(tx(lon - dlon, z)), int(tx(lon + dlon, z))
    y0, y1 = int(ty(lat + dlat, z)), int(ty(lat - dlat, z))
    img = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256), (255, 255, 255))
    filled = 0
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            try:
                t = Image.open(io.BytesIO(fetch(f"{base}/tile/{z}/{y}/{x}"))).convert("RGBA")
                bg = Image.new("RGBA", t.size, (255, 255, 255, 255))
                bg.alpha_composite(t)
                img.paste(bg.convert("RGB"), ((x - x0) * 256, (y - y0) * 256))
                if t.getextrema()[3][1] > 0:
                    filled += 1
            except Exception as e:  # noqa
                print("tile miss", z, x, y, e)
    # phones decode the whole image: keep it at most 2304 px on its longest side (bounds stay the same)
    k = 2304 / max(img.size)
    if k < 1:
        img = img.resize((round(img.size[0] * k), round(img.size[1] * k)), Image.LANCZOS)
    img.save(os.path.join(HERE, out), quality=quality, optimize=True)
    bounds = {"north": y2lat(y0, z), "south": y2lat(y1 + 1, z), "west": x2lon(x0, z), "east": x2lon(x1 + 1, z)}
    print(out, img.size, "filled tiles", filled)
    return bounds, filled


def render_pdf(code, out, rotate=0):
    path = f"/tmp/{code}.pdf"
    with open(path, "wb") as f:
        f.write(fetch(f"https://aeronav.faa.gov/d-tpp/{CYCLE}/{code}.PDF"))
    pix = pymupdf.open(path)[0].get_pixmap(matrix=pymupdf.Matrix(6.6, 6.6))
    pix.save(os.path.join(HERE, out))
    if rotate:  # e.g. 270 = turn 90 degrees clockwise so north is up (needed to overlay it on the map)
        from PIL import Image
        Image.open(os.path.join(HERE, out)).rotate(rotate, expand=True).save(os.path.join(HERE, out))
    print(out, pix.width, pix.height, f"rotated {rotate}" if rotate else "")


def main():
    path = os.path.join(HERE, "charts.json")
    meta = json.load(open(path)) if ONLY and os.path.exists(path) else {}
    for icao, a in AIRPORTS.items():
        if ONLY and icao not in ONLY:
            continue
        k = icao.lower()
        m = {}
        m["sec_wide"], _ = stitch(f"{ARCGIS}/VFR_Sectional/MapServer", 10, a["lat"], a["lon"], 1.0, 0.7, f"{k}_sec_wide.jpg", 78)
        m["sec_detail"], _ = stitch(f"{ARCGIS}/VFR_Sectional/MapServer", 12, a["lat"], a["lon"], 0.3, 0.22, f"{k}_sec_detail.jpg")
        if a["tac"]:
            m["tac"], filled = stitch(f"{ARCGIS}/VFR_Terminal/MapServer", 12, a["lat"], a["lon"], 0.2, 0.15, f"{k}_tac.jpg")
        if a["sat"]:
            dlon, dlat = a.get("sat_span", (0.013, 0.0065))
            m["sat"], _ = stitch(IMAGERY, 16 if dlon > 0.02 else 17, a["lat"], a["lon"], dlon, dlat, f"{k}_sat.jpg", 80)
        for name, code in a["pdfs"].items():
            code, rot = code if isinstance(code, tuple) else (code, 0)
            render_pdf(code, f"{name}.png", rot)
        meta[icao] = m
    with open(path, "w") as f:
        json.dump(meta, f, indent=1)


if __name__ == "__main__":
    main()
