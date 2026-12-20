"""One-off builder for the Path readback-challenge maps.

Stitches a wide aerial image around each trainer airport (big enough to show its
traffic pattern), downsizes it for phones and writes its exact bounds to
charts.json under "rb". Runway ends come from OpenStreetMap (runways.json).
    python build_readback.py            # every airport
    python build_readback.py KVNY KOSU  # only these
"""
import json
import os
import sys

from PIL import Image

from build_charts import HERE, IMAGERY, stitch

# center and half-span (degrees) that cover the field and its pattern
SPANS = {
    "KVNY": (34.2110, -118.4890, 0.030, 0.034),
    "KOSU": (40.0790, -83.0730, 0.040, 0.030),
    "KCMH": (39.9975, -82.8900, 0.050, 0.034),
    "KCVG": (39.0480, -84.6690, 0.055, 0.048),
}
MAX_SIDE = 1400


def main():
    only = [a.upper() for a in sys.argv[1:]]
    path = os.path.join(HERE, "charts.json")
    meta = json.load(open(path))
    for icao, (lat, lon, dlon, dlat) in SPANS.items():
        if only and icao not in only:
            continue
        out = f"{icao.lower()}_rb.jpg"
        bounds, _ = stitch(IMAGERY, 15, lat, lon, dlon, dlat, out, 74)
        img = Image.open(os.path.join(HERE, out))
        scale = MAX_SIDE / max(img.size)
        if scale < 1:
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
            img.save(os.path.join(HERE, out), quality=72, optimize=True, progressive=True)
        print(out, img.size)
        meta.setdefault(icao, {})["rb"] = bounds
    with open(path, "w") as f:
        json.dump(meta, f, indent=1)


if __name__ == "__main__":
    main()
