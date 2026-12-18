"""CRS helpers and export file names. No geopandas import here, so it is cheap and easy to test."""
from __future__ import annotations

import re

import pandas as pd

FIXED_CRS = {
    "WGS 84 — Geographic (EPSG:4326)": 4326,
    "UTM Zone 35N (EPSG:32635)": 32635,
    "UTM Zone 36N (EPSG:32636)": 32636,
    "Egypt Red Belt / ETM (EPSG:22992)": 22992,
}


def detect_auto_utm_epsg(df: pd.DataFrame, lat_col: str, lon_col: str) -> tuple[int, str]:
    """Calculate the appropriate UTM EPSG code automatically from mean coordinates."""
    mean_lon = float(pd.to_numeric(df[lon_col], errors="coerce").dropna().mean())
    mean_lat = float(pd.to_numeric(df[lat_col], errors="coerce").dropna().mean())

    zone = int((mean_lon + 180) // 6) + 1
    zone = min(max(zone, 1), 60)
    if mean_lat >= 0:
        epsg = 32600 + zone
        label = f"Auto UTM Zone {zone}N (EPSG:{epsg})"
    else:
        epsg = 32700 + zone
        label = f"Auto UTM Zone {zone}S (EPSG:{epsg})"
    return epsg, label


def get_crs_options(df: pd.DataFrame, lat_col: str, lon_col: str) -> dict[str, int]:
    """Return available CRS for export. The auto-detected UTM zone is never listed twice."""
    auto_epsg, auto_label = detect_auto_utm_epsg(df, lat_col, lon_col)
    options: dict[str, int] = {}
    for label, code in FIXED_CRS.items():
        options[f"{label} — auto-detected" if code == auto_epsg else label] = code
    if auto_epsg not in FIXED_CRS.values():
        options[auto_label] = auto_epsg
    return options


def _slug(text) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-_.")


def build_export_name(*parts, ext: str) -> str:
    """Build a safe ASCII file name, e.g. T2M_ANN_2024_EPSG32636.geojson."""
    cleaned = [_slug(p) for p in parts if p not in (None, "")]
    cleaned = [p for p in cleaned if p]
    return "_".join(cleaned or ["climate_data"]) + "." + ext.lstrip(".")
