"""Simple mode: pick a place, ask a question, get an answer in plain language.

Everything technical (data source, years, cleaning, statistics) is decided automatically.
The full toolkit stays available in Advanced mode.
"""
from __future__ import annotations

import html
from datetime import date

import pandas as pd
import streamlit as st

from core.cleaning import clean_climate_data
from core.crs import build_export_name
from core.insights import compare_story, trend_story
from core.places import PLACES, PLACES_BY_ID, custom_place, place_name
from core.credits import data_notice_md
from core.report import build_report_html
from core.stats import analyze_multiyear_trend, build_monthly_cycle_chart
from providers.base import MONTH_COLS
from providers.registry import get_provider

CURRENT_YEAR = date.today().year
PERIOD_YEARS = 30
MONTH_DAYS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
LEVEL_COLORS = {"strong": "#4FC3D6", "moderate": "#7FD1AE", "inconclusive": "#E3B25B", "none": "#94A3B8", "info": "#4FC3D6"}

QUESTIONS = ["hot", "rain", "compare"]
VARIABLES = {"temp": "T2M", "rain": "PRECTOTCORR"}


def _period() -> tuple[int, int]:
    end = CURRENT_YEAR - 1
    return max(1981, end - PERIOD_YEARS + 1), end


@st.cache_data(show_spinner=False, ttl=3600)
def _fetch_point(lat: float, lon: float, start: int, end: int, param: str):
    return get_provider("nasa_power").fetch_point(lat, lon, start, end, [param])


def _rain_to_mm(sub: pd.DataFrame) -> pd.DataFrame:
    """NASA gives rainfall as mm/day. People think in mm per month / per year."""
    out = sub.copy()
    for m, days in zip(MONTH_COLS, MONTH_DAYS):
        if m in out.columns:
            out[m] = pd.to_numeric(out[m], errors="coerce") * days
    if "ANN" in out.columns:
        out["ANN"] = pd.to_numeric(out["ANN"], errors="coerce") * 365.25
    return out


def _analyze_place(place: dict, kind: str, lang: str, t: dict) -> dict:
    """kind: 'temp' or 'rain'. Returns everything the page needs for one place."""
    start, end = _period()
    param = VARIABLES[kind]
    raw, _, meta = _fetch_point(place["lat"], place["lon"], start, end, param)
    clean, _ = clean_climate_data(raw, "LAT", "LON")
    sub = clean[clean["PARAMETER"] == param].reset_index(drop=True)
    if sub.empty:
        raise ValueError(t["simple_no_data"])
    if kind == "rain":
        sub = _rain_to_mm(sub)

    unit = "°C" if kind == "temp" else "mm"
    trend = analyze_multiyear_trend(sub, "ANN", unit=unit, lang=lang, lat_col="LAT", lon_col="LON")
    if trend is None:
        raise ValueError(t["simple_few_years"])

    annual = sub.groupby("YEAR")["ANN"].mean().dropna()
    monthly = {m: float(pd.to_numeric(sub[m], errors="coerce").mean()) for m in MONTH_COLS if m in sub.columns}
    stats = {
        "mean_annual": float(annual.mean()),
        "slope": float(trend["linear_slope"]),
        "lin_p": float(trend["linear_p"]),
        "mk_p": float(trend["mk_p"]),
        "n_years": int(trend["years_count"]),
        "y0": int(trend["year_first"]),
        "y1": int(trend["year_last"]),
    }
    return {"raw": raw, "meta": meta, "sub": sub, "trend": trend, "annual": annual,
            "monthly": monthly, "stats": stats, "unit": unit}


def _headline(text: str, level: str):
    color = LEVEL_COLORS.get(level, "#4FC3D6")
    st.markdown(
        f'<div style="font-size:1.55rem;font-weight:700;line-height:1.55;'
        f'border-inline-start:6px solid {color};padding:.5rem 1rem;margin:.6rem 0;">'
        f"{html.escape(text)}</div>",
        unsafe_allow_html=True,
    )


def _badge(level: str, label: str, meaning: str):
    msg = f"**{label}** — {meaning}"
    if level == "strong":
        st.success(msg)
    elif level == "inconclusive":
        st.warning(msg)
    else:
        st.info(msg)


def _figs_to_html(figs: list) -> list[str]:
    import copy

    out = []
    for i, fig in enumerate(figs):
        try:
            # The report is a white page (and gets printed): draw its charts on white too.
            f = copy.deepcopy(fig)
            f.update_layout(template="plotly_white", paper_bgcolor="white", plot_bgcolor="white")
            out.append(f.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False))
        except Exception:
            pass
    return out


def _compare_figure(a: dict, b: dict, name_a: str, name_b: str, kind: str, lang: str):
    import plotly.graph_objects as go

    unit = "°C" if kind == "temp" else "mm"
    fig = go.Figure()
    for data, name, color in ((a, name_a, "#4FC3D6"), (b, name_b, "#E8A27C")):
        fig.add_trace(go.Scatter(x=data["annual"].index, y=data["annual"].values,
                                 mode="lines+markers", name=name, line=dict(color=color, width=2)))
    fig.update_layout(
        title="المتوسط السنوي" if lang == "ar" else "Annual average",
        xaxis_title="السنة" if lang == "ar" else "Year",
        yaxis_title=unit, height=360,
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return fig


def _build_result(question: str, places: list[dict], variable: str, lang: str, t: dict) -> dict:
    names = [place_name(p, lang) for p in places]
    figs, details = [], []

    if question in ("hot", "rain"):
        kind = "temp" if question == "hot" else "rain"
        a = _analyze_place(places[0], kind, lang, t)
        story = trend_story(kind, names[0], a["stats"], lang, a["monthly"])
        figs.append(a["trend"]["figure"])
        monthly_fig = build_monthly_cycle_chart(
            a["sub"], "", unit="°C" if kind == "temp" else "mm/month", lang=lang
        )
        if monthly_fig is not None:
            figs.append(monthly_fig)
        tr = a["trend"]
        details = [
            (t["t_years"], str(tr["years_count"])),
            (t["t_slope"], f"{tr['linear_slope']:+.4f}"),
            (t["t_lin_p"], f"{tr['linear_p']:.4f}"),
            (t["t_mk"], f"{tr['mk_p']:.4f}"),
            (t["t_r2"], f"{tr['r_squared']:.3f}"),
        ]
        title = names[0]
        raw, meta = a["raw"], a["meta"]
        label = f"NASA POWER ({places[0]['lat']:.2f}°N, {places[0]['lon']:.2f}°E)"
        slug_parts = [places[0]["id"], kind]
    else:
        kind = variable
        a = _analyze_place(places[0], kind, lang, t)
        b = _analyze_place(places[1], kind, lang, t)
        story = compare_story(kind, names[0], names[1], a["stats"], b["stats"], lang)
        figs.append(_compare_figure(a, b, names[0], names[1], kind, lang))
        details = [
            (names[0], f"{a['stats']['mean_annual']:.1f} {a['unit']}"),
            (names[1], f"{b['stats']['mean_annual']:.1f} {b['unit']}"),
        ]
        title = f"{names[0]} / {names[1]}"
        raw, meta = a["raw"], a["meta"]
        label = f"NASA POWER ({places[0]['lat']:.2f}°N, {places[0]['lon']:.2f}°E)"
        slug_parts = [places[0]["id"], "vs", places[1]["id"], kind]

    report = build_report_html(
        title=title, story=story, charts_html=_figs_to_html(figs), lang=lang,
        footer=f"{t['simple_report_footer']} {'تاريخ الوصول' if lang == 'ar' else 'Accessed'}: {date.today().isoformat()}.",
        generated_label=t["simple_generated"],
    )
    return {
        "title": title, "story": story, "figs": figs, "details": details,
        "report": report.encode("utf-8"), "raw": raw, "meta": meta, "label": label,
        "file_name": build_export_name("ClimateReport", *slug_parts, ext="html"),
    }


def _place_picker(t: dict, lang: str, label: str, key: str, default_index: int = 0) -> dict:
    options = [p["id"] for p in PLACES] + ["__custom__"]

    def fmt(v):
        return t["simple_custom"] if v == "__custom__" else place_name(PLACES_BY_ID[v], lang)

    choice = st.selectbox(label, options, index=default_index, format_func=fmt, key=f"{key}_sel")
    if choice == "__custom__":
        c1, c2 = st.columns(2)
        lat = c1.number_input(t["lat_point"], value=30.04, min_value=-90.0, max_value=90.0,
                              format="%.4f", step=0.1, key=f"{key}_lat")
        lon = c2.number_input(t["lon_point"], value=31.24, min_value=-180.0, max_value=180.0,
                              format="%.4f", step=0.1, key=f"{key}_lon")
        return custom_place(lat, lon)
    return PLACES_BY_ID[choice]


def render_simple(t: dict, lang: str, open_advanced):
    """Render the whole Simple-mode page. `open_advanced(df, label, meta)` is a button callback."""
    st.markdown(f"#### {t['simple_intro']}")

    question = st.radio(
        t["simple_q_label"], QUESTIONS, horizontal=True,
        format_func=lambda q: t[f"simple_q_{q}"], key="simple_question",
    )

    variable = "temp"
    if question == "compare":
        variable = st.radio(
            t["simple_var_label"], ["temp", "rain"], horizontal=True,
            format_func=lambda v: t[f"simple_var_{v}"], key="simple_variable",
        )
        c1, c2 = st.columns(2)
        with c1:
            place_a = _place_picker(t, lang, t["simple_place_a"], "pa", 0)
        with c2:
            place_b = _place_picker(t, lang, t["simple_place_b"], "pb", 16)
        places = [place_a, place_b]
    else:
        places = [_place_picker(t, lang, t["simple_place"], "pa", 0)]

    start, end = _period()
    st.caption(t["simple_period"].format(y0=start, y1=end))

    if st.button(t["simple_go"], type="primary"):
        try:
            with st.spinner(t["simple_loading"]):
                st.session_state["simple_result"] = _build_result(question, places, variable, lang, t)
        except Exception as e:
            st.session_state.pop("simple_result", None)
            st.error(f"{e}")

    res = st.session_state.get("simple_result")
    if not res:
        st.caption(t["simple_hint_adv"])
        return

    st.divider()
    story = res["story"]
    _headline(story["headline"], story["level"])
    _badge(story["level"], story["level_label"], story["meaning"])
    for b in story["bullets"]:
        st.markdown(f"- {b}")

    for fig in res["figs"]:
        st.plotly_chart(fig, use_container_width=True)

    with st.expander(t["simple_details"]):
        cols = st.columns(max(len(res["details"]), 1))
        for col, (label, value) in zip(cols, res["details"]):
            col.metric(label, value)

    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            t["simple_dl_report"], data=res["report"], file_name=res["file_name"],
            mime="text/html", use_container_width=True,
        )
    with d2:
        st.button(
            t["simple_open_adv"], use_container_width=True,
            on_click=open_advanced, args=(res["raw"], res["label"], res["meta"]),
        )
    st.caption(t["simple_hint_adv"])
    st.caption(data_notice_md("NASA POWER", lang))
