"""ClimaScope look and feel: CSS, hero banner, credits footer, favicon. No Streamlit state is changed here."""
from __future__ import annotations

import html
import math
import re
from pathlib import Path

from core.brand import APP_NAME, AUTHOR, COLORS, COPYRIGHT, STEPS, TAGLINE
from core.credits import DISCLAIMER, ITEMS, credit_line, data_credit_short

FAVICON = Path(__file__).resolve().parent.parent / "assets" / "favicon.png"

_EMOJI = "[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2139\u23E9-\u23FA\uFE0F\u200d]"
_EMOJI_LEAD = re.compile(f"{_EMOJI}+\\s?")
_EMOJI_TAIL = re.compile(f"\\s?{_EMOJI}+$")


def strip_emoji(text: str) -> str:
    """Remove emoji (and the one space after them) so the interface keeps a clean, professional look."""
    if not isinstance(text, str):
        return text
    return _EMOJI_LEAD.sub("", _EMOJI_TAIL.sub("", text))


def localize(texts: dict) -> dict:
    return {k: strip_emoji(v) if isinstance(v, str) else v for k, v in texts.items()}


def page_icon():
    return str(FAVICON) if FAVICON.exists() else None


def _contour_svg() -> str:
    """Topographic-style wavy lines used as the hero background (the app's visual idea: a map 'scope')."""
    paths = []
    for i in range(11):
        y0 = 18 + i * 17
        pts = []
        for x in range(0, 1201, 40):
            y = y0 + 11 * math.sin(x / 130 + i * 0.7) + 7 * math.sin(x / 57 + i * 1.3)
            pts.append(f"{x},{y:.1f}")
        paths.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#DDEFF5" '
                     f'stroke-opacity="{0.10 + 0.012 * i:.3f}" stroke-width="1.4"/>')
    ring = ('<g fill="none" stroke="#C0653B" stroke-opacity=".75" stroke-width="2">'
            '<circle cx="1070" cy="105" r="64"/><circle cx="1070" cy="105" r="38" stroke-opacity=".5"/>'
            '<line x1="1070" y1="25" x2="1070" y2="185"/><line x1="990" y1="105" x2="1150" y2="105"/></g>'
            '<circle cx="1070" cy="105" r="5" fill="#C0653B"/>')
    return ('<svg class="cs-bg" viewBox="0 0 1200 210" preserveAspectRatio="xMidYMid slice" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' + "".join(paths) + ring + "</svg>")


def _css(lang: str) -> str:
    c = COLORS
    rtl = lang == "ar"
    arrow = "\\2190" if rtl else "\\2192"  # CSS escapes: left / right arrow
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700&family=Inter:wght@400;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap');
:root {{ --nile:{c['nile']}; --nile-d:{c['nile_dark']}; --sand:{c['sand']}; --sand-d:{c['sand_dark']};
        --sun:{c['sun']}; --sage:{c['sage']}; --paper:{c['paper']}; --head:{c['heading']}; --lite:{c['nile_light']}; --ink:{c['ink']}; --muted:{c['muted']}; --line:{c['line']}; }}
html, body, .stApp, [data-testid="stMarkdownContainer"], button, input, select, textarea {{
    font-family: {"'Cairo','Inter'" if rtl else "'Inter','Cairo'"}, system-ui, sans-serif !important; }}
.stApp {{ background: linear-gradient(165deg, #081826 0%, #0E2A42 45%, #0F4458 100%) fixed; color: var(--ink); }}
[data-testid="stHeader"] {{ background: transparent; }}
footer {{ visibility: hidden; }}
.block-container {{ padding-top: 1.4rem; max-width: 1240px; }}
h1, h2, h3, h4, h5 {{ color: var(--head); letter-spacing: -.01em; font-weight: 700; }}
[data-testid="stSidebar"] {{ background-color: var(--sand-d); border-inline-end: 1px solid var(--line);
    background-image: repeating-linear-gradient(0deg, transparent 0 27px, rgba(79,195,214,.05) 27px 28px); }}
h4::before, h5::before {{ content: ""; display: inline-block; width: .7rem; height: 3px; background: var(--sun);
    margin-inline-end: .5rem; vertical-align: middle; border-radius: 2px; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 2px; border-bottom: 1px solid var(--line); }}
.stTabs [data-baseweb="tab"] {{ padding: .55rem 1rem; font-weight: 600; color: var(--muted); border-radius: 8px 8px 0 0; }}
.stTabs [aria-selected="true"] {{ color: var(--head); background: rgba(79,195,214,.12); }}
.stTabs [data-baseweb="tab-highlight"] {{ background-color: var(--sun) !important; height: 3px; }}
[data-testid="stMetric"] {{ position: relative; background: var(--paper); border: 1px solid var(--line); border-radius: 6px;
    padding: 14px 18px; }}
[data-testid="stMetric"]::before, [data-testid="stMetric"]::after {{ content: ""; position: absolute; width: 9px; height: 9px;
    border: 2px solid var(--lite); }}
[data-testid="stMetric"]::before {{ top: 5px; inset-inline-start: 5px; border-width: 2px 0 0 2px; }}
[data-testid="stMetric"]::after {{ bottom: 5px; inset-inline-end: 5px; border-width: 0 2px 2px 0; }}
[data-testid="stMetricLabel"] {{ color: var(--muted); text-transform: uppercase; letter-spacing: .06em; font-size: .72rem; }}
[data-testid="stMetricValue"] {{ font-family: 'IBM Plex Mono', ui-monospace, monospace !important; color: var(--lite); font-weight: 600; direction: ltr; }}
.stButton > button, .stDownloadButton > button {{ border-radius: 999px; font-weight: 600; border: 1.5px solid var(--lite);
    background: transparent; color: var(--head); padding: .45rem 1.1rem; transition: transform .1s ease, box-shadow .2s ease; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ transform: translateY(-1px); border-color: var(--sun); color: var(--head);
    background-image: repeating-radial-gradient(circle at 100% 0, rgba(232,162,124,.18) 0 2px, transparent 2px 9px);
    box-shadow: 0 4px 16px rgba(0,0,0,.35); }}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{ background-color: var(--nile); color: #fff; border-color: var(--lite);
    background-image: repeating-radial-gradient(circle at 100% 0, rgba(255,255,255,.10) 0 2px, transparent 2px 9px); }}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {{ background-color: var(--nile-d); color: #fff;
    background-image: repeating-radial-gradient(circle at 100% 0, rgba(232,162,124,.40) 0 2px, transparent 2px 9px); }}
.stButton > button[kind="primary"] p::after {{ content: "  {arrow}"; }}
.stDownloadButton > button p::before {{ content: "\\2193  "; color: var(--sun); font-weight: 700; }}
.stDownloadButton > button[kind="primary"] p::before {{ color: #E8B793; }}
[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input {{ background: var(--paper); border-color: var(--line); color: var(--ink); }}
a {{ color: var(--lite); }}
[data-testid="stCaptionContainer"], .stCaption {{ color: #B7CBD6; opacity: 1; }}
[data-testid="stSliderThumbValue"], [data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] {{ color: var(--lite); }}
.cs-hero .cs-tag {{ max-width: 46rem; text-wrap: balance; }}
[data-testid="stExpander"] {{ background: var(--paper); border: 1px solid var(--line); border-radius: 8px; }}
[data-testid="stAlert"] {{ border-radius: 12px; }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }}
.cs-hero {{ position: relative; overflow: hidden; border-radius: 10px; padding: 1.7rem 2rem 1.5rem; margin-bottom: 1.2rem;
    background: linear-gradient(120deg, #0A2A40 0%, #0F4A63 60%, #14677C 100%); color: #fff; box-shadow: inset 0 0 0 1px rgba(255,255,255,.16), 0 12px 30px rgba(0,0,0,.35); }}
.cs-hero .cs-bg {{ position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }}
.cs-hero[dir="rtl"] .cs-bg {{ transform: scaleX(-1); }}
.cs-hero > *:not(.cs-bg) {{ position: relative; z-index: 1; }}
.cs-brand {{ display: flex; align-items: center; gap: .7rem; }}
.cs-mark {{ width: 40px; height: 40px; flex: none; }}
.cs-name {{ font-size: 2rem; font-weight: 700; letter-spacing: -.02em; line-height: 1; color: #fff; }}
.cs-name b {{ color: #E8B793; font-weight: 700; }}
.cs-tag {{ font-size: 1.08rem; margin: .55rem 0 1rem; max-width: 46rem; color: #E4EEEC; }}
.cs-steps {{ display: flex; flex-wrap: wrap; gap: .7rem; }}
.cs-step {{ background: rgba(255,255,255,.10); border: 1px solid rgba(255,255,255,.22); border-radius: 6px;
    padding: .55rem .9rem; min-width: 190px; flex: 1 1 190px; }}
.cs-step .n {{ display: inline-flex; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--sun); color: #fff;
    font-weight: 700; font-size: .85rem; align-items: center; justify-content: center; margin-inline-end: .5rem; }}
.cs-step .h {{ font-weight: 700; }}
.cs-step .d {{ font-size: .85rem; color: #D3E2E0; margin-top: .15rem; }}
.cs-footer {{ margin-top: 2.2rem; padding: 1rem 0 .4rem; border-top: 1px solid var(--line); color: var(--muted); font-size: .85rem; }}
.cs-footer .who {{ color: var(--head); font-weight: 600; }}
</style>
"""


def apply_plotly_theme() -> None:
    """Same colours and fonts for every chart (light ink and warm accents on the dark gradient)."""
    try:
        import plotly.graph_objects as go
        import plotly.io as pio

        c = COLORS
        pio.templates["climascope"] = go.layout.Template(layout=dict(
            colorway=[c["nile_light"], c["sun"], c["sage"], "#B4C4D0", "#E3C26B", "#B38FC4"],
            font=dict(family="Inter, Cairo, sans-serif", color=c["ink"]),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(gridcolor=c["line"], linecolor=c["muted"], zerolinecolor=c["muted"]),
            yaxis=dict(gridcolor=c["line"], linecolor=c["muted"], zerolinecolor=c["muted"]),
        ))
        pio.templates.default = "plotly_dark+climascope"
    except Exception:
        pass


def inject_css(lang: str = "en") -> None:
    import streamlit as st

    st.markdown(_css(lang), unsafe_allow_html=True)
    apply_plotly_theme()


def hero_html(lang: str = "en", compact: bool = False) -> str:
    mark = ('<svg class="cs-mark" viewBox="0 0 40 40" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<circle cx="20" cy="20" r="17" fill="none" stroke="#fff" stroke-width="2.4"/>'
            '<circle cx="20" cy="20" r="9" fill="none" stroke="#E8B793" stroke-width="2"/>'
            '<line x1="20" y1="1" x2="20" y2="10" stroke="#fff" stroke-width="2.4"/>'
            '<line x1="20" y1="30" x2="20" y2="39" stroke="#fff" stroke-width="2.4"/>'
            '<line x1="1" y1="20" x2="10" y2="20" stroke="#fff" stroke-width="2.4"/>'
            '<line x1="30" y1="20" x2="39" y2="20" stroke="#fff" stroke-width="2.4"/>'
            '<circle cx="20" cy="20" r="2.6" fill="#C0653B"/></svg>')
    steps = "" if compact else "".join(
        f'<div class="cs-step"><span class="n">{n}</span><span class="h">{html.escape(h)}</span>'
        f'<div class="d">{html.escape(d)}</div></div>' for n, h, d in STEPS[lang]
    )
    return (f'<div class="cs-hero" dir="{"rtl" if lang == "ar" else "ltr"}">{_contour_svg()}'
            f'<div class="cs-brand">{mark}<div class="cs-name">Clima<b>Scope</b></div></div>'
            f'<div class="cs-tag">{html.escape(TAGLINE[lang])}</div>'
            + (f'<div class="cs-steps">{steps}</div>' if steps else "") + "</div>")


def render_hero(lang: str = "en", compact: bool = False) -> None:
    import streamlit as st

    st.markdown(hero_html(lang, compact), unsafe_allow_html=True)


def footer_html(lang: str = "en") -> str:
    return (f'<div class="cs-footer" dir="{"rtl" if lang == "ar" else "ltr"}">'
            f'<div class="who">{html.escape(credit_line(lang)).replace(AUTHOR, "<bdi>" + AUTHOR + "</bdi>")}</div>'
            f'<div>{html.escape(data_credit_short())}</div>'
            f'<div>{html.escape(DISCLAIMER[lang])}</div></div>')


def render_footer(lang: str = "en", about_title: str = "About, credits and licences") -> None:
    """Credits expander + footer. Called at the end of every page."""
    import streamlit as st

    with st.expander(about_title):
        st.markdown(f"**{APP_NAME}** \u00b7 {credit_line(lang)}")
        st.caption(DISCLAIMER[lang])
        group = None
        for g, name, use, lic, link, cite in ITEMS:
            if g != group:
                st.markdown(f"##### {g}")
                group = g
            title = f"[{name}]({link})" if link else name
            body = f"**{title}**: {use}. *{lic}.*"
            st.markdown(body + (f"  \n> {cite}" if cite else ""))
    st.markdown(footer_html(lang), unsafe_allow_html=True)


def make_favicon(path: Path = FAVICON) -> None:
    from PIL import Image, ImageDraw

    s = 256
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((6, 6, s - 6, s - 6), fill=COLORS["nile"])
    d.ellipse((46, 46, s - 46, s - 46), outline="#E8B793", width=10)
    d.ellipse((12, 12, s - 12, s - 12), outline="#FFFFFF", width=10)
    for a, b in (((128, 12), (128, 60)), ((128, 196), (128, 244)), ((12, 128), (60, 128)), ((196, 128), (244, 128))):
        d.line((a, b), fill="#FFFFFF", width=10)
    d.ellipse((112, 112, 144, 144), fill=COLORS["sun"])
    path.parent.mkdir(exist_ok=True)
    im.resize((96, 96), Image.LANCZOS).save(path)
