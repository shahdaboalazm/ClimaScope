import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import pearsonr
from providers.base import ClimateProvider
from providers.nasa_power import NasaPowerProvider
from providers.open_meteo import OpenMeteoProvider

PROVIDERS: dict[str, ClimateProvider] = {
    "nasa_power": NasaPowerProvider(),
    "open_meteo": OpenMeteoProvider(),
}

# Default bounding box for the "Custom" preset: 63 points at 0.5 deg, within the
# Open-Meteo limit (the old default needed >= 72 points and could never be fetched).
CUSTOM_BBOX_DEFAULT = (28.0, 31.0, 29.0, 33.0)  # lat_min, lat_max, lon_min, lon_max

STUDY_AREA_PRESETS = {
    "Custom Bounding Box (Global)": None,
    "Egypt — whole country (21.5°–32.0°N, 24.5°–37.0°E)": (21.5, 32.0, 24.5, 37.0),
    "Nile Delta & North Coast (29.5°–31.5°N, 29.5°–32.0°E)": (29.5, 31.5, 29.5, 32.0),
    "Sinai Peninsula (28.0°–31.0°N, 32.5°–34.5°E)": (28.0, 31.0, 32.5, 34.5),
    "Greater Cairo & 6th of October (29.0°–31.0°N, 30.0°–32.0°E)": (29.0, 31.0, 30.0, 32.0),
    "Upper Egypt — Aswan / Luxor (23.5°–26.5°N, 31.5°–34.0°E)": (23.5, 26.5, 31.5, 34.0),
}


def get_provider(provider_id: str) -> ClimateProvider:
    if provider_id not in PROVIDERS:
        raise KeyError(f"Unknown climate provider: {provider_id}")
    return PROVIDERS[provider_id]


def list_providers() -> list[ClimateProvider]:
    return list(PROVIDERS.values())


def compare_providers_data(
    df_a: pd.DataFrame,
    name_a: str,
    df_b: pd.DataFrame,
    name_b: str,
    parameter: str,
    value_col: str = "ANN",
    max_match_deg: float = 0.65,
) -> tuple[pd.DataFrame, dict] | None:
    """Align two climate datasets by nearest spatial coordinate & year and compute bias metrics.

    For a fair comparison fetch both sources at the SAME coordinates and pass a
    tiny max_match_deg (e.g. 0.01), so that differences reflect the data
    sources and not a location mismatch.
    """
    sub_a = df_a[df_a["PARAMETER"] == parameter].copy() if "PARAMETER" in df_a.columns else df_a.copy()
    sub_b = df_b[df_b["PARAMETER"] == parameter].copy() if "PARAMETER" in df_b.columns else df_b.copy()

    for d in (sub_a, sub_b):
        for col in ("LAT", "LON", "YEAR", value_col):
            if col in d.columns:
                d[col] = pd.to_numeric(d[col], errors="coerce")

    sub_a = sub_a.dropna(subset=["LAT", "LON", "YEAR", value_col]).reset_index(drop=True)
    sub_b = sub_b.dropna(subset=["LAT", "LON", "YEAR", value_col]).reset_index(drop=True)
    if sub_a.empty or sub_b.empty:
        return None

    coords_b = sub_b[["LAT", "LON"]].drop_duplicates().reset_index(drop=True)
    tree = cKDTree(coords_b[["LAT", "LON"]].values)

    coords_a = sub_a[["LAT", "LON"]].drop_duplicates().reset_index(drop=True)
    dists, idxs = tree.query(coords_a[["LAT", "LON"]].values, distance_upper_bound=max_match_deg)

    coord_map = {}
    for i, (dist, idx) in enumerate(zip(dists, idxs)):
        if np.isfinite(dist) and idx < len(coords_b):
            a_key = (coords_a.loc[i, "LAT"], coords_a.loc[i, "LON"])
            b_key = (coords_b.loc[idx, "LAT"], coords_b.loc[idx, "LON"])
            coord_map[a_key] = b_key

    if not coord_map:
        return None

    sub_a["MATCH_LAT"] = [coord_map.get((la, lo), (np.nan, np.nan))[0] for la, lo in zip(sub_a["LAT"], sub_a["LON"])]
    sub_a["MATCH_LON"] = [coord_map.get((la, lo), (np.nan, np.nan))[1] for la, lo in zip(sub_a["LAT"], sub_a["LON"])]
    sub_a = sub_a.dropna(subset=["MATCH_LAT", "MATCH_LON"])

    merged = pd.merge(
        sub_a[["YEAR", "LAT", "LON", "MATCH_LAT", "MATCH_LON", value_col]],
        sub_b[["YEAR", "LAT", "LON", value_col]],
        left_on=["YEAR", "MATCH_LAT", "MATCH_LON"],
        right_on=["YEAR", "LAT", "LON"],
        suffixes=("_A", "_B"),
    )
    if merged.empty:
        return None

    col_a = f"{value_col}_A"
    col_b = f"{value_col}_B"
    merged["DIFF (A - B)"] = merged[col_a] - merged[col_b]

    diff = merged["DIFF (A - B)"].values
    bias = float(np.mean(diff))
    mae = float(np.mean(np.abs(diff)))
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    r_val = (
        float(pearsonr(merged[col_a], merged[col_b])[0])
        if len(merged) >= 3 and np.std(merged[col_a]) > 0 and np.std(merged[col_b]) > 0
        else np.nan
    )

    out_df = merged[["YEAR", "LAT_A", "LON_A", col_a, col_b, "DIFF (A - B)"]].rename(
        columns={
            "LAT_A": "LAT",
            "LON_A": "LON",
            col_a: f"{name_a} ({value_col})",
            col_b: f"{name_b} ({value_col})",
        }
    )

    metrics = {
        "n_unmatched": int(len(coords_a) - len(coord_map)),
        "n_pairs": len(out_df),
        "bias": bias,
        "mae": mae,
        "rmse": rmse,
        "r": r_val,
    }
    return out_df, metrics