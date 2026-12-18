import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats

MONTH_ORDER = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


CANONICAL_UNITS = {
    "T2M": "°C", "PRECTOTCORR": "mm/day", "RH2M": "%", "WS2M": "m/s",
    "ALLSKY_SFC_SW_DWN": "MJ/m²/day",
}


def get_climate_unit(param_name: str | None = None, col_name: str = "", canonical: bool = False) -> str:
    """Return physical climate unit (°C, mm, %, m/s) based on parameter/column name.

    canonical=True is used for API data: monthly/annual values there are DAILY
    means, so rainfall is mm/day and radiation MJ/m²/day, not mm / MJ/m².
    """
    if canonical:
        key = (param_name or "").upper()
        if key in CANONICAL_UNITS:
            return CANONICAL_UNITS[key]
    tokens = f"{param_name or ''} {col_name}".upper()
    if any(k in tokens for k in ["T2M", "TEMP", "TS", "TMAX", "TMIN", "HEAT"]):
        return "°C"
    if any(k in tokens for k in ["PREC", "RAIN", "PRCP"]):
        return "mm"
    if any(k in tokens for k in ["RH2M", "HUMID", "RH"]):
        return "%"
    if any(k in tokens for k in ["WS2M", "WS10M", "WIND"]):
        return "m/s"
    if any(k in tokens for k in ["ALLSKY", "SWV", "SOLAR", "RAD"]):
        return "MJ/m²"
    return "units"


def compute_summary_stats(df: pd.DataFrame, col: str) -> dict | None:
    """Calculate descriptive statistics for a target column."""
    series = pd.to_numeric(df[col], errors="coerce").dropna()
    if series.empty:
        return None

    return {
        "mean": float(series.mean()),
        "max": float(series.max()),
        "min": float(series.min()),
        "std": float(series.std()) if len(series) > 1 else 0.0,
        "median": float(series.median()),
        "count": int(len(series)),
    }


def build_monthly_cycle_chart(df: pd.DataFrame, title_prefix: str = "", unit: str = "", lang: str = "en"):
    """Plot monthly cycle from JAN to DEC if monthly columns exist."""
    col_map = {c.upper(): c for c in df.columns}
    available_months = [m for m in MONTH_ORDER if m in col_map]

    if len(available_months) < 3:
        return None

    monthly_means, monthly_mins, monthly_maxs = [], [], []
    for m in available_months:
        s = pd.to_numeric(df[col_map[m]], errors="coerce").dropna()
        monthly_means.append(s.mean() if not s.empty else np.nan)
        monthly_mins.append(s.min() if not s.empty else np.nan)
        monthly_maxs.append(s.max() if not s.empty else np.nan)

    is_ar = lang == "ar"
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=available_months,
            y=monthly_maxs,
            mode="lines",
            name="الحد الأقصى" if is_ar else "Max",
            line=dict(width=0),
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=available_months,
            y=monthly_mins,
            mode="lines",
            name="نطاق التباين (Min-Max)" if is_ar else "Spatial Range (Min–Max)",
            fill="tonexty",
            fillcolor="rgba(56, 189, 248, 0.15)",
            line=dict(width=0),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=available_months,
            y=monthly_means,
            mode="lines+markers",
            name="المتوسط العام" if is_ar else "Mean",
            line=dict(color="#38bdf8", width=3),
            marker=dict(size=8),
        )
    )

    unit_suffix = f" ({unit})" if unit and unit != "units" else ""
    chart_title = f"الدورة الشهرية {title_prefix}" if is_ar else f"Monthly Climate Cycle {title_prefix}"
    fig.update_layout(
        title=chart_title.strip(),
        xaxis_title="الشهر" if is_ar else "Month",
        yaxis_title=("القيمة" if is_ar else "Value") + unit_suffix,
        height=380,
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return fig


def build_distribution_chart(df: pd.DataFrame, col: str, scope_label: str = "", unit: str = "", lang: str = "en"):
    """Plot spatial value distribution (Histogram + Boxplot) matching the active map/stats scope."""
    clean_series = pd.to_numeric(df[col], errors="coerce").dropna()
    if clean_series.empty:
        return None

    is_ar = lang == "ar"
    unit_suffix = f" ({unit})" if unit and unit != "units" else ""
    scope_txt = f" — {scope_label}" if scope_label else ""
    title_txt = (
        f"توزيع القيم المكانية ({col}){scope_txt}"
        if is_ar
        else f"Spatial Value Distribution ({col}){scope_txt}"
    )

    fig = px.histogram(
        x=clean_series,
        nbins=min(15, max(5, len(clean_series) // 2)),
        marginal="box",
        labels={"x": f"{col}{unit_suffix}", "count": "التكرار" if is_ar else "Count"},
        title=title_txt,
        color_discrete_sequence=["#34d399"],
    )
    fig.update_layout(height=380, margin=dict(l=20, r=20, t=50, b=20))
    return fig


def _fmt_p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def _annual_series(
    df: pd.DataFrame, year_col: str, value_col: str, lat_col: str | None, lon_col: str | None
) -> tuple[pd.DataFrame, dict]:
    """Annual mean series.

    When the panel is balanced (same stations every year) this is the plain mean.
    When stations come and go (missing data, removed outliers) the plain mean
    jumps whenever a hot/cold station disappears, producing a fake trend.  In
    that case each station is first expressed as an anomaly from its own mean
    (value - station mean + grand mean), which removes the composition effect.
    """
    cols = [year_col, value_col] + ([lat_col, lon_col] if lat_col and lon_col else [])
    temp = df[cols].copy()
    for c in cols:
        temp[c] = pd.to_numeric(temp[c], errors="coerce")
    temp = temp.dropna()

    info = {"station_adjusted": False, "balanced": True, "stations_min": None,
            "stations_max": None, "n_stations": None}

    plain = temp.groupby(year_col, as_index=False)[value_col].mean().sort_values(year_col)
    if not (lat_col and lon_col) or temp.empty:
        return plain, info

    per_year = temp.drop_duplicates([year_col, lat_col, lon_col]).groupby(year_col).size()
    n_stations = len(temp[[lat_col, lon_col]].drop_duplicates())
    info.update(
        stations_min=int(per_year.min()), stations_max=int(per_year.max()), n_stations=int(n_stations),
        balanced=bool(per_year.min() == per_year.max() == n_stations),
    )
    if info["balanced"]:
        return plain, info

    key = temp[lat_col].round(6).astype(str) + "|" + temp[lon_col].round(6).astype(str)
    temp = temp.assign(_st=key)
    counts = temp.groupby("_st")[value_col].transform("count")
    temp = temp[counts >= 3]
    if temp.empty or temp[year_col].nunique() < 3:
        return plain, info

    st_mean = temp.groupby("_st")[value_col].transform("mean")
    grand = temp[value_col].mean()
    temp = temp.assign(_adj=temp[value_col] - st_mean + grand)
    adj = (
        temp.groupby(year_col, as_index=False)["_adj"].mean()
        .rename(columns={"_adj": value_col}).sort_values(year_col)
    )
    info["station_adjusted"] = True
    return adj, info


def analyze_multiyear_trend(
    df: pd.DataFrame,
    value_col: str,
    unit: str = "units",
    lang: str = "en",
    lat_col: str | None = None,
    lon_col: str | None = None,
) -> dict | None:
    """Calculate Linear Regression (with p-value) & Mann-Kendall trend if 3+ years exist."""
    year_col = next((c for c in df.columns if c.upper() == "YEAR"), None)
    if not year_col:
        return None

    annual, info = _annual_series(df, year_col, value_col, lat_col, lon_col)
    n = len(annual)
    if n < 3:
        return None

    x = annual[year_col].to_numpy(dtype=float)
    y = annual[value_col].to_numpy(dtype=float)

    lin = stats.linregress(x, y)
    r_squared = float(lin.rvalue ** 2)

    s_stat = 0
    slopes = []
    for i in range(n - 1):
        for j in range(i + 1, n):
            diff = y[j] - y[i]
            if diff > 0:
                s_stat += 1
            elif diff < 0:
                s_stat -= 1
            if x[j] != x[i]:
                slopes.append(diff / (x[j] - x[i]))

    _, counts = np.unique(y, return_counts=True)
    tie_term = np.sum(counts * (counts - 1) * (2 * counts + 5))
    var_s = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0

    if var_s > 0:
        if s_stat > 0:
            z_mk = (s_stat - 1) / np.sqrt(var_s)
        elif s_stat < 0:
            z_mk = (s_stat + 1) / np.sqrt(var_s)
        else:
            z_mk = 0.0
        p_mk = float(2 * (1 - stats.norm.cdf(abs(z_mk))))
    else:
        p_mk = 1.0

    sens_slope = float(np.median(slopes)) if slopes else float(lin.slope)
    rate_unit = f"{unit}/{'سنة' if lang == 'ar' else 'year'}"
    is_ar = lang == "ar"

    lin_sig = lin.pvalue < 0.05
    mk_sig = p_mk < 0.05
    p_txt = f"Linear p = {_fmt_p(lin.pvalue)} | Mann-Kendall p = {_fmt_p(p_mk)}"

    if is_ar:
        direction = "يزداد" if lin.slope > 0 else ("يتناقص" if lin.slope < 0 else "ثابت")
        if lin_sig and mk_sig:
            sig_text = "معنوي إحصائياً في الاختبارين"
        elif not lin_sig and not mk_sig:
            sig_text = "غير معنوي إحصائياً في الاختبارين"
        else:
            sig_text = "غير حاسم (الاختباران غير متفقين)"
        interpretation = (
            f"العنصر المناخي **{direction}** بمعدل **{lin.slope:+.4f} {rate_unit}** "
            f"(ميل Sen: **{sens_slope:+.4f} {rate_unit}**)، والاتجاه **{sig_text}** ({p_txt})."
        )
    else:
        direction = "increasing" if lin.slope > 0 else ("decreasing" if lin.slope < 0 else "stable")
        if lin_sig and mk_sig:
            sig_text = "statistically significant in both tests"
        elif not lin_sig and not mk_sig:
            sig_text = "not statistically significant in either test"
        else:
            sig_text = "inconclusive (the two tests disagree)"
        interpretation = (
            f"The climate variable is **{direction}** at a rate of **{lin.slope:+.4f} {rate_unit}** "
            f"(Sen's slope: **{sens_slope:+.4f} {rate_unit}**); the trend is **{sig_text}** ({p_txt})."
        )

    unit_suffix = f" ({unit})" if unit and unit != "units" else ""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x, y=y, mode="lines+markers",
            name=(
                ("المتوسط السنوي (معدّل للمحطات)" if info["station_adjusted"] else "المتوسط السنوي")
                if is_ar else
                ("Annual Mean (station-adjusted)" if info["station_adjusted"] else "Annual Mean")
            ),
            line=dict(color="#38bdf8", width=2),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=lin.intercept + lin.slope * x, mode="lines",
            name="خط الاتجاه" if is_ar else "Linear Trend",
            line=dict(color="#f87171", width=2, dash="dash"),
        )
    )
    fig.update_layout(
        title=f"تحليل الاتجاه الزمني ({value_col})" if is_ar else f"Temporal Trend Analysis ({value_col})",
        xaxis_title="السنة" if is_ar else "Year",
        yaxis_title=f"{value_col}{unit_suffix}",
        height=360,
        margin=dict(l=20, r=20, t=50, b=20),
    )

    return {
        "years_count": n,
        "year_first": int(x[0]),
        "year_last": int(x[-1]),
        "linear_slope": float(lin.slope),
        "r_squared": r_squared,
        "linear_p": float(lin.pvalue),
        "sens_slope": sens_slope,
        "mk_p": p_mk,
        "rate_unit": rate_unit,
        "low_confidence": n < 10,
        "interpretation": interpretation,
        "figure": fig,
        **info,
    }


def compute_station_trends(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    value_col: str,
) -> pd.DataFrame:
    """Compute linear trend slope & p-value per individual station/grid cell for GIS Trend Mapping."""
    year_col = next((c for c in df.columns if c.upper() == "YEAR"), None)
    if not year_col:
        return pd.DataFrame()

    temp = df[[lat_col, lon_col, year_col, value_col]].copy()
    temp[lat_col] = pd.to_numeric(temp[lat_col], errors="coerce")
    temp[lon_col] = pd.to_numeric(temp[lon_col], errors="coerce")
    temp[year_col] = pd.to_numeric(temp[year_col], errors="coerce")
    temp[value_col] = pd.to_numeric(temp[value_col], errors="coerce")
    temp = temp.dropna()

    records = []
    for (lat, lon), grp in temp.groupby([lat_col, lon_col]):
        annual = grp.groupby(year_col, as_index=False)[value_col].mean().sort_values(year_col)
        if len(annual) < 3:
            continue
        x = annual[year_col].to_numpy(dtype=float)
        y = annual[value_col].to_numpy(dtype=float)
        lin = stats.linregress(x, y)
        records.append({
            lat_col: float(lat),
            lon_col: float(lon),
            "years_cnt": int(len(annual)),
            "mean_val": round(float(y.mean()), 3),
            "slope": round(float(lin.slope), 5),
            "p_value": round(float(lin.pvalue), 5),
            "r_squared": round(float(lin.rvalue ** 2), 4),
        })

    return pd.DataFrame(records)