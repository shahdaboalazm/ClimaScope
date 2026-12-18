import importlib.util
import io
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from core.loader import load_climate_file, detect_coord_columns
from core.cleaning import clean_climate_data
from core.interpolation import compute_idw_surface
from providers.base import CANONICAL_PARAMETERS
from providers.open_meteo import build_grid_coordinates
from providers.registry import (
    CUSTOM_BBOX_DEFAULT,
    STUDY_AREA_PRESETS,
    get_provider,
    compare_providers_data,
)
from core.crs import build_export_name, get_crs_options
from core.outliers import (
    MIN_SPATIAL_POINTS,
    get_numeric_climate_columns,
    detect_outliers,
    apply_outlier_action,
    style_climate_dataframe,
)
from core.stats import (
    get_climate_unit,
    compute_summary_stats,
    build_monthly_cycle_chart,
    build_distribution_chart,
    analyze_multiyear_trend,
    compute_station_trends,
)
from core.mapping import build_climate_map, build_points_preview_map
from i18n.translations import get_text

from core.brand import APP_NAME
from core.ui import inject_css, localize, page_icon, render_footer, render_hero

st.set_page_config(page_title=APP_NAME, page_icon=page_icon(), layout="wide")

DATA_DIR = Path(__file__).parent / "data"
CURRENT_YEAR = date.today().year


# --- Cached Heavy Computations ---
@st.cache_data(show_spinner=False)
def cached_load(file_bytes: bytes, file_name: str, manual_row):
    buf = io.BytesIO(file_bytes)
    buf.name = file_name
    return load_climate_file(buf, manual_row)


@st.cache_data(show_spinner=False)
def cached_load_sample(file_name: str, manual_row):
    return load_climate_file(str(DATA_DIR / file_name), manual_row)


# API results are cached for an hour: re-running the app must not hit the
# providers again (rate limits) and an identical request returns instantly.
@st.cache_data(show_spinner=False, ttl=3600)
def cached_fetch_point(provider_id, lat, lon, start, end, params_tuple):
    return get_provider(provider_id).fetch_point(lat, lon, start, end, list(params_tuple))


@st.cache_data(show_spinner=False, ttl=3600)
def cached_fetch_regional(provider_id, lat_min, lat_max, lon_min, lon_max, start, end, params_tuple, step):
    return get_provider(provider_id).fetch_regional(
        lat_min, lat_max, lon_min, lon_max, start, end, list(params_tuple), grid_step=step
    )


@st.cache_data(show_spinner=False, ttl=3600)
def cached_fetch_points(provider_id, coords_tuple, start, end, params_tuple):
    return get_provider(provider_id).fetch_points(list(coords_tuple), start, end, list(params_tuple))


@st.cache_data(show_spinner=False)
def cached_geo_bytes(df: pd.DataFrame, lat_col: str, lon_col: str, epsg: int, fmt: str, layer_name: str,
                     credit: str = ""):
    """Build the export file once per (data, CRS, format) instead of on every rerun."""
    from core.geo_export import (
        build_geodataframe,
        export_to_csv_bytes,
        export_to_geojson_bytes,
        export_to_shapefile_zip_bytes,
    )

    gdf = build_geodataframe(df, lat_col, lon_col, target_epsg=epsg)
    if fmt == "geojson":
        return export_to_geojson_bytes(gdf, credit)
    if fmt == "shp":
        return export_to_shapefile_zip_bytes(gdf, layer_name=layer_name, credit=credit)
    return export_to_csv_bytes(gdf, credit)


@st.cache_data(show_spinner=False)
def cached_idw_tif(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str, credit: str = ""):
    from core.raster_export import idw_to_geotiff_bytes

    return idw_to_geotiff_bytes(df, lat_col, lon_col, val_col, credit)


@st.cache_data(show_spinner=False)
def cached_clean(df: pd.DataFrame, lat_col: str, lon_col: str, missing_codes_tuple: tuple):
    return clean_climate_data(df, lat_col, lon_col, list(missing_codes_tuple))


@st.cache_data(show_spinner=False)
def cached_outliers(
    df: pd.DataFrame,
    target_cols_tuple: tuple,
    method: str,
    threshold: float,
    lat_col: str,
    lon_col: str,
):
    return detect_outliers(
        df,
        list(target_cols_tuple),
        method=method,
        threshold=threshold,
        lat_col=lat_col,
        lon_col=lon_col,
    )


@st.cache_data(show_spinner=False)
def cached_station_trends(df: pd.DataFrame, lat_col: str, lon_col: str, value_col: str):
    return compute_station_trends(df, lat_col, lon_col, value_col)


@st.cache_data(show_spinner=False)
def cached_idw(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    val_col: str,
    grid_res: int,
    power: float,
    k: int,
    unit: str,
    lang: str,
    max_distance_km: float,
    boundary_wkt: str | None = None,
    contour_step: float = 0.0,
):
    return compute_idw_surface(
        df,
        lat_col,
        lon_col,
        val_col,
        grid_resolution=grid_res,
        power=power,
        k_neighbors=k,
        unit=unit,
        lang=lang,
        max_distance_km=max_distance_km,
        boundary_wkt=boundary_wkt,
        contour_step=contour_step or None,
    )


@st.cache_data(show_spinner=False)
def cached_boundary(file_bytes: bytes, file_name: str) -> str:
    from core.clip import load_boundary_wkt

    return load_boundary_wkt(file_bytes, file_name)


@st.cache_data(show_spinner=False)
def cached_egypt_boundary() -> str:
    from core.clip import load_egypt_boundary_wkt

    return load_egypt_boundary_wkt()


@st.cache_data(show_spinner=False)
def cached_contours(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str, step: float, fmt: str,
                    credit: str = ""):
    from core.contours import compute_contours, contours_to_geojson_bytes, contours_to_shapefile_zip_bytes

    levels, lines = compute_contours(df, lat_col, lon_col, val_col, step or None)
    if len(levels) == 0:
        return None
    if fmt == "shp":
        return contours_to_shapefile_zip_bytes(levels, lines, "contours", credit)
    return contours_to_geojson_bytes(levels, lines, "LEVEL", credit)


@st.cache_data(show_spinner=False)
def cached_final_map(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str, title: str, unit: str,
                     source_note: str, boundary_wkt: str | None, step: float, fmt: str, value_name: str):
    from core.map_export import build_final_map

    return build_final_map(df, lat_col, lon_col, val_col, title, unit=unit, source_note=source_note,
                           boundary_wkt=boundary_wkt, step=step or None, fmt=fmt,
                           dpi=200 if fmt == "png" else 150, value_name=value_name)


with st.sidebar:
    lang_choice = st.radio("Language / اللغة", ["English", "العربية"], horizontal=True)
    lang = "en" if lang_choice == "English" else "ar"

t = localize(get_text(lang))
inject_css(lang)

if lang == "ar":
    st.markdown(
        """
        <style>
        /* تطبيق RTL على منطقة المحتوى الرئيسية فقط دون التأثير على الشريط الجانبي */
        [data-testid="stMainBlockContainer"],
        .main .block-container {
            direction: rtl;
            text-align: right;
        }
        /* إبقاء الشريط الجانبي بعرضه ومكانه الطبيعي على اليسار */
        [data-testid="stSidebar"] {
            direction: ltr;
            text-align: left;
        }
        /* الحفاظ على اتجاه الأرقام والإحداثيات والخرائط التفاعلية */
        iframe,
        .stTextInput input,
        .stNumberInput input {
            direction: ltr;
            text-align: left;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

# the full hero (with the 3 steps) belongs to the simple mode; the advanced mode gets the compact one
_is_simple = st.session_state.get("ui_mode", "simple") == "simple"
render_hero(lang, compact=not _is_simple)

defaults = {
    "raw_df": None,
    "working_df": None,
    "header_used": None,
    "source_name": "",
    "sample_type": None,
    "source_kind": "file",  # "file" | "sample" | "api"
    "source_meta": None,
    "compare_dfs": None,
}
for key, default in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = default


def _store_dataset(df, row_num, kind, name, meta, sample_type=None, compare=None):
    st.session_state.raw_df = df
    st.session_state.header_used = row_num
    st.session_state.source_kind = kind
    st.session_state.sample_type = sample_type
    st.session_state.source_name = name
    st.session_state.source_meta = meta
    st.session_state.compare_dfs = compare


def _year_inputs(provider_min_year: int, key_prefix: str, c_a, c_b):
    """Start/end year inputs bounded by the real current year (no stale hard-coded 2025)."""
    default_end = max(CURRENT_YEAR - 1, provider_min_year)
    default_start = max(default_end - 9, provider_min_year)
    with c_a:
        s = st.number_input(t["nasa_start"], min_value=provider_min_year, max_value=CURRENT_YEAR,
                            value=default_start, step=1, key=f"{key_prefix}_start")
    with c_b:
        e = st.number_input(t["nasa_end"], min_value=provider_min_year, max_value=CURRENT_YEAR,
                            value=default_end, step=1, key=f"{key_prefix}_end")
    return int(s), int(e)

def _open_in_advanced(df, label, meta):
    """Button callback from Simple mode: load its data into the Advanced workspace."""
    _store_dataset(df, 1, "api", label, meta)
    st.session_state.ui_mode = "advanced"


ui_mode = st.sidebar.radio(
    t["ui_mode_label"], ["simple", "advanced"], key="ui_mode", format_func=lambda v: t[f"ui_mode_{v}"]
)
if ui_mode == "simple":
    from simple_mode import render_simple

    render_simple(t, lang, _open_in_advanced)
    render_footer(lang, t["about_title"])
    st.stop()

# --- 1. Multi-Source Data Ingestion ---
source_options = [
    t["source_nasa"],
    t["source_open_meteo"],
    t["source_compare"],
    t["source_file"],
]
source_mode = st.selectbox(t["source_mode_label"], source_options)

if source_mode == t["source_file"]:
    uploaded_file = st.file_uploader(t["upload_label"], type=["csv", "xlsx", "xls"])
    with st.expander(t["file_more"]):
        use_sample = st.button(t["sample_btn"], use_container_width=True)
        use_trend_sample = st.button(t["sample_trend_btn"], use_container_width=True)
        manual_check = st.checkbox(t["manual_header_chk"])
        manual_row = st.number_input(t["manual_header_num"], min_value=1, value=1, step=1) if manual_check else None

    try:
        if use_sample:
            df, row_num = cached_load_sample("sample_nasa_power.csv", manual_row)
            _store_dataset(
                df, row_num, "sample", "",
                {"provider": "Sample Spatial Grid", "resolution": "0.5°", "period": "Annual Climatology"},
                sample_type="spatial",
            )
        elif use_trend_sample:
            df, row_num = cached_load_sample("sample_multiyear.csv", manual_row)
            _store_dataset(
                df, row_num, "sample", "",
                {"provider": "Sample Multi-Year Stations", "resolution": "Station Points", "period": "2010–2024"},
                sample_type="trend",
            )
        elif uploaded_file is not None:
            df, row_num = cached_load(uploaded_file.getvalue(), uploaded_file.name, manual_row)
            _store_dataset(
                df, row_num, "file", uploaded_file.name,
                {"provider": f"Uploaded File ({uploaded_file.name})", "resolution": "Auto-detected", "period": "From Dataset"},
            )
    except Exception as e:
        st.error(f"{e}")

elif source_mode in (t["source_nasa"], t["source_open_meteo"]):
    provider_id = "nasa_power" if source_mode == t["source_nasa"] else "open_meteo"
    provider = get_provider(provider_id)

    st.caption(f"**{provider.name}** — {provider.get_capabilities_summary(lang)}")

    query_mode = st.radio(t["nasa_type_label"], [t["nasa_regional"], t["nasa_point"]], horizontal=True)

    avail_params = provider.supported_params
    n_c1, n_c2, n_c3 = st.columns([2.2, 1, 1])
    with n_c1:
        selected_params = st.multiselect(
            t["nasa_params"],
            avail_params,
            default=[p for p in ["T2M", "PRECTOTCORR"] if p in avail_params],
            format_func=lambda k: f"{k} — {CANONICAL_PARAMETERS[k][lang]} ({CANONICAL_PARAMETERS[k]['unit']})",
        )
    start_yr, end_yr = _year_inputs(provider.min_year, f"yr_{provider_id}", n_c2, n_c3)

    regional = query_mode == t["nasa_regional"]
    years_valid = (end_yr > start_yr) if (regional and provider_id == "nasa_power") else (end_yr >= start_yr)
    if not years_valid:
        st.warning(t["years_invalid"])

    grid_step = 0.5
    grid_valid = True

    if regional:
        preset_name = st.selectbox(t["nasa_preset"], list(STUDY_AREA_PRESETS.keys()), index=1)
        preset_vals = STUDY_AREA_PRESETS[preset_name] or CUSTOM_BBOX_DEFAULT
        b1, b2, b3, b4 = st.columns(4)
        with b1:
            lat_min = st.number_input(t["lat_min"], value=preset_vals[0], step=0.5)
        with b2:
            lat_max = st.number_input(t["lat_max"], value=preset_vals[1], step=0.5)
        with b3:
            lon_min = st.number_input(t["lon_min"], value=preset_vals[2], step=0.5)
        with b4:
            lon_max = st.number_input(t["lon_max"], value=preset_vals[3], step=0.5)

        if provider.max_grid_points:
            grid_step = st.select_slider(t["grid_step_label"], options=[0.25, 0.5, 0.75, 1.0], value=0.5)
            try:
                _, _, n_lat, n_lon = build_grid_coordinates(lat_min, lat_max, lon_min, lon_max, grid_step)
                total_pts = n_lat * n_lon
                if total_pts > provider.max_grid_points:
                    st.warning(t["grid_over_limit"].format(total=total_pts, limit=provider.max_grid_points))
                    grid_valid = False
                else:
                    st.info(t["grid_preview"].format(n_lat=n_lat, n_lon=n_lon, total=total_pts, limit=provider.max_grid_points))
            except Exception as e:
                st.warning(f"{e}")
                grid_valid = False
    else:
        p1, p2 = st.columns(2)
        with p1:
            pt_lat = st.number_input(t["lat_point"], value=29.97, format="%.4f", step=0.1)
        with p2:
            pt_lon = st.number_input(t["lon_point"], value=30.94, format="%.4f", step=0.1)

    can_fetch = bool(selected_params) and years_valid and grid_valid
    if st.button(t["fetch_btn"], type="primary", disabled=not can_fetch):
        with st.spinner(t["fetching_msg"].format(provider=provider.name)):
            try:
                if regional:
                    df, row_num, meta = cached_fetch_regional(
                        provider_id, float(lat_min), float(lat_max), float(lon_min), float(lon_max),
                        start_yr, end_yr, tuple(selected_params), float(grid_step),
                    )
                    src_label = f"{provider.short_name} ({lat_min}–{lat_max}°N, {lon_min}–{lon_max}°E)"
                else:
                    df, row_num, meta = cached_fetch_point(
                        provider_id, float(pt_lat), float(pt_lon), start_yr, end_yr, tuple(selected_params)
                    )
                    src_label = f"{provider.short_name} ({pt_lat:.2f}°N, {pt_lon:.2f}°E)"
                _store_dataset(df, row_num, "api", src_label, meta)
            except Exception as e:
                st.error(f"{e}")

else:
    # --- Multi-Source Comparison Mode (NASA POWER vs Open-Meteo ERA5) ---
    # Both sources are queried at the SAME coordinates (the NASA cell centres), so
    # the differences measure the data sources, not a location mismatch.
    st.info(t["compare_note"])
    nasa_prov = get_provider("nasa_power")
    om_prov = get_provider("open_meteo")

    comp_mode = st.radio(t["nasa_type_label"], [t["nasa_point"], t["nasa_regional"]], horizontal=True)
    shared_params = [p for p in nasa_prov.supported_params if p in om_prov.supported_params]

    c_p1, c_p2, c_p3 = st.columns([2, 1, 1])
    with c_p1:
        comp_param = st.selectbox(
            t["select_param"],
            shared_params,
            format_func=lambda k: f"{k} — {CANONICAL_PARAMETERS[k][lang]} ({CANONICAL_PARAMETERS[k]['unit']})",
        )
    c_start, c_end = _year_inputs(1981, "yr_compare", c_p2, c_p3)
    comp_regional = comp_mode == t["nasa_regional"]
    comp_years_valid = (c_end > c_start) if comp_regional else (c_end >= c_start)
    if not comp_years_valid:
        st.warning(t["years_invalid"])

    if not comp_regional:
        cp1, cp2 = st.columns(2)
        with cp1:
            c_lat = st.number_input(t["lat_point"], value=29.97, format="%.4f", step=0.1)
        with cp2:
            c_lon = st.number_input(t["lon_point"], value=30.94, format="%.4f", step=0.1)
    else:
        preset_name = st.selectbox(t["nasa_preset"], list(STUDY_AREA_PRESETS.keys()), index=1)
        preset_vals = STUDY_AREA_PRESETS[preset_name] or CUSTOM_BBOX_DEFAULT
        cb1, cb2, cb3, cb4 = st.columns(4)
        with cb1:
            c_lat_min = st.number_input(t["lat_min"], value=preset_vals[0], step=0.5)
        with cb2:
            c_lat_max = st.number_input(t["lat_max"], value=preset_vals[1], step=0.5)
        with cb3:
            c_lon_min = st.number_input(t["lon_min"], value=preset_vals[2], step=0.5)
        with cb4:
            c_lon_max = st.number_input(t["lon_max"], value=preset_vals[3], step=0.5)

    if st.button(t["compare_btn"], type="primary", disabled=not comp_years_valid):
        with st.spinner(t["fetching_msg"].format(provider="NASA POWER & Open-Meteo ERA5")):
            try:
                if not comp_regional:
                    df_nasa, _, _ = cached_fetch_point(
                        "nasa_power", float(c_lat), float(c_lon), c_start, c_end, (comp_param,)
                    )
                    df_om, _, om_meta = cached_fetch_point(
                        "open_meteo", float(c_lat), float(c_lon), c_start, c_end, (comp_param,)
                    )
                    src_label = f"Comparison: NASA vs ERA5 ({c_lat:.2f}°N, {c_lon:.2f}°E)"
                else:
                    df_nasa, _, _ = cached_fetch_regional(
                        "nasa_power", float(c_lat_min), float(c_lat_max), float(c_lon_min), float(c_lon_max),
                        c_start, c_end, (comp_param,), 0.5,
                    )
                    cells = (
                        df_nasa[["LAT", "LON"]].apply(pd.to_numeric, errors="coerce").dropna()
                        .drop_duplicates().round(4)
                    )
                    coords = tuple((float(a), float(b)) for a, b in cells.itertuples(index=False))
                    df_om, _, om_meta = cached_fetch_points(
                        "open_meteo", coords, c_start, c_end, (comp_param,)
                    )
                    src_label = f"Comparison: NASA vs ERA5 ({c_lat_min}–{c_lat_max}°N, {c_lon_min}–{c_lon_max}°E)"

                _store_dataset(
                    df_nasa, 1, "api", src_label,
                    {
                        "provider": "NASA POWER vs. Open-Meteo ERA5",
                        "resolution": "0.5° × 0.625° (~55 km) vs 0.25° (~28 km), same coordinates",
                        "period": f"{c_start}–{c_end}",
                        "notes": om_meta.get("notes", []),
                    },
                    compare=(df_nasa, df_om, comp_param),
                )
            except Exception as e:
                st.error(f"{e}")

# --- 2. Core Pipeline & Tabbed Workspace ---
if st.session_state.raw_df is not None:
    df = st.session_state.raw_df
    if st.session_state.sample_type == "spatial":
        display_name = t["sample_name"]
    elif st.session_state.sample_type == "trend":
        display_name = t["sample_trend_name"]
    else:
        display_name = st.session_state.source_name

    st.success(t["load_success"].format(name=display_name, row=st.session_state.header_used))
    if st.session_state.source_meta:
        m = st.session_state.source_meta
        st.caption(t["provenance_badge"].format(provider=m["provider"], resolution=m["resolution"], period=m["period"]))
        for note in m.get("notes", []):
            st.caption(f"{note}")
        from core.credits import data_notice_md

        _credit = data_notice_md(m.get("provider", ""), lang)
        if _credit:
            st.caption(_credit)

    cols = df.columns.tolist()
    auto_lat, auto_lon = detect_coord_columns(cols)

    if auto_lat and auto_lon:
        preview_map = build_points_preview_map(df, auto_lat, auto_lon, lang=lang)
        if preview_map is not None:
            n_pts = len(df[[auto_lat, auto_lon]].drop_duplicates())
            with st.expander(t["points_map"].format(n=n_pts), expanded=True):
                st_folium(preview_map, height=320, use_container_width=True, returned_objects=[])

    c1, c2, c3 = st.columns(3)
    with c1:
        lat_index = cols.index(auto_lat) if auto_lat in cols else 0
        lat_col = st.selectbox(t["lat_col"], cols, index=lat_index)
    with c2:
        lon_index = cols.index(auto_lon) if auto_lon in cols else min(1, len(cols) - 1)
        lon_col = st.selectbox(t["lon_col"], cols, index=lon_index)
    with c3:
        missing_input = st.text_input(t["missing_codes"], value="-999, -9999")

    missing_codes = []
    for item in missing_input.split(","):
        item = item.strip()
        if item:
            try:
                missing_codes.append(float(item))
            except ValueError:
                pass

    cleaned_df, report = cached_clean(df, lat_col, lon_col, tuple(missing_codes))

    param_col = next((c for c in cleaned_df.columns if c.upper() == "PARAMETER"), None)
    selected_param = None
    selected_param_label = ""
    if param_col:
        params = cleaned_df[param_col].dropna().unique().tolist()
        selected_param = st.selectbox(t["select_param"], params)
        selected_param_label = f"({selected_param})"
        filtered_df = cleaned_df[cleaned_df[param_col] == selected_param].reset_index(drop=True)
    else:
        filtered_df = cleaned_df

    numeric_cols = get_numeric_climate_columns(filtered_df, lat_col, lon_col)

    if numeric_cols:
        default_stat_idx = next((i for i, c in enumerate(numeric_cols) if c.upper() == "ANN"), len(numeric_cols) - 1)
        g_c1, g_c2 = st.columns(2)
        with g_c1:
            analysis_col = st.selectbox(t["select_var"], numeric_cols, index=default_stat_idx)
        st.session_state.selected_var = analysis_col
        climate_unit = get_climate_unit(
            selected_param, analysis_col, canonical=st.session_state.source_kind == "api"
        )

        final_df = filtered_df.copy()
        station_trends_df = pd.DataFrame()
        idw_result = None

        tab1, tab2, tab3, tab4 = st.tabs([
            t["tab_clean"],
            t["tab_stats"],
            t["tab_map"],
            t["tab_export"],
        ])

        # --- TAB 1: Cleaning & Outliers ---
        with tab1:
            st.subheader(t["cleaning_header"])
            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric(t["m_initial"], report["initial_rows"])
            m2.metric(t["m_missing"], report["missing_replaced"])
            m3.metric(t["m_dups"], report["duplicates_dropped"])
            m4.metric(t["m_invalid"], report["invalid_coords_dropped"])
            m5.metric(t["m_final"], report["final_rows"])

            st.divider()
            st.subheader(t["outliers_header"])

            year_col = next((c for c in filtered_df.columns if c.upper() == "YEAR"), None)
            unique_years_cnt = int(filtered_df[year_col].nunique(dropna=True)) if year_col else 1
            unique_stations_cnt = int(len(filtered_df.drop_duplicates(subset=[lat_col, lon_col])))

            method_options = ["Spatial Outlier (KNN)", "Temporal Outlier (Station)", "IQR"]
            default_method_idx = 1 if (unique_years_cnt >= 4 and unique_stations_cnt < 20) else 0

            o1, o2, o3 = st.columns([1.3, 1, 2])
            with o1:
                outlier_method = st.selectbox(t["outlier_method"], method_options, index=default_method_idx)
            with o2:
                default_thresh = 1.5 if outlier_method == "IQR" else 3.0
                threshold = st.number_input(t["outlier_thresh"], min_value=0.5, value=default_thresh, step=0.1)
            with o3:
                target_cols = st.multiselect(t["outlier_cols"], numeric_cols, default=numeric_cols)

            if outlier_method == "Spatial Outlier (KNN)":
                st.caption(t["method_help_spatial"])
            elif outlier_method == "Temporal Outlier (Station)":
                st.caption(t["method_help_temporal"])
            else:
                st.caption(t["method_help_iqr"])

            outlier_mask, outlier_meta = cached_outliers(
                filtered_df,
                tuple(target_cols),
                outlier_method,
                float(threshold),
                lat_col,
                lon_col,
            )

            if outlier_meta.get("skipped"):
                st.warning(t["warn_spatial_skipped"].format(count=outlier_meta["count"], min=MIN_SPATIAL_POINTS))
            elif outlier_meta.get("warning_type") == "spatial_few_points":
                st.warning(t["warn_spatial_few"].format(count=outlier_meta["count"]))
            elif outlier_meta.get("warning_type") == "temporal_few_years":
                st.warning(t["warn_temporal_few"].format(count=outlier_meta["count"]))

            total_outliers = int(outlier_mask.sum().sum())
            affected_rows = int(outlier_mask.any(axis=1).sum())

            if total_outliers > 0:
                st.warning(t["outliers_found"].format(count=total_outliers, rows=affected_rows))
            else:
                st.info(t["outliers_none"])

            action_options = [t["act_keep"], t["act_null"], t["act_drop"]]
            action_label = st.radio(t["outlier_action_label"], action_options, horizontal=True)

            if action_label == t["act_null"]:
                selected_action = "nullify"
            elif action_label == t["act_drop"]:
                selected_action = "drop_rows"
            else:
                selected_action = "keep"

            final_df = apply_outlier_action(filtered_df, outlier_mask, selected_action)
            st.session_state.working_df = final_df

            if selected_action == "keep" and total_outliers > 0:
                only_outliers = st.checkbox(t["filter_outliers_only"].format(rows=affected_rows))
                if only_outliers:
                    row_filter = outlier_mask.any(axis=1)
                    view_df = final_df[row_filter]
                    view_mask = outlier_mask[row_filter]
                else:
                    view_df = final_df
                    view_mask = outlier_mask
                st.dataframe(style_climate_dataframe(view_df, lat_col, lon_col, view_mask), use_container_width=True)
            else:
                st.dataframe(style_climate_dataframe(final_df, lat_col, lon_col), use_container_width=True)

        # Compute time-scoped DataFrame shared by Tabs 2, 3, and 4
        year_col_final = next((c for c in final_df.columns if c.upper() == "YEAR"), None)
        available_years = (
            sorted(pd.to_numeric(final_df[year_col_final], errors="coerce").dropna().astype(int).unique().tolist())
            if year_col_final
            else []
        )

        scope_slug = ""
        if len(available_years) > 1:
            with g_c2:
                scope_options = [t["scope_mean"]] + [t["scope_year"].format(year=y) for y in available_years]
                selected_scope = st.selectbox(t["time_scope_label"], scope_options)

            if selected_scope == t["scope_mean"]:
                agg_cols = {c: "mean" for c in numeric_cols if c in final_df.columns}
                scoped_df = final_df.groupby([lat_col, lon_col], as_index=False).agg(agg_cols)
                scope_badge = f"{t['scope_mean']} ({available_years[0]}–{available_years[-1]})"
                scope_slug = "AllYearsMean"
            else:
                chosen_year = available_years[scope_options.index(selected_scope) - 1]
                scoped_df = final_df[
                    pd.to_numeric(final_df[year_col_final], errors="coerce") == chosen_year
                ].reset_index(drop=True)
                scope_badge = t["scope_year"].format(year=chosen_year)
                scope_slug = str(chosen_year)
        elif len(available_years) == 1:
            scoped_df = final_df.copy()
            scope_badge = t["scope_year"].format(year=available_years[0])
            scope_slug = str(available_years[0])
        else:
            scoped_df = final_df.copy()
            scope_badge = ""

        # --- TAB 2: Statistics & Multi-Year Trend ---
        with tab2:
            st.subheader(t["stats_header"])
            summary = compute_summary_stats(scoped_df, analysis_col)
            if summary:
                s1, s2, s3, s4, s5 = st.columns(5)
                s1.metric(t["s_mean"], f"{summary['mean']:.2f}")
                s2.metric(t["s_max"], f"{summary['max']:.2f}")
                s3.metric(t["s_min"], f"{summary['min']:.2f}")
                s4.metric(t["s_std"], f"{summary['std']:.2f}")
                s5.metric(t["s_median"], f"{summary['median']:.2f}")

            chart_c1, chart_c2 = st.columns(2)
            with chart_c1:
                monthly_fig = build_monthly_cycle_chart(scoped_df, selected_param_label, unit=climate_unit, lang=lang)
                if monthly_fig:
                    st.plotly_chart(monthly_fig, use_container_width=True)
                else:
                    st.info(t["no_monthly"])

            with chart_c2:
                n_stations_here = len(scoped_df[[lat_col, lon_col]].drop_duplicates())
                dist_fig = (
                    build_distribution_chart(scoped_df, analysis_col, scope_label=scope_badge, unit=climate_unit, lang=lang)
                    if n_stations_here >= 5 else None
                )
                if dist_fig:
                    st.plotly_chart(dist_fig, use_container_width=True)
                else:
                    st.info(t["dist_few"])

            trend_res = analyze_multiyear_trend(
                final_df, analysis_col, unit=climate_unit, lang=lang, lat_col=lat_col, lon_col=lon_col
            )
            if trend_res:
                st.divider()
                st.markdown(f"#### {t['trend_header']}")
                _both = trend_res["linear_p"] < 0.05 and trend_res["mk_p"] < 0.05
                (st.success if _both else st.info)(trend_res["interpretation"])
                if trend_res["low_confidence"]:
                    st.warning(t["warn_trend_short"].format(years=trend_res["years_count"]))
                if trend_res.get("station_adjusted"):
                    st.info(t["warn_trend_unbalanced"].format(
                        min=trend_res["stations_min"], max=trend_res["stations_max"], total=trend_res["n_stations"]
                    ))

                t1, t2, t3, t4, t5 = st.columns(5)
                t1.metric(t["t_years"], trend_res["years_count"])
                t2.metric(t["t_slope"], f"{trend_res['linear_slope']:+.4f}")
                t3.metric(t["t_r2"], f"{trend_res['r_squared']:.3f}")
                t4.metric(t["t_lin_p"], f"{trend_res['linear_p']:.4f}")
                t5.metric(t["t_mk"], f"{trend_res['mk_p']:.4f}")
                st.plotly_chart(trend_res["figure"], use_container_width=True)

                station_trends_df = cached_station_trends(final_df, lat_col, lon_col, analysis_col)
            else:
                st.caption(t["trend_note"])

        # --- TAB 3: Interactive Map & IDW Spatial Interpolation ---
        with tab3:
            st.subheader(t["map_header"])

            map_ctrl1, map_ctrl2 = st.columns(2)
            with map_ctrl1:
                if not station_trends_df.empty:
                    layer_choices = [
                        t["map_layer_var"].format(var=analysis_col),
                        t["map_layer_trend"],
                    ]
                    selected_layer = st.radio(t["map_layer_label"], layer_choices, horizontal=True)
                    is_trend_layer = selected_layer == t["map_layer_trend"]
                else:
                    is_trend_layer = False

            # Grid cells for regular grids, circles for scattered stations (detected automatically).
            display_mode = "auto"

            param_prefix = f"{selected_param} — " if selected_param else ""
            if is_trend_layer:
                map_df_to_plot = station_trends_df
                map_val_col = "slope"
                map_unit = f"{climate_unit}/year"
                map_title = param_prefix + t["map_title_trend"].format(
                    var=analysis_col, y0=available_years[0], y1=available_years[-1]
                )
            else:
                map_df_to_plot = scoped_df
                map_val_col = analysis_col
                map_unit = climate_unit
                scope_part = f" ({scope_badge})" if scope_badge else ""
                map_title = f"{param_prefix}{analysis_col}{scope_part}"

            climate_map = build_climate_map(
                map_df_to_plot,
                lat_col,
                lon_col,
                map_val_col,
                map_title=map_title,
                unit=map_unit,
                display_mode=display_mode,
                is_trend_map=is_trend_layer,
                lang=lang,
            )
            if climate_map:
                st_folium(
                    climate_map,
                    use_container_width=True,
                    height=480,
                    returned_objects=[],
                )
            else:
                st.warning(t["map_empty"])

            st.divider()
            st.subheader(t["idw_header"])
            st.caption(t["idw_desc"])

            idw_box = st.expander(t["idw_settings"])
            idw_c1, idw_c2, idw_c3, idw_c4 = idw_box.columns(4)
            with idw_c1:
                idw_res_choice = st.selectbox(
                    t["idw_grid_size"],
                    [50, 100, 200, 250, 300],
                    index=2,
                    format_func=lambda n: f"{n} × {n} ({n*n:,} cells)",
                )
            with idw_c2:
                idw_power = st.slider(t["idw_power"], min_value=1.0, max_value=4.0, value=2.0, step=0.5)
            with idw_c3:
                idw_k = st.slider(t["idw_neighbors"], min_value=3, max_value=16, value=8, step=1)
            with idw_c4:
                idw_maxdist = st.number_input(
                    t["idw_maxdist"], min_value=0, max_value=2000, value=0, step=10, help=t["idw_maxdist_help"]
                )

            from core.clip import egypt_boundary_available

            clip_opts = [t["clip_none"]]
            if egypt_boundary_available():
                clip_opts.append(t["clip_egypt"])
            clip_opts.append(t["clip_upload_opt"])
            clip_choice = idw_box.radio(t["clip_mode"], clip_opts, horizontal=True)
            ct1, ct2 = idw_box.columns(2)
            contour_step = ct1.selectbox(
                t["contour_step"], [0.0, 0.5, 1.0, 2.0, 5.0],
                format_func=lambda v: t["contour_auto"] if v == 0 else f"{v:g}",
            )

            boundary_wkt = None
            if clip_choice == t["clip_egypt"]:
                try:
                    boundary_wkt = cached_egypt_boundary()
                except Exception as e:
                    st.error(f"{e}")
            elif clip_choice == t["clip_upload_opt"]:
                boundary_file = idw_box.file_uploader(
                    t["clip_upload"], type=["zip", "geojson", "json", "gpkg"], help=t["clip_help"]
                )
                if boundary_file is not None:
                    try:
                        boundary_wkt = cached_boundary(boundary_file.getvalue(), boundary_file.name)
                    except Exception as e:
                        st.error(f"{e}")

            idw_result = cached_idw(
                scoped_df,
                lat_col,
                lon_col,
                analysis_col,
                int(idw_res_choice),
                float(idw_power),
                int(idw_k),
                climate_unit,
                lang,
                float(idw_maxdist),
                boundary_wkt,
                float(contour_step),
            )
            st.session_state["idw_ctx"] = {"boundary_wkt": boundary_wkt, "step": float(contour_step)}
            if idw_result and boundary_wkt and idw_result["coverage_pct"] == 0:
                st.warning(t["clip_empty"])
                idw_result = None
            if idw_result:
                if idw_result["n_stations"] < 10:
                    st.warning(t["idw_few"].format(count=idw_result["n_stations"]))
                st.plotly_chart(idw_result["figure"], use_container_width=True)
                st.caption(t["idw_coverage"].format(
                    pct=idw_result["coverage_pct"], radius=idw_result["radius_km"]
                ))
            else:
                st.info(t["idw_not_enough"])

        # --- TAB 4: GIS Export & Multi-Source Comparison ---
        with tab4:
            st.subheader(t["export_header"])

            if scoped_df.empty:
                st.info(t["map_empty"])
            else:
                crs_options = get_crs_options(scoped_df, lat_col, lon_col)
                selected_crs_label = st.selectbox(t["crs_label"], list(crs_options.keys()), help=t["crs_help"])
                target_epsg = crs_options[selected_crs_label]
                if target_epsg != 4326:
                    st.caption(t["geojson_note"])

                name_base = [selected_param, analysis_col, scope_slug]
                crs_tag = f"EPSG{target_epsg}"

                from core.credits import export_credit_text

                export_credit = export_credit_text((st.session_state.source_meta or {}).get("provider", ""))

                def _dl(container, label, df_, fmt, layer, mime, parts, ext, epsg_tag):
                    # GeoJSON is always written in WGS84, so its file name says EPSG4326.
                    container.download_button(
                        label=label,
                        data=cached_geo_bytes(df_, lat_col, lon_col, target_epsg, fmt, layer, export_credit),
                        file_name=build_export_name(*parts, epsg_tag, ext=ext),
                        mime=mime,
                        use_container_width=True,
                    )

                e1, e2, e3 = st.columns(3)
                _dl(e1, t["dl_geojson"], scoped_df, "geojson", "climate_points", "application/geo+json",
                    name_base, "geojson", "EPSG4326")
                _dl(e2, t["dl_shp"], scoped_df, "shp", "climate_points", "application/zip",
                    name_base, "zip", crs_tag)
                _dl(e3, t["dl_csv"], scoped_df, "csv", "climate_points", "text/csv",
                    name_base, "csv", crs_tag)

                if not station_trends_df.empty:
                    st.markdown(f"##### {t['trend_export_title']}")
                    te1, te2 = st.columns(2)
                    tparts = name_base[:2] + ["TrendSlope"]
                    _dl(te1, t["dl_trend_geojson"], station_trends_df, "geojson", "climate_trend",
                        "application/geo+json", tparts, "geojson", "EPSG4326")
                    _dl(te2, t["dl_trend_shp"], station_trends_df, "shp", "climate_trend",
                        "application/zip", tparts, "zip", crs_tag)

                if idw_result:
                    st.markdown(f"##### {t['idw_export_title']}")
                    ie1, ie2 = st.columns(2)
                    iparts = name_base + ["IDW"]
                    if importlib.util.find_spec("rasterio") is not None:
                        idw_val_col = next(c for c in idw_result["df"].columns if str(c).endswith("_IDW"))
                        try:
                            ie1.download_button(
                                label=t["dl_idw_tif"],
                                data=cached_idw_tif(idw_result["df"], lat_col, lon_col, idw_val_col, export_credit),
                                file_name=build_export_name(*iparts, "EPSG4326", ext="tif"),
                                mime="image/tiff",
                                use_container_width=True,
                                type="primary",
                            )
                        except Exception as e:
                            ie1.warning(f"GeoTIFF: {e}")
                    else:
                        ie1.warning(t["tif_missing"])
                    _dl(ie2, t["dl_idw_csv"], idw_result["df"], "csv", "climate_idw",
                        "text/csv", iparts, "csv", crs_tag)
                    st.caption(t["tif_note"])

                    ctx = st.session_state.get("idw_ctx", {})
                    st.markdown(f"##### {t['final_map_title']}")
                    st.caption(t["final_map_note"])
                    idw_val_col = idw_result["value_col"]
                    fm_title = f"{selected_param} - {analysis_col}" + (f" ({scope_badge})" if scope_badge else "")
                    _m = st.session_state.source_meta or {}
                    fm_source = t["final_map_source"].format(
                        src=f"{_m.get('provider', 'climate data')} {_m.get('period', '')}".strip())
                    fm1, fm2 = st.columns(2)
                    for col_, fmt_, lab_, mime_ in ((fm1, "png", t["dl_map_png"], "image/png"),
                                                    (fm2, "pdf", t["dl_map_pdf"], "application/pdf")):
                        try:
                            col_.download_button(
                                label=lab_,
                                data=cached_final_map(idw_result["df"], lat_col, lon_col, idw_val_col, fm_title,
                                                      climate_unit, fm_source, ctx.get("boundary_wkt"),
                                                      ctx.get("step", 0.0), fmt_, str(analysis_col)),
                                file_name=build_export_name(*iparts, "Map", ext=fmt_),
                                mime=mime_, use_container_width=True,
                                type="primary" if fmt_ == "png" else "secondary",
                            )
                        except Exception as e:
                            col_.warning(f"{fmt_.upper()}: {e}")
                    if importlib.util.find_spec("contourpy") is not None:
                        k1, k2 = st.columns(2)
                        for col_, fmt_, lab_, mime_, ext_ in (
                            (k1, "geojson", t["dl_contour_geojson"], "application/geo+json", "geojson"),
                            (k2, "shp", t["dl_contour_shp"], "application/zip", "zip")):
                            try:
                                data_ = cached_contours(idw_result["df"], lat_col, lon_col, idw_val_col,
                                                        ctx.get("step", 0.0), fmt_, export_credit)
                                if data_:
                                    col_.download_button(
                                        label=lab_, data=data_,
                                        file_name=build_export_name(*iparts, "Contours",
                                                                    "EPSG4326", ext=ext_),
                                        mime=mime_, use_container_width=True)
                            except Exception as e:
                                col_.warning(f"{lab_}: {e}")

            # Multi-Source Comparison Panel (if active)
            if st.session_state.compare_dfs is not None:
                import plotly.express as px

                st.divider()
                df_nasa, df_om, comp_param = st.session_state.compare_dfs
                unit_str = CANONICAL_PARAMETERS.get(comp_param, {}).get("unit", "")
                comp_res = compare_providers_data(
                    df_nasa, "NASA_POWER", df_om, "OpenMeteo_ERA5", comp_param, "ANN", max_match_deg=0.01
                )
                if comp_res:
                    comp_df, c_metrics = comp_res
                    st.subheader(t["compare_header"])
                    cm1, cm2, cm3, cm4, cm5 = st.columns(5)
                    cm1.metric(t["c_pairs"], c_metrics["n_pairs"])
                    cm2.metric(t["c_bias"], f"{c_metrics['bias']:+.3f} {unit_str}")
                    cm3.metric(t["c_mae"], f"{c_metrics['mae']:.3f} {unit_str}")
                    cm4.metric(t["c_rmse"], f"{c_metrics['rmse']:.3f} {unit_str}")
                    cm5.metric(t["c_corr"], f"{c_metrics['r']:.3f}" if pd.notna(c_metrics["r"]) else "N/A")
                    if c_metrics.get("n_unmatched"):
                        st.caption(t["c_unmatched"].format(n=c_metrics["n_unmatched"]))

                    if comp_df["YEAR"].nunique() > 1:
                        yr_comp = comp_df.groupby("YEAR", as_index=False)[
                            ["NASA_POWER (ANN)", "OpenMeteo_ERA5 (ANN)"]
                        ].mean()
                        fig_comp = px.line(
                            yr_comp,
                            x="YEAR",
                            y=["NASA_POWER (ANN)", "OpenMeteo_ERA5 (ANN)"],
                            markers=True,
                            title=f"{comp_param} Annual Comparison ({unit_str})",
                        )
                        fig_comp.update_layout(height=340, yaxis_title=unit_str, legend_title="Source")
                        st.plotly_chart(fig_comp, use_container_width=True)

                    st.dataframe(comp_df, use_container_width=True)
    else:
        st.session_state.working_df = filtered_df
        st.dataframe(style_climate_dataframe(filtered_df, lat_col, lon_col), use_container_width=True)

render_footer(lang, t["about_title"])
