import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.spatial import cKDTree

from core.palettes import choose_palette, palette_colors, plotly_colorscale

KM_PER_DEG_LAT = 110.574
KM_PER_DEG_LON_EQ = 111.32


def compute_idw_surface(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    val_col: str,
    grid_resolution: int = 35,
    power: float = 2.0,
    k_neighbors: int = 8,
    unit: str = "",
    lang: str = "en",
    max_distance_km: float | None = None,
    boundary_wkt: str | None = None,
    contour_step: float | None = None,
) -> dict | None:
    """Compute Inverse Distance Weighting (IDW) spatial surface and contour figure."""
    if val_col not in df.columns or lat_col not in df.columns or lon_col not in df.columns:
        return None

    work = df[[lat_col, lon_col, val_col]].copy()
    work[lat_col] = pd.to_numeric(work[lat_col], errors="coerce")
    work[lon_col] = pd.to_numeric(work[lon_col], errors="coerce")
    work[val_col] = pd.to_numeric(work[val_col], errors="coerce")
    work = work.dropna().groupby([lat_col, lon_col], as_index=False)[val_col].mean()

    if len(work) < 3:
        return None

    lats = work[lat_col].values
    lons = work[lon_col].values
    vals = work[val_col].values

    lat_min, lat_max = float(lats.min()), float(lats.max())
    lon_min, lon_max = float(lons.min()), float(lons.max())

    if (lat_max - lat_min) < 1e-6 or (lon_max - lon_min) < 1e-6:
        return None

    grid_lat_1d = np.linspace(lat_min, lat_max, grid_resolution)
    grid_lon_1d = np.linspace(lon_min, lon_max, grid_resolution)
    mesh_lon, mesh_lat = np.meshgrid(grid_lon_1d, grid_lat_1d)
    target_coords = np.column_stack([mesh_lat.ravel(), mesh_lon.ravel()])

    # Work in kilometres: a degree of longitude is shorter than a degree of latitude.
    lat0 = float(np.mean(lats))
    cos0 = np.cos(np.radians(lat0))

    def _to_km(la, lo):
        return np.column_stack([la * KM_PER_DEG_LAT, lo * KM_PER_DEG_LON_EQ * cos0])

    k_eff = min(int(k_neighbors), len(work))
    tree = cKDTree(_to_km(lats, lons))
    dists, idxs = tree.query(_to_km(target_coords[:, 0], target_coords[:, 1]), k=k_eff)

    if k_eff == 1:
        dists = dists[:, np.newaxis]
        idxs = idxs[:, np.newaxis]

    # Avoid division by zero when target node coincides with a station
    zero_mask = dists < 1e-6
    safe_dists = np.where(zero_mask, 1.0, dists)
    weights = 1.0 / (safe_dists ** float(power))

    neighbor_vals = vals[idxs]
    weighted_sum = np.sum(weights * neighbor_vals, axis=1)
    weight_total = np.sum(weights, axis=1)
    interp_flat = weighted_sum / weight_total

    exact_rows = np.any(zero_mask, axis=1)
    if np.any(exact_rows):
        first_zero_idx = np.argmax(zero_mask[exact_rows], axis=1)
        interp_flat[exact_rows] = neighbor_vals[exact_rows, first_zero_idx]

    # Do not extrapolate far from data: mask nodes beyond the search radius.
    nearest_km = dists.min(axis=1)
    if max_distance_km is None or max_distance_km <= 0:
        st_tree = cKDTree(_to_km(lats, lons))
        nn, _ = st_tree.query(_to_km(lats, lons), k=2)
        radius_km = float(1.5 * np.median(nn[:, 1]))
    else:
        radius_km = float(max_distance_km)
    interp_flat = np.where(nearest_km <= radius_km, interp_flat, np.nan)
    if boundary_wkt:
        # Optional clip: nodes outside the uploaded boundary are left empty.
        from core.clip import make_inside_mask

        inside = make_inside_mask(boundary_wkt)(mesh_lat.ravel(), mesh_lon.ravel())
        interp_flat = np.where(inside, interp_flat, np.nan)
    coverage_pct = float(np.mean(~np.isnan(interp_flat)) * 100)

    z_grid = interp_flat.reshape(grid_resolution, grid_resolution)
    out_col = f"{val_col}_IDW"

    idw_df = pd.DataFrame({
        lat_col: np.round(mesh_lat.ravel(), 5),
        lon_col: np.round(mesh_lon.ravel(), 5),
        out_col: np.round(interp_flat, 4),
    }).dropna(subset=[out_col]).reset_index(drop=True)

    unit_label = f" ({unit})" if unit else ""
    title_text = (
        f"سطح الاستيفاء المكاني IDW — {val_col}{unit_label}"
        if lang == "ar"
        else f"IDW Interpolated Surface & Contours — {val_col}{unit_label}"
    )

    contour_cfg = dict(coloring="heatmap", showlabels=True, labelfont=dict(size=10, color="white"))
    if contour_step and contour_step > 0 and np.isfinite(z_grid).any():
        zmin, zmax = float(np.nanmin(z_grid)), float(np.nanmax(z_grid))
        contour_cfg.update(
            start=float(np.floor(zmin / contour_step) * contour_step),
            end=float(np.ceil(zmax / contour_step) * contour_step),
            size=float(contour_step),
        )
    fig = go.Figure()
    fig.add_trace(
        go.Contour(
            x=grid_lon_1d,
            y=grid_lat_1d,
            z=z_grid,
            colorscale=plotly_colorscale(palette_colors(choose_palette(val_col, unit))),
            connectgaps=False,
            contours=contour_cfg,
            colorbar=dict(title=unit if unit else val_col),
            name="IDW Surface",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=lons,
            y=lats,
            mode="markers",
            marker=dict(color="white", size=6, line=dict(color="#111827", width=1.2)),
            name="Stations / Grid Nodes",
        )
    )
    fig.update_layout(
        title=title_text,
        xaxis_title="Longitude (°E)",
        yaxis_title="Latitude (°N)",
        height=460,
        margin=dict(l=20, r=20, t=50, b=20),
    )

    return {
        "df": idw_df,
        "value_col": out_col,
        "figure": fig,
        "cell_lat_deg": round((lat_max - lat_min) / max(grid_resolution - 1, 1), 4),
        "cell_lon_deg": round((lon_max - lon_min) / max(grid_resolution - 1, 1), 4),
        "n_stations": int(len(work)),
        "coverage_pct": round(coverage_pct, 1),
        "radius_km": round(radius_km, 1),
    }
