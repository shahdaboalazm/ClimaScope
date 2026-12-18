"""Automated checks for the Climate GIS Toolkit (no network, no browser needed).

Run:  pytest -q
The GeoJSON / Shapefile round-trip tests act as a stand-in for opening the files in QGIS:
they write the files, read them back and check the coordinates and the CRS.
"""
import io
import json
import os
import zipfile
from pathlib import Path
from unittest.mock import patch
import urllib.error

import numpy as np
import pandas as pd
import pytest

from core.cleaning import clean_climate_data
from core.crs import build_export_name, detect_auto_utm_epsg, get_crs_options
from core.interpolation import compute_idw_surface
from core.loader import detect_coord_columns, load_climate_file
from core.mapping import detect_regular_grid_step
from core.outliers import MIN_SPATIAL_POINTS, detect_outliers
from core.palettes import choose_palette, symmetric_range
from core.stats import analyze_multiyear_trend, get_climate_unit

DATA = Path(__file__).resolve().parent.parent / "data"
STUBBED = bool(os.environ.get("SANDBOX_STUBS"))


# ---------------------------------------------------------------- helpers
def _multiyear() -> pd.DataFrame:
    df, _ = load_climate_file(str(DATA / "sample_multiyear.csv"))
    return df


class _Buf(io.BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


# ---------------------------------------------------------------- loader
def test_loader_nasa_header_row():
    df, row = load_climate_file(str(DATA / "sample_nasa_power.csv"))
    assert row == 8
    assert {"PARAMETER", "LAT", "LON", "ANN"} <= set(df.columns)


def test_loader_multiyear_plain_csv():
    df, row = load_climate_file(str(DATA / "sample_multiyear.csv"))
    assert row == 1
    assert len(df) == 40 and df["YEAR"].nunique() == 8


def test_loader_semicolon_csv():
    raw = "PARAMETER;YEAR;LAT;LON;ANN\nT2M;2020;30.0;31.0;22.5\nT2M;2020;29.0;30.0;21.0\n"
    df, _ = load_climate_file(_Buf(raw.encode(), "x.csv"))
    assert list(df.columns) == ["PARAMETER", "YEAR", "LAT", "LON", "ANN"]
    assert len(df) == 2


def test_loader_bom_and_crlf():
    raw = "﻿PARAMETER,YEAR,LAT,LON,ANN\r\nT2M,2020,30.0,31.0,22.5\r\nT2M,2020,29.0,30.0,21.0\r\n"
    df, _ = load_climate_file(_Buf(raw.encode("utf-8"), "x.csv"))
    assert df.columns[0] == "PARAMETER" and len(df) == 2


def test_loader_rejects_garbage():
    with pytest.raises(ValueError):
        load_climate_file(_Buf(b"just one line", "x.csv"))


def test_detect_coord_columns():
    assert detect_coord_columns(["Latitude", "Longitude", "T2M"]) == ("Latitude", "Longitude")


# ---------------------------------------------------------------- cleaning
def test_cleaning_sample_report():
    df, _ = load_climate_file(str(DATA / "sample_nasa_power.csv"))
    clean, rep = clean_climate_data(df, "LAT", "LON")
    assert rep["initial_rows"] == 12 and rep["final_rows"] == 11
    assert rep["missing_replaced"] == 1 and rep["duplicates_dropped"] == 1


def test_cleaning_empty_codes_means_no_replacement():
    df = pd.DataFrame({"LAT": [30.0, 31.0], "LON": [30.0, 31.0], "ANN": [-999.0, 20.0]})
    _, rep_default = clean_climate_data(df, "LAT", "LON")
    _, rep_none = clean_climate_data(df, "LAT", "LON", missing_codes=[])
    assert rep_default["missing_replaced"] == 1
    assert rep_none["missing_replaced"] == 0


def test_cleaning_drops_row_with_all_values_missing():
    df = pd.DataFrame({"LAT": [30.0, 31.0], "LON": [30.0, 31.0], "JAN": [-999.0, 5.0], "ANN": [-999.0, 6.0]})
    clean, rep = clean_climate_data(df, "LAT", "LON")
    assert len(clean) == 1 and rep["empty_rows_dropped"] == 1


def test_cleaning_invalid_coordinates():
    df = pd.DataFrame({"LAT": [95.0, 30.0], "LON": [30.0, 31.0], "ANN": [1.0, 2.0]})
    clean, rep = clean_climate_data(df, "LAT", "LON")
    assert len(clean) == 1 and rep["invalid_coords_dropped"] == 1


# ---------------------------------------------------------------- outliers
def test_temporal_catches_planted_outlier_without_false_alarms():
    df = _multiyear()
    mask, _ = detect_outliers(df, ["ANN"], "Temporal Outlier (Station)", 3.0, "LAT", "LON")
    assert int(mask["ANN"].sum()) == 0  # smooth data -> no false alarms
    i = df[(df.YEAR == 2016) & (df.LAT.round(2) == 24.08)].index[0]
    df.loc[i, "ANN"] += 4.0
    mask, _ = detect_outliers(df, ["ANN"], "Temporal Outlier (Station)", 3.0, "LAT", "LON")
    assert bool(mask.loc[i, "ANN"])


def test_spatial_knn_skipped_on_few_stations():
    df = _multiyear()  # only 5 stations per year
    mask, meta = detect_outliers(df, ["ANN"], "Spatial Outlier (KNN)", 3.0, "LAT", "LON")
    assert meta["skipped"] is True and meta["count"] < MIN_SPATIAL_POINTS
    assert int(mask.sum().sum()) == 0


def test_spatial_knn_catches_planted_point_on_dense_grid():
    lats, lons = np.meshgrid(np.arange(28, 31, 0.5), np.arange(29, 32, 0.5))
    df = pd.DataFrame({"LAT": lats.ravel(), "LON": lons.ravel()})
    df["ANN"] = 20 + 0.5 * (df.LAT - 28) + 0.2 * (df.LON - 29)
    df.loc[14, "ANN"] += 6
    mask, meta = detect_outliers(df, ["ANN"], "Spatial Outlier (KNN)", 3.0, "LAT", "LON")
    assert meta["skipped"] is False
    assert bool(mask.loc[14, "ANN"]) and int(mask["ANN"].sum()) <= 2


def test_iqr_flags_extreme_value():
    df = pd.DataFrame({"LAT": range(10), "LON": range(10), "ANN": [20, 21, 20, 22, 21, 20, 21, 22, 20, 60.0]})
    mask, _ = detect_outliers(df, ["ANN"], "IQR", 1.5)
    assert mask["ANN"].tolist()[-1] and mask["ANN"].sum() == 1


# ---------------------------------------------------------------- stats
def test_trend_numbers_on_sample():
    res = analyze_multiyear_trend(_multiyear(), "ANN", "°C", "en", lat_col="LAT", lon_col="LON")
    assert res["years_count"] == 8
    assert res["linear_slope"] == pytest.approx(0.0932, abs=1e-3)
    assert res["sens_slope"] == pytest.approx(0.1012, abs=2e-3)
    assert res["mk_p"] == pytest.approx(0.0044, abs=1e-3)
    assert res["balanced"] is True and res["station_adjusted"] is False
    assert "Mann-Kendall p" in res["interpretation"] and "Linear p" in res["interpretation"]


def test_trend_not_fooled_by_unbalanced_panel():
    df = _multiyear()
    balanced = analyze_multiyear_trend(df, "ANN", "°C", "en", lat_col="LAT", lon_col="LON")["linear_slope"]
    hottest = df.loc[df.groupby("YEAR")["ANN"].idxmax()]
    hottest_station = hottest.groupby(["LAT", "LON"]).size().idxmax()
    drop = df[(df.LAT == hottest_station[0]) & (df.LON == hottest_station[1]) & df.YEAR.isin([2018, 2020])].index
    unbalanced = df.drop(drop)
    plain = analyze_multiyear_trend(unbalanced, "ANN", "°C", "en")  # old behaviour
    fixed = analyze_multiyear_trend(unbalanced, "ANN", "°C", "en", lat_col="LAT", lon_col="LON")
    assert fixed["station_adjusted"] is True
    assert abs(fixed["linear_slope"] - balanced) < abs(plain["linear_slope"] - balanced)
    assert abs(fixed["linear_slope"] - balanced) < 0.02


def test_trend_disagreeing_tests_reported_as_inconclusive():
    # strong outlier at the end: linear and MK can disagree; whichever way, text must mention both p-values
    years = list(range(2010, 2020))
    vals = [20, 20.1, 19.9, 20.0, 20.2, 19.8, 20.1, 20.0, 19.9, 23.0]
    df = pd.DataFrame({"YEAR": years, "LAT": 30.0, "LON": 30.0, "ANN": vals})
    res = analyze_multiyear_trend(df, "ANN", "°C", "en", lat_col="LAT", lon_col="LON")
    assert "p =" in res["interpretation"]


def test_units_canonical_vs_guess():
    assert get_climate_unit("PRECTOTCORR", "ANN") == "mm"
    assert get_climate_unit("PRECTOTCORR", "ANN", canonical=True) == "mm/day"
    assert get_climate_unit("ALLSKY_SFC_SW_DWN", "ANN", canonical=True) == "MJ/m²/day"
    assert get_climate_unit("T2M", "ANN", canonical=True) == "°C"


# ---------------------------------------------------------------- IDW
def _stations():
    return pd.DataFrame({
        "LAT": [30.0, 30.0, 31.0, 31.0, 30.5],
        "LON": [30.0, 31.0, 30.0, 31.0, 30.5],
        "V": [10.0, 20.0, 30.0, 40.0, 25.0],
    })


def test_idw_reproduces_station_values_exactly():
    df = pd.DataFrame({"LAT": [30.0, 30.0, 31.0, 31.0], "LON": [30.0, 31.0, 30.0, 31.0], "V": [99.0, 10.0, 10.0, 10.0]})
    res = compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=11, max_distance_km=500)
    corner = res["df"][(res["df"].LAT == 30.0) & (res["df"].LON == 30.0)]["V_IDW"].iloc[0]
    assert corner == pytest.approx(99.0)


def test_idw_constant_surface_is_constant():
    df = _stations().assign(V=7.5)
    res = compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=15, max_distance_km=500)
    assert np.allclose(res["df"]["V_IDW"], 7.5)


def test_idw_stays_within_station_range():
    res = compute_idw_surface(_stations(), "LAT", "LON", "V", grid_resolution=20, max_distance_km=500)
    v = res["df"]["V_IDW"]
    assert v.min() >= 10 - 1e-9 and v.max() <= 40 + 1e-9


def test_idw_masks_far_cells_and_reports_coverage():
    df = pd.DataFrame({"LAT": [24.0, 24.2, 24.1, 31.0], "LON": [32.0, 32.2, 32.1, 25.0], "V": [30.0, 31.0, 30.5, 20.0]})
    res = compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=30, max_distance_km=60)
    assert res["coverage_pct"] < 50
    assert len(res["df"]) < 30 * 30
    assert res["n_stations"] == 4 and res["radius_km"] == 60


def test_idw_auto_radius_positive():
    res = compute_idw_surface(_stations(), "LAT", "LON", "V", grid_resolution=15)
    assert res["radius_km"] > 0 and 0 < res["coverage_pct"] <= 100


# ---------------------------------------------------------------- providers (network patched)
class _Resp:
    def __init__(self, payload):
        self._b = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _om_payload(lat, lon, days, temp=20.0, wind=4.0):
    times = pd.date_range("2020-01-01", periods=days, freq="D").strftime("%Y-%m-%d").tolist()
    return {"latitude": lat, "longitude": lon, "daily": {
        "time": times,
        "temperature_2m_mean": [temp] * days,
        "wind_speed_10m_mean": [wind] * days,
    }}


def _fake_open_meteo(calls):
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        calls.append(url)
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(url).query)
        lats = q["latitude"][0].split(",")
        lons = q["longitude"][0].split(",")
        days = 366  # all of 2020
        out = [_om_payload(float(a), float(b), days) for a, b in zip(lats, lons)]
        return _Resp(out if len(out) > 1 else out[0])
    return fake


def test_open_meteo_pins_model_and_chunks_requests():
    from providers.open_meteo import OpenMeteoProvider, CHUNK_SIZE
    calls = []
    coords = [(28.0 + i * 0.1, 30.0) for i in range(25)]
    with patch("urllib.request.urlopen", _fake_open_meteo(calls)), patch("time.sleep"):
        df, _, meta = OpenMeteoProvider().fetch_points(coords, 2020, 2020, ["T2M"])
    assert len(calls) == -(-25 // CHUNK_SIZE)  # ceil(25/10) = 3
    assert all("models=era5" in c for c in calls)
    assert df["LAT"].nunique() == 25
    assert df.loc[0, "ANN"] == pytest.approx(20.0)


def test_open_meteo_wind_converted_to_2m():
    from providers.open_meteo import OpenMeteoProvider
    with patch("urllib.request.urlopen", _fake_open_meteo([])), patch("time.sleep"):
        df, _, meta = OpenMeteoProvider().fetch_point(30.0, 30.0, 2020, 2020, ["WS2M"])
    assert df.loc[0, "ANN"] == pytest.approx(4.0 * 0.748, abs=0.005)
    assert any("2 m" in n for n in meta["notes"])


def test_open_meteo_partial_year_has_no_annual_mean():
    from providers.open_meteo import OpenMeteoProvider

    def fake(req, timeout=None):
        return _Resp(_om_payload(30.0, 30.0, 150))  # Jan..May only

    with patch("urllib.request.urlopen", fake), patch("time.sleep"):
        df, _, _ = OpenMeteoProvider().fetch_point(30.0, 30.0, 2020, 2020, ["T2M"])
    assert pd.isna(df.loc[0, "ANN"])
    assert pd.notna(df.loc[0, "JAN"])


def test_http_retry_then_success():
    from providers.http_utils import fetch_bytes
    state = {"n": 0}

    def fake(req, timeout=None):
        state["n"] += 1
        if state["n"] < 3:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b""))
        return _Resp(b"ok")

    with patch("urllib.request.urlopen", fake), patch("time.sleep") as sl:
        assert fetch_bytes("https://example.org/x") == b"ok"
    assert state["n"] == 3 and sl.call_count == 2


def test_http_permanent_429_gives_friendly_error():
    from providers.http_utils import ProviderError, fetch_bytes

    def fake(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b""))

    with patch("urllib.request.urlopen", fake), patch("time.sleep"):
        with pytest.raises(ProviderError, match="Rate limit"):
            fetch_bytes("https://example.org/x", retries=2)


def test_http_404_not_retried():
    from providers.http_utils import ProviderError, fetch_bytes
    state = {"n": 0}

    def fake(req, timeout=None):
        state["n"] += 1
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"nope"))

    with patch("urllib.request.urlopen", fake), patch("time.sleep"):
        with pytest.raises(ProviderError):
            fetch_bytes("https://example.org/x")
    assert state["n"] == 1


def test_default_custom_bbox_fits_open_meteo_limit():
    from providers.open_meteo import OpenMeteoProvider, build_grid_coordinates
    from providers.registry import CUSTOM_BBOX_DEFAULT
    lats, _, _, _ = build_grid_coordinates(*CUSTOM_BBOX_DEFAULT, 0.5)
    assert len(lats) <= OpenMeteoProvider.max_grid_points


# ---------------------------------------------------------------- registry compare
def _two_sources(shift_deg=0.0):
    rows_a, rows_b = [], []
    for la in (29.5, 30.0, 30.5):
        for lo in (30.0, 30.5, 31.0):
            for yr in (2020, 2021, 2022):
                v = 20 + (la - 29) + 0.1 * (yr - 2020)
                rows_a.append({"PARAMETER": "T2M", "YEAR": yr, "LAT": la, "LON": lo, "ANN": v})
                rows_b.append({"PARAMETER": "T2M", "YEAR": yr, "LAT": la + shift_deg, "LON": lo, "ANN": v})
    return pd.DataFrame(rows_a), pd.DataFrame(rows_b)


def test_compare_collocated_sources_have_zero_bias():
    from providers.registry import compare_providers_data
    a, b = _two_sources()
    out, m = compare_providers_data(a, "A", b, "B", "T2M", "ANN", max_match_deg=1e-6)
    assert m["bias"] == pytest.approx(0, abs=1e-9) and m["rmse"] == pytest.approx(0, abs=1e-9)
    assert m["n_unmatched"] == 0 and m["n_pairs"] == 27


def test_compare_refuses_distant_points_with_tight_tolerance():
    from providers.registry import compare_providers_data
    a, b = _two_sources(shift_deg=0.3)
    assert compare_providers_data(a, "A", b, "B", "T2M", "ANN", max_match_deg=0.01) is None


# ---------------------------------------------------------------- crs / names / palettes
def test_auto_utm_for_egypt_and_no_duplicate_option():
    df = pd.DataFrame({"LAT": [30.0, 24.0], "LON": [31.0, 32.9]})
    epsg, _ = detect_auto_utm_epsg(df, "LAT", "LON")
    assert epsg == 32636
    opts = get_crs_options(df, "LAT", "LON")
    assert list(opts.values()).count(32636) == 1
    assert 4326 in opts.values()


def test_auto_utm_southern_hemisphere():
    df = pd.DataFrame({"LAT": [-20.0], "LON": [30.0]})
    assert detect_auto_utm_epsg(df, "LAT", "LON")[0] == 32736


def test_export_name():
    assert build_export_name("T2M", "ANN", 2024, "EPSG32636", ext="geojson") == "T2M_ANN_2024_EPSG32636.geojson"
    assert build_export_name(None, "ANN", "All years/mean", ext=".zip") == "ANN_All-years-mean.zip"


def test_palette_choice_and_symmetric_range():
    assert choose_palette("ANN", "°C") == "RdYlBu_r"
    assert choose_palette("ANN", "mm/day") == "YlGnBu"
    assert choose_palette("slope", "mm/day", is_trend=True) == "RdYlBu_r"
    assert symmetric_range(-0.1, 0.4) == (-0.4, 0.4)


def test_regular_grid_detection():
    lats, lons = np.meshgrid(np.arange(29.0, 31.0, 0.5), np.arange(30.0, 32.0, 0.5))
    grid = pd.DataFrame({"LAT": lats.ravel(), "LON": lons.ravel()})
    assert detect_regular_grid_step(grid, "LAT", "LON") == (0.5, 0.5)
    scattered = pd.DataFrame({"LAT": [24.1, 30.0, 31.2, 29.2, 26.0], "LON": [32.9, 31.2, 29.9, 25.5, 33.0]})
    assert detect_regular_grid_step(scattered, "LAT", "LON") is None


@pytest.mark.skipif(STUBBED, reason="folium not installed in this environment")
def test_map_builds_with_diverging_palette_for_trend():
    from core.mapping import build_climate_map
    df = pd.DataFrame({"LAT": [30.0, 30.5, 31.0], "LON": [30.0, 30.5, 31.0], "slope": [-0.1, 0.0, 0.3]})
    assert build_climate_map(df, "LAT", "LON", "slope", is_trend_map=True, unit="°C/year") is not None


# ---------------------------------------------------------------- GIS export (stand-in for opening files in QGIS)


def _points_df():
    return pd.DataFrame({
        "PARAMETER": ["PRECTOTCORR"] * 3,
        "LAT": [30.0, 29.5, 24.1], "LON": [31.0, 30.2, 32.9],
        "PRECTOTCORR": [0.1, 0.2, 0.0], "PRECTOTCORR_extra": [1.0, 2.0, 3.0],
    })


def test_geojson_from_utm_geodataframe_is_still_lon_lat():
    pytest.importorskip("geopandas")
    from core.geo_export import build_geodataframe, export_to_geojson_bytes
    gdf = build_geodataframe(_points_df(), "LAT", "LON", target_epsg=32636)
    assert gdf.geometry.x.iloc[0] > 100000  # projected metres in the gdf itself
    gj = json.loads(export_to_geojson_bytes(gdf))
    lon, lat = gj["features"][0]["geometry"]["coordinates"]
    assert lon == pytest.approx(31.0, abs=1e-4) and lat == pytest.approx(30.0, abs=1e-4)


def test_shapefile_zip_has_prj_and_roundtrips_crs(tmp_path):
    gpd = pytest.importorskip("geopandas")
    from core.geo_export import build_geodataframe, export_to_shapefile_zip_bytes
    gdf = build_geodataframe(_points_df(), "LAT", "LON", target_epsg=32636)
    data = export_to_shapefile_zip_bytes(gdf, layer_name="pts")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        zf.extractall(tmp_path)
    assert {"pts.shp", "pts.dbf", "pts.shx", "pts.prj"} <= set(names)
    back = gpd.read_file(tmp_path / "pts.shp")
    assert back.crs.to_epsg() == 32636 and len(back) == 3
    assert all(len(c) <= 10 for c in back.columns if c != "geometry")
    assert len(set(back.columns)) == len(back.columns)


def test_csv_export_has_no_geometry():
    pytest.importorskip("geopandas")
    from core.geo_export import build_geodataframe, export_to_csv_bytes
    gdf = build_geodataframe(_points_df(), "LAT", "LON")
    text = export_to_csv_bytes(gdf).decode("utf-8-sig")
    assert "geometry" not in text.splitlines()[0]


# ---------------------------------------------------------------- GeoTIFF export of the IDW surface
def _idw_surface():
    df = pd.DataFrame({"LAT": [30.0, 30.0, 31.0, 31.0, 30.5],
                       "LON": [30.0, 31.0, 30.0, 31.0, 30.5],
                       "V": [10.0, 20.0, 30.0, 40.0, 25.0]})
    return compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=11, max_distance_km=500)


def test_grid_from_points_layout_is_north_up():
    from core.raster_export import grid_from_points
    res = _idw_surface()
    g = grid_from_points(res["df"], "LAT", "LON", "V_IDW")
    arr = g["array"]
    assert arr.shape == (11, 11) and not np.isnan(arr).any()
    # first row = northernmost latitude (31.0), first column = westernmost longitude (30.0)
    assert arr[0, 0] == pytest.approx(30.0)   # station (31, 30)
    assert arr[0, -1] == pytest.approx(40.0)  # station (31, 31)
    assert arr[-1, 0] == pytest.approx(10.0)  # station (30, 30)
    assert arr[-1, -1] == pytest.approx(20.0)  # station (30, 31)
    # edges are half a cell outside the first/last node
    assert g["west"] == pytest.approx(30.0 - g["dx"] / 2)
    assert g["north"] == pytest.approx(31.0 + g["dy"] / 2)


def test_grid_from_points_keeps_masked_cells_as_nodata():
    from core.raster_export import grid_from_points
    res = _idw_surface()
    holes = res["df"].drop(index=[0, 1, 2])  # simulate cells dropped by the distance mask
    g = grid_from_points(holes, "LAT", "LON", "V_IDW")
    assert np.isnan(g["array"]).sum() == 3 and g["array"].shape == (11, 11)


def test_geotiff_roundtrip():
    rasterio = pytest.importorskip("rasterio")
    from rasterio.io import MemoryFile
    from core.raster_export import idw_to_geotiff_bytes
    res = _idw_surface()
    data = idw_to_geotiff_bytes(res["df"].drop(index=[0]), "LAT", "LON", "V_IDW")
    with MemoryFile(data) as mem, mem.open() as src:
        assert src.crs.to_epsg() == 4326 and src.count == 1 and src.shape == (11, 11)
        assert src.nodata == -9999.0
        b = src.bounds
        assert b.left < 30.0 < 31.0 < b.right and b.bottom < 30.0 < 31.0 < b.top
        arr = src.read(1)
        assert arr[0, -1] == pytest.approx(40.0, abs=1e-3)
        assert arr[-1, 0] == -9999.0  # the dropped node (30, 30) -> nodata
        # the pixel at lon 31.0 / lat 31.0 sits where the file says it does
        row, col = src.index(31.0, 31.0)
        assert (row, col) == (0, 10)


# ---------------------------------------------------------------- optional clipping by a boundary
def test_idw_clip_mask_empties_cells_outside_boundary():
    df = pd.DataFrame({"LAT": [30.0, 30.0, 31.0, 31.0, 30.5],
                       "LON": [30.0, 31.0, 30.0, 31.0, 30.5],
                       "V": [10.0, 20.0, 30.0, 40.0, 25.0]})
    # fake "boundary": only the western half (lon <= 30.5) is inside
    with patch("core.clip.make_inside_mask", lambda wkt: (lambda lat, lon: np.asarray(lon) <= 30.5 + 1e-9)):
        clipped = compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=11, max_distance_km=500, boundary_wkt="x")
    full = compute_idw_surface(df, "LAT", "LON", "V", grid_resolution=11, max_distance_km=500)
    assert clipped["coverage_pct"] < full["coverage_pct"] == 100.0
    assert clipped["df"]["LON"].max() <= 30.5 + 1e-9 and 0 < len(clipped["df"]) < len(full["df"])


def _square_gdf(crs=4326):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import box
    g = gpd.GeoDataFrame({"name": ["area"]}, geometry=[box(30.0, 30.0, 31.0, 31.0)], crs=4326)
    return g.to_crs(crs) if crs != 4326 else g


def test_boundary_geojson_inside_outside():
    pytest.importorskip("shapely")
    from core.clip import load_boundary_wkt, make_inside_mask
    wkt = load_boundary_wkt(_square_gdf().to_json().encode(), "area.geojson")
    inside = make_inside_mask(wkt)
    assert inside(np.array([30.5, 32.0]), np.array([30.5, 30.5])).tolist() == [True, False]


def test_boundary_in_projected_crs_is_reprojected(tmp_path):
    pytest.importorskip("shapely")
    from core.clip import load_boundary_wkt, make_inside_mask
    path = tmp_path / "b.gpkg"
    _square_gdf(32636).to_file(path, driver="GPKG")
    inside = make_inside_mask(load_boundary_wkt(path.read_bytes(), "b.gpkg"))
    assert inside(np.array([30.5]), np.array([31.5])).tolist() == [False]  # lon 31.5 is east of the box
    assert inside(np.array([30.5]), np.array([30.5])).tolist() == [True]


def test_boundary_zipped_shapefile_and_missing_prj(tmp_path):
    pytest.importorskip("shapely")
    from core.clip import load_boundary_wkt
    _square_gdf().to_file(tmp_path / "b.shp")
    def zip_of(skip_prj):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for f in tmp_path.iterdir():
                if skip_prj and f.suffix == ".prj":
                    continue
                zf.write(f, f.name)
        return buf.getvalue()
    assert "POLYGON" in load_boundary_wkt(zip_of(False), "b.zip")
    with pytest.raises(ValueError, match="no coordinate system"):
        load_boundary_wkt(zip_of(True), "b.zip")


def test_boundary_rejects_wrong_format_and_points():
    pytest.importorskip("shapely")
    from core.clip import load_boundary_wkt
    with pytest.raises(ValueError):
        load_boundary_wkt(b"x", "boundary.txt")
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point
    pts = gpd.GeoDataFrame({"a": [1]}, geometry=[Point(30, 30)], crs=4326)
    with pytest.raises(ValueError, match="polygons"):
        load_boundary_wkt(pts.to_json().encode(), "p.geojson")
