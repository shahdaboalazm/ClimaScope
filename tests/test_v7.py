import json

import numpy as np
import pandas as pd
import pytest

from core.contours import (
    compute_contours, contour_levels, contours_to_geojson_bytes, nice_step,
)
from core.interpolation import compute_idw_surface
from providers.nasa_power import split_span


def _stations():
    lats = np.arange(22.0, 31.51, 0.5)
    lons = np.arange(25.0, 36.51, 0.5)
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    t = 30 - 0.9 * (la - 22) + 0.15 * (lo - 25)
    return pd.DataFrame({"LAT": la.ravel(), "LON": lo.ravel(), "T2M": t.ravel()})


def _idw(res=60, step=None, wkt=None):
    return compute_idw_surface(_stations(), "LAT", "LON", "T2M", grid_resolution=res, unit="°C",
                               contour_step=step, boundary_wkt=wkt)


def test_split_span_respects_api_limit():
    assert split_span(21.5, 32.0) == [(21.5, 26.75), (26.75, 32.0)]
    parts = split_span(24.5, 37.0)
    assert all(b - a <= 10.0 for a, b in parts) and parts[0][0] == 24.5 and parts[-1][1] == 37.0
    assert split_span(28.0, 31.0) == [(28.0, 31.0)]


def test_nice_step_and_levels():
    assert nice_step(18, 28) in (1.0, 2.0)
    lv = contour_levels(18.3, 22.7, 1.0)
    assert lv[0] == 19 and lv[-1] == 22


def test_compute_contours_and_geojson():
    res = _idw()
    levels, lines = compute_contours(res["df"], "LAT", "LON", res["value_col"], step=1.0)
    assert len(levels) >= 5 and len(levels) == len(lines)
    data = json.loads(contours_to_geojson_bytes(levels, lines, "T2M"))
    assert data["features"][0]["geometry"]["type"] == "MultiLineString"
    assert all(abs(f["properties"]["T2M"] - round(f["properties"]["T2M"])) < 1e-9 for f in data["features"])


def test_idw_contour_step_does_not_break():
    assert _idw(step=2.0)["n_stations"] > 100


def test_final_map_png_and_pdf():
    pytest.importorskip("matplotlib")
    from core.map_export import build_final_map

    res = _idw(res=80)
    png = build_final_map(res["df"], "LAT", "LON", res["value_col"], "Mean annual temperature", unit="°C",
                          source_note="Data: NASA POWER", step=1.0, fmt="png", dpi=80)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 20_000
    pdf = build_final_map(res["df"], "LAT", "LON", res["value_col"], "T", unit="°C", fmt="pdf", dpi=60)
    assert pdf[:4] == b"%PDF"


def test_builtin_egypt_clip(tmp_path):
    pytest.importorskip("shapely")
    from core.clip import load_egypt_boundary_wkt, make_inside_mask

    box = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {
        "type": "Polygon", "coordinates": [[[25, 22], [36, 22], [36, 31], [25, 31], [25, 22]]]}}]}
    p = tmp_path / "e.geojson"
    p.write_text(json.dumps(box))
    wkt = load_egypt_boundary_wkt(p)
    inside = make_inside_mask(wkt)
    assert inside(np.array([27.0]), np.array([30.0]))[0]
    assert inside(np.array([31.03]), np.array([30.0]))[0]       # inside the coastal margin
    assert not inside(np.array([27.0]), np.array([40.0]))[0]
    res = _idw(wkt=wkt)
    assert 0 < res["coverage_pct"] < 100


def test_translations_have_no_emoji_after_localize():
    from core.ui import _EMOJI, localize
    import re
    from i18n.translations import get_text

    for lang in ("en", "ar"):
        t = localize(get_text(lang))
        assert not [k for k, v in t.items() if isinstance(v, str) and re.search(_EMOJI, v)]


def test_brand_and_credits_are_complete():
    from core.brand import AUTHOR, APP_NAME
    from core.credits import ITEMS, credit_line, credits_markdown, DISCLAIMER

    assert AUTHOR == "Shahd Aboalftoh Aboalazm" and APP_NAME == "ClimaScope"
    names = " ".join(i[1] for i in ITEMS)
    for must in ("NASA POWER", "Open-Meteo", "geoBoundaries", "OpenStreetMap", "ColorBrewer",
                 "Streamlit", "Plotly", "Folium", "Matplotlib"):
        assert must in names
    assert AUTHOR in credit_line("en") and AUTHOR in credit_line("ar")
    md = credits_markdown()
    assert "Langley Research Center" in md and "CC BY 4.0" in md and AUTHOR in md
    assert set(DISCLAIMER) == {"en", "ar"}


def test_hero_and_footer_render_for_both_languages():
    from core.ui import footer_html, hero_html

    for lang in ("en", "ar"):
        assert "ClimaScope" in hero_html(lang) or "Scope" in hero_html(lang)
        assert hero_html(lang, compact=True).count("cs-step") == 0 < hero_html(lang).count("cs-step")
        assert "Shahd Aboalftoh Aboalazm" in footer_html(lang)


def test_css_is_valid_and_files_are_in_sync():
    from pathlib import Path

    from core.brand import AUTHOR, COLORS
    from core.credits import credits_markdown
    from core.ui import _css

    root = Path(__file__).resolve().parent.parent
    for lang in ("en", "ar"):
        css = _css(lang)
        assert "{{" not in css and "}}" not in css and "\x11" not in css and "\x13" not in css
    assert "\\2192" in _css("en") and "\\2190" in _css("ar")        # arrow flips for right-to-left
    assert (root / "CREDITS.md").read_text(encoding="utf-8").strip() == credits_markdown().strip()
    assert AUTHOR in (root / "LICENSE").read_text(encoding="utf-8")
    assert COLORS["nile"].lower() in (root / ".streamlit" / "config.toml").read_text().lower()


def test_no_third_party_tile_servers_are_used():
    """Safe-zone rule: no basemap tiles from providers whose terms we cannot satisfy."""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    banned = ("arcgisonline", "arcgis.com/ArcGIS", "basemaps.cartocdn", "mapbox.com", "googleapis.com/maps")
    for f in list(root.glob("*.py")) + list((root / "core").glob("*.py")) + list((root / "providers").glob("*.py")):
        text = f.read_text(encoding="utf-8")
        assert not [b for b in banned if b in text], f


def test_open_meteo_credit_is_shown_next_to_data():
    from core.credits import data_notice_md

    om = data_notice_md("Open-Meteo Historical (ERA5 reanalysis)", "en")
    assert "https://open-meteo.com/" in om and "Weather data by Open-Meteo.com" in om and "CC BY 4.0" in om
    assert "Changes made" in om
    assert "open-meteo" not in data_notice_md("NASA POWER (MERRA-2 / CERES)", "en").lower()
    assert "accessed 2026-12-17" in data_notice_md("NASA POWER", "en", accessed="2026-12-17")
    assert "open-meteo.com" in data_notice_md("NASA POWER vs Open-Meteo", "ar")


def test_exports_carry_the_credit():
    import io
    import zipfile

    from core.contours import compute_contours, contours_to_geojson_bytes
    from core.credits import export_credit_text

    credit = export_credit_text("Open-Meteo Historical (ERA5 reanalysis)")
    assert "open-meteo.com" in credit and "Shahd Aboalftoh Aboalazm" in credit and "](" not in credit
    res = _idw()
    levels, lines = compute_contours(res["df"], "LAT", "LON", res["value_col"], 1.0)
    assert json.loads(contours_to_geojson_bytes(levels, lines, "T2M", credit))["credits"] == credit
    assert "credits" not in json.loads(contours_to_geojson_bytes(levels, lines, "T2M"))

    gpd = pytest.importorskip("geopandas")
    from core.geo_export import build_geodataframe, export_to_csv_bytes, export_to_geojson_bytes, export_to_shapefile_zip_bytes

    gdf = build_geodataframe(_stations().head(5), "LAT", "LON", target_epsg=4326)
    assert json.loads(export_to_geojson_bytes(gdf, credit))["credits"] == credit
    assert "CREDIT" in export_to_csv_bytes(gdf, credit).decode("utf-8-sig").splitlines()[0]
    with zipfile.ZipFile(io.BytesIO(export_to_shapefile_zip_bytes(gdf, "pts", credit))) as z:
        assert "README_CREDITS.txt" in z.namelist()
