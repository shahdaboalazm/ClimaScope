"""Download the open map data behind ClimaScope's own basemap (Natural Earth, public domain).

Run once from the project folder:
    python scripts/fetch_basemap_data.py

Creates:
    data/world_countries.geojson   country shapes with English and Arabic names
    data/water_egypt.geojson       the Nile and the lakes around Egypt

Only the standard library is used for downloading.
"""
import json
import sys
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
BASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
COUNTRIES = BASE + "ne_50m_admin_0_countries.geojson"
RIVERS = BASE + "ne_10m_rivers_lake_centerlines.geojson"
LAKES = BASE + "ne_10m_lakes.geojson"
BBOX = (19.0, 22.0, 38.5, 33.5)  # lon_min, lat_min, lon_max, lat_max (the Nile basin part of Egypt and neighbours)


def get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "climate-gis-toolkit"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())


def rnd(coords, nd=3):
    if not coords:
        return []
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], nd), round(coords[1], nd)]
    return [rnd(c, nd) for c in coords]


def points(coords):
    if not coords:
        return
    if isinstance(coords[0], (int, float)):
        yield coords
    else:
        for c in coords:
            yield from points(c)


def touches_bbox(geom) -> bool:
    pts = list(points(geom["coordinates"]))
    if not pts:
        return False
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return not (max(xs) < BBOX[0] or min(xs) > BBOX[2] or max(ys) < BBOX[1] or min(ys) > BBOX[3])


def main() -> int:
    DATA.mkdir(exist_ok=True)
    try:
        fc = get(COUNTRIES)
        feats = []
        for f in fc["features"]:
            p = f["properties"]
            feats.append({
                "type": "Feature",
                "properties": {"name": p.get("NAME") or p.get("ADMIN"),
                               "name_ar": p.get("NAME_AR") or p.get("NAME") or p.get("ADMIN"),
                               "iso": p.get("ADM0_A3")},
                "geometry": {"type": f["geometry"]["type"], "coordinates": rnd(f["geometry"]["coordinates"])},
            })
        (DATA / "world_countries.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                                  ensure_ascii=False), encoding="utf-8")
        print("world_countries.geojson:", len(feats), "countries")
    except Exception as e:  # noqa: BLE001
        print("countries failed:", e)
        return 1

    water = []
    try:
        for f in get(RIVERS)["features"]:
            if f.get("geometry") and f["geometry"].get("coordinates") and touches_bbox(f["geometry"]) and (f["properties"].get("name") or "").lower().startswith("nile"):
                water.append({"type": "Feature", "properties": {"name": "Nile", "kind": "river"},
                              "geometry": {"type": f["geometry"]["type"], "coordinates": rnd(f["geometry"]["coordinates"], 4)}})
        for f in get(LAKES)["features"]:
            if f.get("geometry") and f["geometry"].get("coordinates") and touches_bbox(f["geometry"]):
                nm = f["properties"].get("name") or ""
                if nm.lower() in ("lake nasser", "lake nubia", "birket qarun", "lake manzala", "lake burullus", "lake mariout"):
                    water.append({"type": "Feature", "properties": {"name": nm, "kind": "lake"},
                                  "geometry": {"type": f["geometry"]["type"], "coordinates": rnd(f["geometry"]["coordinates"], 4)}})
    except Exception as e:  # noqa: BLE001
        print("water failed (the map still works without it):", e)
    (DATA / "water_egypt.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": water}), encoding="utf-8")
    print("water_egypt.geojson:", len(water), "features")
    return 0


if __name__ == "__main__":
    sys.exit(main())