import branca.colormap as cm
import folium
import numpy as np
import pandas as pd

from core.palettes import choose_palette, css_gradient, palette_colors, symmetric_range


def detect_regular_grid_step(map_df: pd.DataFrame, lat_col: str, lon_col: str) -> tuple[float, float] | None:
    """
    Detect true regular grid resolution (dlat, dlon).
    Returns None if data represents scattered stations to prevent false spatial coverage/overlap.
    """
    n = len(map_df)
    if n < 9:
        return None

    unique_lats = np.sort(map_df[lat_col].unique())
    unique_lons = np.sort(map_df[lon_col].unique())

    if len(unique_lats) < 3 or len(unique_lons) < 3:
        return None

    lat_diffs = np.diff(unique_lats)
    lon_diffs = np.diff(unique_lons)
    lat_diffs = lat_diffs[lat_diffs > 1e-5]
    lon_diffs = lon_diffs[lon_diffs > 1e-5]

    if len(lat_diffs) == 0 or len(lon_diffs) == 0:
        return None

    dlat = float(np.min(lat_diffs))
    dlon = float(np.min(lon_diffs))

    # التحقق من انتظام المسافات وكثافة الشبكة (استبعاد المحطات المتفرقة)
    lat_cv = float(np.std(lat_diffs) / np.mean(lat_diffs))
    lon_cv = float(np.std(lon_diffs) / np.mean(lon_diffs))
    fill_ratio = n / float(len(unique_lats) * len(unique_lons))

    if lat_cv > 0.25 or lon_cv > 0.25 or fill_ratio < 0.35:
        return None

    if 0.01 <= dlat <= 5.0 and 0.01 <= dlon <= 5.0:
        return dlat, dlon
    return None


def _compute_safe_cell_size(map_df: pd.DataFrame, lat_col: str, lon_col: str) -> tuple[float, float]:
    """Compute non-overlapping cell dimensions if user manually forces grid mode on scattered points."""
    grid_step = detect_regular_grid_step(map_df, lat_col, lon_col)
    if grid_step is not None:
        return grid_step

    lats = map_df[lat_col].to_numpy(dtype=float)
    lons = map_df[lon_col].to_numpy(dtype=float)
    n = len(map_df)
    if n < 2:
        return 0.25, 0.25

    min_half_lat = 0.25
    min_half_lon = 0.25
    for i in range(n):
        dlat = np.abs(lats - lats[i])
        dlon = np.abs(lons - lons[i])
        other = np.arange(n) != i
        # نصف المسافة لأقرب جار لمنع التداخل تماماً
        d_eff = np.maximum(dlat[other], dlon[other])
        nearest_gap = float(np.min(d_eff))
        if nearest_gap > 1e-4:
            min_half_lat = min(min_half_lat, nearest_gap * 0.45)
            min_half_lon = min(min_half_lon, nearest_gap * 0.45)

    return max(min_half_lat * 2.0, 0.05), max(min_half_lon * 2.0, 0.05)


def _build_map_overlays_html(
    map_title: str,
    legend_title: str,
    vmin: float,
    vmax: float,
    decimals: int = 2,
    colors: list[str] | None = None,
) -> str:
    """Create non-overlapping map title badge (top-center) and color legend (bottom-left)."""
    vmid = (vmin + vmax) / 2.0
    gradient = css_gradient(colors or ["#3b82f6", "#10b981", "#facc15", "#ef4444"])
    fmt = f"{{:.{decimals}f}}"
    title_block = ""
    if map_title:
        title_block = f"""
        <div style="
            position: fixed;
            top: 12px;
            left: 50%;
            transform: translateX(-50%);
            z-index: 9999;
            background: rgba(15, 23, 42, 0.92);
            color: #f8fafc;
            padding: 7px 16px;
            border-radius: 8px;
            border: 1px solid #475569;
            font-family: sans-serif;
            font-size: 13px;
            font-weight: 700;
            box-shadow: 0 4px 12px rgba(0,0,0,0.4);
            white-space: nowrap;
        ">
            {map_title}
        </div>
        """

    return f"""
    {title_block}
    <div style="
        position: fixed;
        bottom: 24px;
        left: 24px;
        z-index: 9999;
        background: rgba(15, 23, 42, 0.92);
        color: #f8fafc;
        padding: 10px 14px;
        border-radius: 8px;
        border: 1px solid #475569;
        font-family: sans-serif;
        font-size: 12px;
        min-width: 220px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.4);
    ">
        <div style="font-weight: 700; margin-bottom: 6px; font-size: 12.5px; color: #e2e8f0;">
            {legend_title}
        </div>
        <div style="
            height: 12px;
            width: 100%;
            border-radius: 4px;
            background: {gradient};
            margin-bottom: 5px;
        "></div>
        <div style="display: flex; justify-content: space-between; color: #cbd5e1; font-size: 11px;">
            <span>{fmt.format(vmin)}</span>
            <span>{fmt.format(vmid)}</span>
            <span>{fmt.format(vmax)}</span>
        </div>
    </div>
    """


def add_basemaps(m, lang: str = "en", bounds=None) -> None:
    """ClimaScope's own dark basemap (one language, no tile servers). OpenStreetMap stays as an optional layer."""
    from core.basemap import add_vector_basemap

    own = add_vector_basemap(m, lang, bounds)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap (local names)" if lang != "ar" else "OpenStreetMap (أسماء محلية)",
                     show=not own).add_to(m)


def build_points_preview_map(df: pd.DataFrame, lat_col: str, lon_col: str, max_points: int = 3000, lang: str = "en"):
    """Small overview map of the fetched/loaded locations (like the NASA POWER viewer)."""
    pts = (
        df[[lat_col, lon_col]].apply(pd.to_numeric, errors="coerce").dropna().drop_duplicates()
    )
    if pts.empty:
        return None
    if len(pts) > max_points:
        pts = pts.sample(max_points, random_state=0)
    m = folium.Map(
        location=[float(pts[lat_col].mean()), float(pts[lon_col].mean())], zoom_start=5, tiles=None
    )
    add_basemaps(m, lang, [[float(pts[lat_col].min()), float(pts[lon_col].min())],
                           [float(pts[lat_col].max()), float(pts[lon_col].max())]])
    for la, lo in zip(pts[lat_col], pts[lon_col]):
        folium.CircleMarker(
            [float(la), float(lo)], radius=3, color="#E8B793", weight=1, fill=True, fill_color="#E8B793", fill_opacity=0.85
        ).add_to(m)
    m.fit_bounds(
        [[float(pts[lat_col].min()) - 0.3, float(pts[lon_col].min()) - 0.3],
         [float(pts[lat_col].max()) + 0.3, float(pts[lon_col].max()) + 0.3]],
        max_zoom=9,
    )
    folium.LayerControl(collapsed=True).add_to(m)
    return m


def build_climate_map(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    value_col: str,
    map_title: str = "",
    unit: str = "",
    display_mode: str = "auto",
    is_trend_map: bool = False,
    lang: str = "en",
) -> folium.Map | None:
    """Build an interactive Folium map with auto grid/point selection, crisp markers, and title badge."""
    map_df = df.copy()
    map_df[lat_col] = pd.to_numeric(map_df[lat_col], errors="coerce")
    map_df[lon_col] = pd.to_numeric(map_df[lon_col], errors="coerce")
    map_df[value_col] = pd.to_numeric(map_df[value_col], errors="coerce")
    map_df = map_df.dropna(subset=[lat_col, lon_col, value_col])

    if map_df.empty:
        return None

    min_lat, max_lat = float(map_df[lat_col].min()), float(map_df[lat_col].max())
    min_lon, max_lon = float(map_df[lon_col].min()), float(map_df[lon_col].max())
    center_lat = (min_lat + max_lat) / 2.0
    center_lon = (min_lon + max_lon) / 2.0

    m = folium.Map(location=[center_lat, center_lon], zoom_start=6, tiles=None)
    add_basemaps(m, lang, [[min_lat, min_lon], [max_lat, max_lon]])

    vmin = float(map_df[value_col].min())
    vmax = float(map_df[value_col].max())
    if is_trend_map:
        # Diverging palette: 0 must be the neutral colour, so centre the range on zero.
        vmin, vmax = symmetric_range(vmin, vmax)
    color_vmax = vmax if vmax > vmin else vmin + 0.001

    colors = palette_colors(choose_palette(value_col, unit, is_trend_map))
    colormap = cm.LinearColormap(colors=colors, vmin=vmin, vmax=color_vmax)

    # تحديد وضع العرض: تلقائي (شبكة للبيانات المنتظمة ونقاط للمحطات المتفرقة)
    regular_step = detect_regular_grid_step(map_df, lat_col, lon_col)
    if display_mode == "auto":
        use_grid = regular_step is not None
    else:
        use_grid = display_mode == "grid"

    cell_size = _compute_safe_cell_size(map_df, lat_col, lon_col) if use_grid else None

    is_ar = lang == "ar"
    decimals = 4 if is_trend_map else 2
    val_fmt = f"{{:.{decimals}f}}"
    unit_txt = f" {unit}" if unit and unit != "units" else ""

    for _, row in map_df.iterrows():
        lat = float(row[lat_col])
        lon = float(row[lon_col])
        val = float(row[value_col])
        color = colormap(val)

        formatted_val = val_fmt.format(val)
        popup_lines = [
            f"<b>{value_col}:</b> {formatted_val}{unit_txt}",
            f"<b>{'دائرة العرض' if is_ar else 'Lat'}:</b> {lat:.4f}",
            f"<b>{'خط الطول' if is_ar else 'Lon'}:</b> {lon:.4f}",
        ]
        if is_trend_map and "p_value" in map_df.columns and pd.notna(row["p_value"]):
            popup_lines.append(f"<b>p-value:</b> {float(row['p_value']):.4f}")
        if is_trend_map and "r_squared" in map_df.columns and pd.notna(row["r_squared"]):
            popup_lines.append(f"<b>R²:</b> {float(row['r_squared']):.3f}")

        tooltip_txt = f"{value_col}: {formatted_val}{unit_txt}"
        popup_obj = folium.Popup("<br>".join(popup_lines), max_width=240)

        if use_grid and cell_size is not None:
            dlat, dlon = cell_size
            cell_bounds = [
                [lat - dlat / 2.0, lon - dlon / 2.0],
                [lat + dlat / 2.0, lon + dlon / 2.0],
            ]
            folium.Rectangle(
                bounds=cell_bounds,
                color=color,
                weight=0.5,
                fill=True,
                fill_color=color,
                fill_opacity=0.78,
                tooltip=folium.Tooltip(tooltip_txt, sticky=True),
                popup=popup_obj,
            ).add_to(m)
        else:
            folium.CircleMarker(
                location=[lat, lon],
                radius=9,
                color="#ffffff",
                weight=2,
                fill=True,
                fill_color=color,
                fill_opacity=0.92,
                tooltip=folium.Tooltip(tooltip_txt, sticky=True),
                popup=popup_obj,
            ).add_to(m)

    pad_lat = (cell_size[0] / 2.0) if (use_grid and cell_size) else 0.35
    pad_lon = (cell_size[1] / 2.0) if (use_grid and cell_size) else 0.35
    bounds = [
        [min_lat - pad_lat, min_lon - pad_lon],
        [max_lat + pad_lat, max_lon + pad_lon],
    ]
    # max_zoom: a single station must not zoom to street level.
    m.fit_bounds(bounds, padding=(15, 15), max_zoom=9)

    legend_label = f"{value_col}{unit_txt}"
    m.get_root().html.add_child(
        folium.Element(_build_map_overlays_html(map_title, legend_label, vmin, vmax, decimals=decimals, colors=colors))
    )
    folium.LayerControl().add_to(m)
    return m