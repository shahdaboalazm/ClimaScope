"""Colour-blind-safe ColorBrewer palettes shared by the Folium map and the IDW chart.

Every palette is listed from the LOW end to the HIGH end of the data.
"""
from __future__ import annotations

PALETTES: dict[str, list[str]] = {
    # Temperature: blue (cold) -> red (hot).  ColorBrewer RdYlBu, reversed.
    "RdYlBu_r": ["#4575b4", "#91bfdb", "#e0f3f8", "#ffffbf", "#fee090", "#fc8d59", "#d73027"],
    # Rainfall / humidity: pale yellow -> deep blue.  ColorBrewer YlGnBu.
    "YlGnBu": ["#ffffcc", "#c7e9b4", "#7fcdbb", "#41b6c4", "#1d91c0", "#225ea8", "#0c2c84"],
    # Generic sequential, perceptually uniform.
    "viridis": ["#440154", "#414487", "#2a788e", "#22a884", "#7ad151", "#fde725"],
}


def choose_palette(value_col: str = "", unit: str = "", is_trend: bool = False) -> str:
    """Pick a palette name from the variable's unit.

    Trend maps use the diverging palette (together with a range centred on zero).
    """
    if is_trend:
        return "RdYlBu_r"
    u = (unit or "").lower()
    if "°c" in u or u in {"c", "k"}:
        return "RdYlBu_r"
    if "mm" in u or "%" in u:
        return "YlGnBu"
    return "viridis"


def palette_colors(name: str) -> list[str]:
    return list(PALETTES.get(name, PALETTES["viridis"]))


def css_gradient(colors: list[str]) -> str:
    return "linear-gradient(to right, " + ", ".join(colors) + ")"


def plotly_colorscale(colors: list[str]) -> list[list]:
    n = max(len(colors) - 1, 1)
    return [[i / n, c] for i, c in enumerate(colors)]


def symmetric_range(vmin: float, vmax: float) -> tuple[float, float]:
    """Range centred on zero, so that 0 is the neutral colour of a diverging palette."""
    m = max(abs(vmin), abs(vmax))
    if m == 0:
        m = 1e-6
    return -m, m
