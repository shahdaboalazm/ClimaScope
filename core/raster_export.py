"""Export the IDW surface as a GeoTIFF (a real raster: opens as a coloured surface in ArcGIS/QGIS)."""
from __future__ import annotations

import numpy as np
import pandas as pd

NODATA = -9999.0


def grid_from_points(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str) -> dict:
    """Turn the regular lon/lat point lattice of the IDW output into a 2-D array.

    Rows run north -> south (GeoTIFF convention). Cells without a point (masked, far from
    any station) are NaN. Returns array, west/north edges and the cell sizes (degrees).
    """
    lats = pd.to_numeric(df[lat_col], errors="coerce").to_numpy(dtype=float)
    lons = pd.to_numeric(df[lon_col], errors="coerce").to_numpy(dtype=float)
    vals = pd.to_numeric(df[val_col], errors="coerce").to_numpy(dtype=float)
    ok = ~(np.isnan(lats) | np.isnan(lons))
    lats, lons, vals = lats[ok], lons[ok], vals[ok]

    u_lat = np.unique(np.round(lats, 5))
    u_lon = np.unique(np.round(lons, 5))
    if len(u_lat) < 2 or len(u_lon) < 2:
        raise ValueError("The surface needs at least a 2 x 2 grid to be exported as a raster.")

    dy = float(np.median(np.diff(u_lat)))
    dx = float(np.median(np.diff(u_lon)))
    lat_max, lon_min = float(u_lat.max()), float(u_lon.min())
    n_rows = int(round((lat_max - float(u_lat.min())) / dy)) + 1
    n_cols = int(round((float(u_lon.max()) - lon_min) / dx)) + 1

    rows = np.rint((lat_max - lats) / dy).astype(int)
    cols = np.rint((lons - lon_min) / dx).astype(int)
    arr = np.full((n_rows, n_cols), np.nan, dtype="float64")
    arr[rows, cols] = vals
    return {
        "array": arr,
        "west": lon_min - dx / 2.0,   # node = cell centre -> shift to the cell edge
        "north": lat_max + dy / 2.0,
        "dx": dx,
        "dy": dy,
    }


def idw_to_geotiff_bytes(df: pd.DataFrame, lat_col: str, lon_col: str, val_col: str, credit: str = "") -> bytes:
    """GeoTIFF (float32, EPSG:4326, deflate-compressed, NoData = -9999)."""
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin

    g = grid_from_points(df, lat_col, lon_col, val_col)
    data = np.where(np.isnan(g["array"]), NODATA, g["array"]).astype("float32")
    transform = from_origin(g["west"], g["north"], g["dx"], g["dy"])
    with MemoryFile() as mem:
        with mem.open(
            driver="GTiff", height=data.shape[0], width=data.shape[1], count=1, dtype="float32",
            crs="EPSG:4326", transform=transform, nodata=NODATA, compress="deflate",
        ) as dst:
            dst.write(data, 1)
            dst.set_band_description(1, str(val_col))
            if credit:
                dst.update_tags(CREDITS=credit)
        return mem.read()
