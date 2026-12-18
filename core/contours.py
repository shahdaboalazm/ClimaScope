"""Contour lines from the IDW grid: for the final map and as a GIS layer (GeoJSON / Shapefile)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from core.raster_export import grid_from_points


def nice_step(vmin: float, vmax: float, target_lines: int = 8) -> float:
    """A round contour interval (0.1, 0.2, 0.5, 1, 2, 5, 10, ...) giving roughly `target_lines` lines."""
    rng = float(vmax - vmin)
    if not np.isfinite(rng) or rng <= 0:
        return 1.0
    raw = rng / max(target_lines, 1)
    mag = 10 ** np.floor(np.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * mag:
            return float(m * mag)
    return float(10 * mag)


def contour_levels(vmin: float, vmax: float, step: float) -> np.ndarray:
    first = np.ceil(vmin / step) * step
    levels = np.arange(first, vmax + step * 1e-9, step)
    return np.round(levels, 10)


def compute_contours(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str, step: float | None = None):
    """Return (levels, lines): lines[i] is a list of (N, 2) arrays of (lon, lat) for levels[i]."""
    from contourpy import contour_generator

    g = grid_from_points(df, lat_col, lon_col, val_col)
    z = g["array"]
    if not np.isfinite(z).any():
        return np.array([]), []
    vmin, vmax = float(np.nanmin(z)), float(np.nanmax(z))
    step = step if step and step > 0 else nice_step(vmin, vmax)
    levels = contour_levels(vmin, vmax, step)

    n_rows, n_cols = z.shape
    xs = g["west"] + g["dx"] * (np.arange(n_cols) + 0.5)
    ys = g["north"] - g["dy"] * (np.arange(n_rows) + 0.5)
    gen = contour_generator(xs, ys, np.ma.masked_invalid(z))
    kept, lines = [], []
    for lv in levels:
        segs = [np.asarray(s) for s in gen.lines(float(lv)) if len(s) >= 2]
        if segs:
            kept.append(float(lv))
            lines.append(segs)
    return np.array(kept), lines


def contours_to_geojson_bytes(levels, lines, value_name: str = "value", credit: str = "") -> bytes:
    feats = [
        {
            "type": "Feature",
            "properties": {value_name[:10] if value_name else "value": float(lv)},
            "geometry": {
                "type": "MultiLineString",
                "coordinates": [[[round(float(x), 5), round(float(y), 5)] for x, y in seg] for seg in segs],
            },
        }
        for lv, segs in zip(levels, lines)
    ]
    out = {"type": "FeatureCollection", "features": feats}
    if credit:
        out["credits"] = credit
    return json.dumps(out, ensure_ascii=False).encode("utf-8")


def contours_to_shapefile_zip_bytes(levels, lines, layer_name: str = "contours", credit: str = "") -> bytes:
    import io
    import os
    import tempfile
    import zipfile

    import geopandas as gpd
    from shapely.geometry import LineString, MultiLineString

    geoms = [MultiLineString([LineString(s) for s in segs]) for segs in lines]
    gdf = gpd.GeoDataFrame({"LEVEL": [float(v) for v in levels]}, geometry=geoms, crs="EPSG:4326")
    with tempfile.TemporaryDirectory() as tmp:
        gdf.to_file(os.path.join(tmp, f"{layer_name}.shp"), driver="ESRI Shapefile")
        if credit:
            with open(os.path.join(tmp, "README_CREDITS.txt"), "w", encoding="utf-8") as fh:
                fh.write(credit + "\n")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(os.listdir(tmp)):
                zf.write(os.path.join(tmp, f), f)
        return buf.getvalue()
