import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

# Spatial KNN needs a real neighbourhood: with fewer stations than this the
# "local median" is just a handful of far-away points and the test produces
# false alarms (e.g. Aswan flagged every year with only 5 stations).
MIN_SPATIAL_POINTS = 12
RECOMMENDED_SPATIAL_POINTS = 20

NON_CLIMATE_COLS = {
    "LAT", "LATITUDE", "Y", "LON", "LONG", "LONGITUDE", "X",
    "YEAR", "MONTH", "DAY", "ID", "STATION_ID",
}


def get_numeric_climate_columns(df: pd.DataFrame, lat_col: str, lon_col: str) -> list[str]:
    """Identify numeric climate columns excluding coordinates and date identifiers."""
    excluded = NON_CLIMATE_COLS | {lat_col.upper(), lon_col.upper()}
    return [
        col for col in df.columns
        if col.upper() not in excluded and pd.api.types.is_numeric_dtype(df[col])
    ]


def _neighbor_indices(lats: np.ndarray, lons: np.ndarray, k: int) -> np.ndarray:
    """k nearest neighbours of every point (self excluded).

    Longitude is scaled by cos(mean latitude) so that a degree east-west and a
    degree north-south are comparable distances on the ground.
    """
    scale = max(np.cos(np.radians(np.mean(lats))), 0.1)
    pts = np.column_stack([lats, lons * scale])
    tree = cKDTree(pts)
    # k+1 because the nearest "neighbour" of each point is itself.
    _, idx = tree.query(pts, k=k + 1)
    out = np.empty((len(pts), k), dtype=int)
    for i in range(len(pts)):
        row = [j for j in idx[i] if j != i][:k]
        out[i] = row
    return out


def _knn_for_slice(
    sub_df: pd.DataFrame,
    target_cols: list[str],
    lat_col: str,
    lon_col: str,
    k_neighbors: int,
    threshold: float,
) -> pd.DataFrame:
    """Run spatial KNN outlier detection on a single time slice."""
    mask = pd.DataFrame(False, index=sub_df.index, columns=sub_df.columns)
    n = len(sub_df)
    if n < MIN_SPATIAL_POINTS:
        return mask

    lats = pd.to_numeric(sub_df[lat_col], errors="coerce").to_numpy(dtype=float)
    lons = pd.to_numeric(sub_df[lon_col], errors="coerce").to_numpy(dtype=float)
    if np.isnan(lats).any() or np.isnan(lons).any():
        return mask

    k = min(k_neighbors, n - 1)
    neighbor_indices = _neighbor_indices(lats, lons, k)

    for col in target_cols:
        if col not in sub_df.columns:
            continue
        vals = pd.to_numeric(sub_df[col], errors="coerce").to_numpy(dtype=float)
        valid_all = vals[~np.isnan(vals)]
        if len(valid_all) < 4:
            continue

        global_mad = np.median(np.abs(valid_all - np.median(valid_all)))
        global_scale = 1.4826 * global_mad if global_mad > 1e-6 else (np.std(valid_all) or 1.0)

        col_flags = np.zeros(n, dtype=bool)
        for i in range(n):
            if np.isnan(vals[i]):
                continue
            nbr_vals = vals[neighbor_indices[i]]
            nbr_vals = nbr_vals[~np.isnan(nbr_vals)]
            if len(nbr_vals) < 3:
                continue

            local_median = np.median(nbr_vals)
            local_mad = np.median(np.abs(nbr_vals - local_median))
            local_scale = 1.4826 * local_mad

            scale = max(local_scale, 0.25 * global_scale, 1e-4)
            mod_z = abs(vals[i] - local_median) / scale
            if mod_z > threshold:
                col_flags[i] = True

        mask[col] = col_flags

    return mask


def _detect_spatial_outliers(
    df: pd.DataFrame,
    target_cols: list[str],
    lat_col: str,
    lon_col: str,
    k_neighbors: int = 8,
    threshold: float = 3.0,
) -> tuple[pd.DataFrame, dict]:
    """Compare each point against spatial neighbors per year and flag low station density."""
    outlier_mask = pd.DataFrame(False, index=df.index, columns=df.columns)
    year_col = next((c for c in df.columns if c.upper() == "YEAR"), None)

    if year_col and df[year_col].nunique(dropna=True) > 1:
        station_counts = []
        for _, group in df.groupby(year_col, dropna=False):
            station_counts.append(len(group))
            slice_mask = _knn_for_slice(group, target_cols, lat_col, lon_col, k_neighbors, threshold)
            outlier_mask.loc[slice_mask.index, target_cols] = slice_mask[target_cols]
        max_stations = max(station_counts) if station_counts else len(df)
    else:
        outlier_mask = _knn_for_slice(df, target_cols, lat_col, lon_col, k_neighbors, threshold)
        max_stations = len(df)

    meta = {
        "warning_type": "spatial_few_points" if max_stations < RECOMMENDED_SPATIAL_POINTS else None,
        "count": max_stations,
        "skipped": max_stations < MIN_SPATIAL_POINTS,
    }
    return outlier_mask, meta


def _detect_temporal_outliers(
    df: pd.DataFrame,
    target_cols: list[str],
    lat_col: str,
    lon_col: str,
    threshold: float = 3.0,
) -> tuple[pd.DataFrame, dict]:
    """Detect temporal anomalies per station using detrended residuals."""
    outlier_mask = pd.DataFrame(False, index=df.index, columns=df.columns)
    year_col = next((c for c in df.columns if c.upper() == "YEAR"), None)

    max_series_len = 0
    for _, group in df.groupby([lat_col, lon_col], dropna=False):
        if year_col:
            group = group.sort_values(year_col)
            t = pd.to_numeric(group[year_col], errors="coerce").to_numpy(dtype=float)
        else:
            t = np.arange(len(group), dtype=float)

        max_series_len = max(max_series_len, len(group))
        if len(group) < 4:
            continue

        for col in target_cols:
            if col not in group.columns:
                continue
            y = pd.to_numeric(group[col], errors="coerce").to_numpy(dtype=float)
            valid = ~np.isnan(y) & ~np.isnan(t)
            if valid.sum() < 4:
                continue

            # إزالة الاتجاه الخطي الخاص بالمحطة أولاً ثم فحص الانحرافات (Residuals)
            slope, intercept = np.polyfit(t[valid], y[valid], 1)
            residuals = y[valid] - (slope * t[valid] + intercept)

            med_res = np.median(residuals)
            mad_res = np.median(np.abs(residuals - med_res))
            scale = 1.4826 * mad_res if mad_res > 1e-6 else (np.std(residuals) or 1e-4)

            mod_z = np.abs(residuals - med_res) / scale
            flags = np.zeros(len(group), dtype=bool)
            flags[valid] = mod_z > threshold
            outlier_mask.loc[group.index, col] = flags

    meta = {
        "warning_type": "temporal_few_years" if max_series_len < 4 else None,
        "count": max_series_len,
    }
    return outlier_mask, meta


def detect_outliers(
    df: pd.DataFrame,
    target_cols: list[str],
    method: str = "Spatial Outlier (KNN)",
    threshold: float = 3.0,
    lat_col: str | None = None,
    lon_col: str | None = None,
    k_neighbors: int = 8,
) -> tuple[pd.DataFrame, dict]:
    """Detect spatial, temporal, or global statistical outliers and return mask + metadata."""
    if method == "Spatial Outlier (KNN)" and lat_col and lon_col:
        return _detect_spatial_outliers(df, target_cols, lat_col, lon_col, k_neighbors, threshold)

    if method == "Temporal Outlier (Station)" and lat_col and lon_col:
        return _detect_temporal_outliers(df, target_cols, lat_col, lon_col, threshold)

    outlier_mask = pd.DataFrame(False, index=df.index, columns=df.columns)

    for col in target_cols:
        if col not in df.columns:
            continue
        series = pd.to_numeric(df[col], errors="coerce")
        valid = series.dropna()
        if len(valid) < 4:
            continue

        if method == "IQR":
            q1 = valid.quantile(0.25)
            q3 = valid.quantile(0.75)
            iqr = q3 - q1
            if iqr == 0:
                continue
            lower = q1 - threshold * iqr
            upper = q3 + threshold * iqr
            outlier_mask[col] = (series < lower) | (series > upper)

    return outlier_mask, {"warning_type": None, "count": len(df)}


def apply_outlier_action(
    df: pd.DataFrame,
    outlier_mask: pd.DataFrame,
    action: str,
) -> pd.DataFrame:
    """Apply user-selected action to detected outliers."""
    result = df.copy()
    if action == "nullify":
        result[outlier_mask] = np.nan
    elif action == "drop_rows":
        rows_with_outliers = outlier_mask.any(axis=1)
        result = result[~rows_with_outliers].reset_index(drop=True)
    return result


def style_climate_dataframe(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    outlier_mask: pd.DataFrame | None = None,
):
    """Format numbers cleanly (2 decimals for climate values, 4 for coords) and highlight outliers."""
    format_dict = {}
    for col in df.columns:
        if col in {lat_col, lon_col}:
            format_dict[col] = "{:.4f}"
        elif col.upper() == "YEAR":
            format_dict[col] = "{:.0f}"
        elif pd.api.types.is_numeric_dtype(df[col]):
            format_dict[col] = "{:.2f}"

    styler = df.style.format(format_dict, na_rep="NaN")

    if outlier_mask is not None and not outlier_mask.empty:
        def _style_col(col_series: pd.Series):
            if col_series.name not in outlier_mask.columns:
                return [""] * len(col_series)
            mask_col = outlier_mask[col_series.name]
            return [
                "background-color: #991b1b; color: #ffffff; font-weight: bold;" if is_out else ""
                for is_out in mask_col
            ]

        styler = styler.apply(_style_col, axis=0)

    return styler