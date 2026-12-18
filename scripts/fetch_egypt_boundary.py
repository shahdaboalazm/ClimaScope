"""Download an open Egypt boundary once and save it to data/egypt_boundary.geojson.

Run from the project folder:
    python scripts/fetch_egypt_boundary.py

Sources (tried in order): geoBoundaries (CC BY 4.0), Natural Earth (public domain).
Uses only the standard library for downloading. shapely (already installed with
geopandas) is used for the sanity checks at the end.
"""
import json
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "egypt_boundary.geojson"
GEOB_API = "https://www.geoboundaries.org/api/current/gbOpen/EGY/ADM0/"
NE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
          "master/geojson/ne_10m_admin_0_countries.geojson")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "climate-gis-toolkit"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def from_geoboundaries():
    meta = json.loads(_get(GEOB_API))
    meta = meta[0] if isinstance(meta, list) else meta
    url = meta.get("simplifiedGeometryGeoJSON") or meta["gjDownloadURL"]
    return json.loads(_get(url)), "geoBoundaries gbOpen (CC BY 4.0)"


def from_natural_earth():
    fc = json.loads(_get(NE_URL))
    feats = [f for f in fc["features"]
             if f["properties"].get("ADMIN") == "Egypt" or f["properties"].get("NAME") == "Egypt"]
    if not feats:
        raise RuntimeError("Egypt not found in Natural Earth file")
    return {"type": "FeatureCollection", "features": feats}, "Natural Earth (public domain)"


def main() -> int:
    data, source = None, None
    for fn in (from_geoboundaries, from_natural_earth):
        try:
            data, source = fn()
            break
        except Exception as e:  # noqa: BLE001
            print(f"[skip] {fn.__name__}: {e}")
    if data is None:
        print("Could not download from any source. Check your internet connection.")
        return 1

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data), encoding="utf-8")
    print(f"Saved: {OUT}  ({OUT.stat().st_size/1024:.0f} KB)  source: {source}")

    try:
        from shapely.geometry import shape, Point
        from shapely.ops import unary_union
        geom = unary_union([shape(f["geometry"]) for f in data["features"]])
        print("Bounds (W,S,E,N):", [round(v, 2) for v in geom.bounds])
        checks = {
            "Cairo": (31.24, 30.04), "Aswan": (32.90, 24.09),
            "Halayeb": (36.65, 22.22), "Shalateen": (35.60, 23.13),
            "Sallum": (25.15, 31.57), "Sharm El-Sheikh": (34.33, 27.91),
        }
        for name, (lon, lat) in checks.items():
            print(f"  {name:16s} inside Egypt: {geom.covers(Point(lon, lat))}")
    except Exception as e:  # noqa: BLE001
        print("Sanity check skipped:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
