"""A finished, print-ready map (PNG / PDF) of the IDW surface: no editing needed in ArcGIS.

Contains: title, classed colour surface, contour lines with values, boundary outline, lat/lon
graticule with coordinates on the frame, north arrow, scale bar, legend and the data source.
Text on the map is English so it renders with any default font.
"""
from __future__ import annotations

import io
from datetime import date

import numpy as np
import pandas as pd

from core.basemap import WATER_LABELS, _load, WORLD_PATH, country_labels
from core.contours import contour_levels, nice_step
from core.palettes import choose_palette, palette_colors
from core.raster_export import grid_from_points

OUTSIDE_COLOR = "#EEF1F4"
SEA_COLOR = "#CFE3EC"
LAND_COLOR = "#F3EFE4"

def _lon_fmt(v, _pos=None):
    return f"{abs(v):.0f}°{'E' if v >= 0 else 'W'}"


def _lat_fmt(v, _pos=None):
    return f"{abs(v):.0f}°{'N' if v >= 0 else 'S'}"


def build_final_map(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    val_col: str,
    title: str,
    unit: str = "",
    source_note: str = "",
    boundary_wkt: str | None = None,
    step: float | None = None,
    fmt: str = "png",
    dpi: int = 200,
    value_name: str = "",
) -> bytes:
    from matplotlib import colors as mcolors
    from matplotlib.figure import Figure
    from matplotlib.ticker import FuncFormatter, MultipleLocator

    g = grid_from_points(df, lat_col, lon_col, val_col)
    z = g["array"]
    if not np.isfinite(z).any():
        raise ValueError("The surface is empty, so there is nothing to draw.")
    n_rows, n_cols = z.shape
    west, north, dx, dy = g["west"], g["north"], g["dx"], g["dy"]
    east, south = west + n_cols * dx, north - n_rows * dy
    zmin, zmax = float(np.nanmin(z)), float(np.nanmax(z))

    step = step if step and step > 0 else nice_step(zmin, zmax)
    levels = contour_levels(zmin, zmax, step)
    edges = np.concatenate([[np.floor(zmin / step) * step], levels, [np.ceil(zmax / step) * step + step]])
    edges = np.unique(np.round(edges, 10))
    n_bins = max(len(edges) - 1, 1)

    base = mcolors.LinearSegmentedColormap.from_list("p", palette_colors(choose_palette(val_col, unit)))
    cmap = mcolors.ListedColormap([base(i / max(n_bins - 1, 1)) for i in range(n_bins)], bad=(0, 0, 0, 0))
    norm = mcolors.BoundaryNorm(edges, cmap.N)

    lat0 = (north + south) / 2.0
    fig = Figure(figsize=(9.5, 9.0), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0.09, 0.13, 0.66, 0.74])
    world = _load(str(WORLD_PATH))
    ax.set_facecolor(SEA_COLOR if world else OUTSIDE_COLOR)
    if world:
        from matplotlib.collections import PolyCollection

        polys = []
        for f in world["features"]:
            g = f["geometry"]
            parts = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for part in parts:
                ring = part[0]
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                if max(xs) < west - 1 or min(xs) > east + 1 or max(ys) < south - 1 or min(ys) > north + 1:
                    continue
                polys.append(ring)
        ax.add_collection(PolyCollection(polys, facecolors=LAND_COLOR, edgecolors="#9AA5AD", linewidths=0.6, zorder=0.5))

    def fx(lon):
        return np.asarray(lon, dtype=float)

    fy = fx

    lon_edges = west + dx * np.arange(n_cols + 1)
    lat_edges = north - dy * np.arange(n_rows + 1)
    mesh = ax.pcolormesh(
        fx(lon_edges), fy(lat_edges), np.ma.masked_invalid(z), cmap=cmap, norm=norm,
        shading="flat", zorder=2,
    )
    im = mesh

    # contour lines with their values (y must be increasing, so flip the rows)
    xs = west + dx * (np.arange(n_cols) + 0.5)
    ys = south + dy * (np.arange(n_rows) + 0.5)
    zz = np.ma.masked_invalid(z[::-1, :])
    if len(levels) > 0:
        cs = ax.contour(fx(xs), fy(ys), zz, levels=levels, colors="#374151", linewidths=0.6, zorder=3)
        try:
            ax.clabel(cs, fmt=lambda v: f"{v:g}", fontsize=7, inline=True)
        except Exception:
            pass

    if boundary_wkt:
        try:
            import shapely

            geom = shapely.from_wkt(boundary_wkt)
            polys = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
            for pg in polys:
                bx, by = pg.exterior.xy
                ax.plot(fx(bx), fy(by), color="#111827", linewidth=1.0, zorder=4)
        except Exception:
            pass

    if world:
        bnds = [[south, west], [north, east]]
        for nm, la_, lo_ in country_labels("en", bnds, margin=0.0):
            if west < lo_ < east and south < la_ < north:
                ax.text(lo_, la_, nm, fontsize=7.5, color="#6B7280", ha="center", va="center", zorder=4.5, clip_on=True)
        for en_, _ar, la_, lo_ in WATER_LABELS:
            if west < lo_ < east and south < la_ < north:
                ax.text(lo_, la_, en_, fontsize=7.5, color="#3B7EA1", style="italic", ha="center", va="center",
                        zorder=4.5, clip_on=True)

    X0, X1, Y0, Y1 = float(fx(west)), float(fx(east)), float(fy(south)), float(fy(north))
    ax.set_xlim(X0, X1)
    ax.set_ylim(Y0, Y1)
    ax.set_aspect(1.0 / max(np.cos(np.radians(lat0)), 0.2))
    span = max(east - west, north - south)
    major = 1.0 if span <= 8 else 2.0 if span <= 20 else 5.0
    lon_ticks = np.arange(np.ceil(west / major) * major, east + 1e-9, major)
    lat_ticks = np.arange(np.ceil(south / major) * major, north + 1e-9, major)
    ax.set_xticks(fx(lon_ticks))
    ax.set_xticklabels([_lon_fmt(v) for v in lon_ticks])
    ax.set_yticks(fy(lat_ticks))
    ax.set_yticklabels([_lat_fmt(v) for v in lat_ticks])
    ax.grid(True, color="#6B7280", linewidth=0.4, alpha=0.6, zorder=5)
    ax.tick_params(labelsize=8, top=True, right=True, labeltop=True, labelright=True)
    for sp in ax.spines.values():
        sp.set_linewidth(1.2)

    # north arrow
    ax.annotate("", xy=(0.93, 0.965), xytext=(0.93, 0.895), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>", color="#111827", lw=1.6), zorder=6)
    ax.text(0.93, 0.975, "N", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=12, fontweight="bold", zorder=6)

    # scale bar (a round number of km, measured along the mean latitude)
    km_per_deg = 111.32 * np.cos(np.radians(lat0))
    target_km = (east - west) * km_per_deg * 0.2
    bar_km = float(min((50, 100, 200, 250, 500), key=lambda k: abs(k - target_km)))
    bar_len = bar_km / km_per_deg
    x0 = X0 + (X1 - X0) * 0.04
    y0 = Y0 + (Y1 - Y0) * 0.04
    ax.plot([x0, x0 + bar_len], [y0, y0], color="#111827", linewidth=3, zorder=6, solid_capstyle="butt")
    ax.text(x0 + bar_len / 2, y0 + (Y1 - Y0) * 0.012, f"{bar_km:g} km", ha="center", va="bottom",
            fontsize=8, zorder=6, bbox=dict(facecolor="white", edgecolor="none", pad=1.2, alpha=0.8))

    # legend (colour bar with the class limits)
    cax = fig.add_axes([0.80, 0.25, 0.028, 0.5])
    cb = fig.colorbar(im, cax=cax, ticks=edges[1:-1] if len(edges) > 2 else edges)
    cb.ax.tick_params(labelsize=8)
    cb.ax.set_yticklabels([f"{v:g}" for v in (edges[1:-1] if len(edges) > 2 else edges)])
    cb.set_label(f"{value_name or val_col} ({unit})" if unit else (value_name or val_col), fontsize=9)

    fig.text(0.09, 0.94, title, fontsize=15, fontweight="bold", ha="left", va="center")
    fig.text(0.09, 0.905, f"Contour interval: {step:g} {unit}".strip() + "  |  Grid: WGS84 (EPSG:4326)",
             fontsize=9, color="#4B5563", ha="left", va="center")
    footer = source_note or ""
    fig.text(0.09, 0.075, footer, fontsize=7.5, color="#4B5563", ha="left", va="top", wrap=True)
    fig.text(0.09, 0.045, f"Generated by ClimaScope (c) {date.today().year} Shahd Aboalftoh Aboalazm - {date.today().isoformat()}",
             fontsize=7.5, color="#6B7280", ha="left", va="top")

    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi, facecolor="white")
    return buf.getvalue()
