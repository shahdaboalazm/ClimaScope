"""ClimaScope's own basemap, drawn from open Natural Earth data (public domain).

No tile servers: names appear in ONE language (the app language), the colours match the dark theme and
nothing depends on a third party's terms. Needs data/world_countries.geojson (scripts/fetch_basemap_data.py).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
WORLD_PATH = DATA / "world_countries.geojson"
WATER_PATH = DATA / "water_egypt.geojson"

SEA = "#0C2535"
LAND = "#1B3B4D"
BORDER = "#4B7A91"
LABEL = "#A9C4D2"
WATER_LABEL = "#6FA8C2"
WATER_LINE = "#4FA3C7"

# (English, Arabic, lat, lon): water bodies that are not countries.
WATER_LABELS = [
    ("Mediterranean Sea", "البحر المتوسط", 33.6, 28.0),
    ("Red Sea", "البحر الأحمر", 24.5, 36.2),
    ("Gulf of Suez", "خليج السويس", 28.6, 32.75),
    ("Gulf of Aqaba", "خليج العقبة", 28.7, 34.95),
    ("Lake Nasser", "بحيرة ناصر", 22.9, 32.6),
]


def basemap_available() -> bool:
    return WORLD_PATH.exists()


@lru_cache(maxsize=1)
def _load(path_str: str) -> dict | None:
    p = Path(path_str)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _ring_centroid(ring) -> tuple[float, float, float]:
    """(lon, lat, area) of a ring; planar shoelace is enough for placing labels."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        w = x0 * y1 - x1 * y0
        a += w
        cx += (x0 + x1) * w
        cy += (y0 + y1) * w
    if abs(a) < 1e-12:
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys), 0.0
    return cx / (3 * a), cy / (3 * a), abs(a) / 2


def label_point(geometry: dict) -> tuple[float, float] | None:
    """Centroid of the largest polygon of a (Multi)Polygon: where the country's name is written."""
    polys = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    best = None
    for poly in polys:
        lon, lat, area = _ring_centroid(poly[0])
        if best is None or area > best[2]:
            best = (lon, lat, area)
    return (best[0], best[1]) if best else None


def country_labels(lang: str, bounds=None, margin: float = 4.0) -> list[tuple[str, float, float]]:
    """[(name, lat, lon)] for countries whose label point is inside bounds (+margin degrees)."""
    world = _load(str(WORLD_PATH))
    if not world:
        return []
    out = []
    for f in world["features"]:
        pt = label_point(f["geometry"])
        if not pt:
            continue
        lon, lat = pt
        if bounds:
            (s, w), (n, e) = bounds
            if not (s - margin <= lat <= n + margin and w - margin <= lon <= e + margin):
                continue
        p = f["properties"]
        name = (p.get("name_ar") if lang == "ar" else p.get("name")) or p.get("name") or ""
        if name:
            out.append((name, lat, lon))
    return out


def _label_html(text: str, color: str, italic: bool = False, small: bool = False) -> str:
    style = (f"color:{color};font:{'italic ' if italic else ''}600 11px 'Cairo','Inter',sans-serif;white-space:nowrap;"
             "text-shadow:0 0 3px #071823,0 0 3px #071823;pointer-events:none;transform:translate(-50%,-50%);")
    cls = ' class="cs-small"' if small else ""
    return f'<div{cls} style="{style}">{text}</div>'


_PREFIX_JS = """
(function(){var m=MAPVAR; if(m.attributionControl){m.attributionControl.setPrefix('ClimaScope');}
 function lab(){var z=m.getZoom();var c=m.getContainer();
  c.classList.toggle('cs-lowzoom', z<7);}
 m.on('zoomend',lab); lab();})();
"""


def add_vector_basemap(m, lang: str = "en", bounds=None) -> bool:
    """Draw sea, countries, the Nile and labels on a folium map. Returns False when the data file is missing."""
    import folium

    world = _load(str(WORLD_PATH))
    if not world:
        return False
    is_ar = lang == "ar"
    m.get_root().header.add_child(folium.Element(f"<style>.leaflet-container{{background:{SEA} !important;}}</style>"))

    group = folium.FeatureGroup(name="ClimaScope basemap" if not is_ar else "خريطة ClimaScope الأساسية", show=True)
    shaped = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": f["geometry"],
         "properties": {"label": (f["properties"].get("name_ar") if is_ar else f["properties"].get("name")) or ""}}
        for f in world["features"]]}
    folium.GeoJson(
        shaped,
        style_function=lambda _f: {"fillColor": LAND, "color": BORDER, "weight": 0.8, "fillOpacity": 1.0},
        tooltip=folium.GeoJsonTooltip(fields=["label"], labels=False, sticky=True),
    ).add_to(group)

    water = _load(str(WATER_PATH))
    if water and water.get("features"):
        folium.GeoJson(
            water,
            style_function=lambda f: {"color": WATER_LINE, "weight": 2 if f["properties"].get("kind") == "river" else 1,
                                      "fillColor": WATER_LINE, "fillOpacity": 0.9},
            interactive=False,
        ).add_to(group)

    for name, lat, lon in country_labels(lang, bounds):
        folium.Marker([lat, lon], icon=folium.DivIcon(html=_label_html(name, LABEL), icon_size=(0, 0)),
                      interactive=False).add_to(group)
    for en, ar, lat, lon in WATER_LABELS:
        if bounds:
            (s, w), (n, e) = bounds
            if not (s - 4 <= lat <= n + 4 and w - 4 <= lon <= e + 4):
                continue
        folium.Marker([lat, lon], icon=folium.DivIcon(html=_label_html(ar if is_ar else en, WATER_LABEL, True, small=en.startswith(("Gulf", "Lake"))),
                                                      icon_size=(0, 0)), interactive=False).add_to(group)
    group.add_to(m)
    m.get_root().header.add_child(folium.Element("<style>.cs-lowzoom .cs-small{display:none}</style>"))
    m.get_root().script.add_child(folium.Element(_PREFIX_JS.replace("MAPVAR", m.get_name())))
    return True
