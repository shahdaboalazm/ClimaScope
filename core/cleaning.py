import numpy as np
import pandas as pd

DEFAULT_MISSING_CODES = [-999, -999.0, -9999, -9999.0]

# Columns that identify a record but are not climate values.
ID_COLUMNS = {
    "PARAMETER", "YEAR", "MONTH", "DAY", "DATE", "STATION", "STATION_ID", "ID", "ELEVATION",
}


def clean_climate_data(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    missing_codes: list[float] | None = None,
) -> tuple[pd.DataFrame, dict]:
    """
    تنظيف أي جدول بيانات مناخية وإرجاع البيانات النظيفة مع تقرير ملخص.

    missing_codes=None  -> استخدم الرموز الافتراضية (-999 و -9999).
    missing_codes=[]    -> لا تستبدل أي قيمة (المستخدم أفرغ الخانة عمداً).
    """
    cleaned = df.copy()
    initial_rows = len(cleaned)

    # 1. استبدال رموز القيم المفقودة (مثل -999 و -9999) إلى NaN
    codes = DEFAULT_MISSING_CODES if missing_codes is None else list(missing_codes)
    missing_replaced = int(cleaned.isin(codes).sum().sum()) if codes else 0
    if codes:
        cleaned = cleaned.replace(codes, np.nan)

    # 2. حذف الصفوف الفارغة بالكامل
    before_empty = len(cleaned)
    cleaned = cleaned.dropna(how="all")
    empty_rows_dropped = before_empty - len(cleaned)

    # 3. التحقق من صحة الإحداثيات ونطاقها الجغرافي
    cleaned[lat_col] = pd.to_numeric(cleaned[lat_col], errors="coerce")
    cleaned[lon_col] = pd.to_numeric(cleaned[lon_col], errors="coerce")

    valid_coords_mask = (
        cleaned[lat_col].notna()
        & cleaned[lon_col].notna()
        & cleaned[lat_col].between(-90, 90)
        & cleaned[lon_col].between(-180, 180)
    )
    invalid_coords_dropped = int((~valid_coords_mask).sum())
    cleaned = cleaned[valid_coords_mask].copy()

    # 4. حذف الصفوف التي إحداثياتها سليمة لكن كل قيمها المناخية مفقودة
    value_cols = [
        c for c in cleaned.columns
        if c not in (lat_col, lon_col) and str(c).upper() not in ID_COLUMNS
    ]
    if value_cols and len(cleaned):
        numeric_vals = cleaned[value_cols].apply(pd.to_numeric, errors="coerce")
        numeric_vals = numeric_vals.loc[:, numeric_vals.notna().any(axis=0)]
        if numeric_vals.shape[1] > 0:
            no_values = numeric_vals.isna().all(axis=1)
            empty_rows_dropped += int(no_values.sum())
            cleaned = cleaned[~no_values].copy()

    # 5. حذف التكرار حسب الأعمدة التعريفية المتاحة + الإحداثيات
    id_candidates = ["PARAMETER", "YEAR", "DATE", "STATION"]
    existing_ids = [c for c in cleaned.columns if c.upper() in id_candidates]
    dedup_cols = existing_ids + [lat_col, lon_col]

    before_dedup = len(cleaned)
    cleaned = cleaned.drop_duplicates(subset=dedup_cols, keep="first")
    duplicates_dropped = before_dedup - len(cleaned)

    cleaned = cleaned.reset_index(drop=True)

    report = {
        "initial_rows": initial_rows,
        "missing_replaced": missing_replaced,
        "empty_rows_dropped": empty_rows_dropped,
        "invalid_coords_dropped": invalid_coords_dropped,
        "duplicates_dropped": duplicates_dropped,
        "final_rows": len(cleaned),
    }

    return cleaned, report
