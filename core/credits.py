"""Every third-party source, licence and citation used by the app (shown in the app and in CREDITS.md)."""
from __future__ import annotations

from core.brand import APP_NAME, AUTHOR, COPYRIGHT

# (group, name, what it is used for, licence / terms, link, required acknowledgement or citation)
ITEMS: list[tuple[str, str, str, str, str, str]] = [
    ("Data", "NASA POWER", "Monthly climate data (temperature, rainfall, wind, ...), ~0.5\u00b0 \u00d7 0.625\u00b0 grid",
     "NASA open data; acknowledgement and access date requested", "https://power.larc.nasa.gov/",
     "The data was obtained from the NASA Langley Research Center (LaRC) Prediction of Worldwide Energy "
     "Resource (POWER) Project funded through the NASA Earth Science/Applied Science Program. "
     "(NASA asks users to also state the POWER dataset version and the date the data was accessed.)"),
    ("Data", "Open-Meteo (ERA5 reanalysis)", "Alternative climate data source and comparison",
     "CC BY 4.0 (credit, licence link and a note of changes required, with a link next to the data); free for non-commercial use only", "https://open-meteo.com/",
     "Weather data by Open-Meteo.com (https://open-meteo.com/), licence CC BY 4.0 "
     "(https://creativecommons.org/licenses/by/4.0/). Changes were made: monthly aggregation, unit conversion "
     "and 10 m wind converted to 2 m. Contains modified Copernicus Climate Change Service information. "
     "Hersbach, H. et al. (2023) ERA5 hourly data on single levels from 1940 to present. Copernicus Climate "
     "Change Service (C3S) Climate Data Store. doi:10.24381/cds.adbb2d47"),
    ("Boundary", "geoBoundaries (gbOpen)", "Egypt border used for clipping", "CC BY 4.0",
     "https://www.geoboundaries.org/",
     "Runfola, D. et al. (2020) geoBoundaries: A global database of political administrative boundaries. "
     "PLoS ONE 15(4): e0231866."),
    ("Basemap", "Natural Earth", "ClimaScope's own dark basemap and the finished map (countries, Nile, lakes)",
     "Public domain", "https://www.naturalearthdata.com/",
     "Made with Natural Earth. Free vector and raster map data at naturalearthdata.com."),
    ("Basemap", "OpenStreetMap (optional layer)", "Optional background layer, only when switched on",
     "ODbL 1.0; tile usage policy applies", "https://www.openstreetmap.org/copyright",
     "\u00a9 OpenStreetMap contributors."),
    ("Method", "Mann-Kendall test; Sen's slope", "Trend significance and size",
     "Published methods", "",
     "Mann, H.B. (1945) Econometrica 13:245-259; Kendall, M.G. (1975) Rank Correlation Methods; "
     "Sen, P.K. (1968) J. Am. Stat. Assoc. 63:1379-1389."),
    ("Method", "Inverse Distance Weighting (IDW)", "Spatial interpolation of the climate surface",
     "Published method", "", "Shepard, D. (1968) Proc. 23rd ACM National Conference, 517-524."),
    ("Method", "FAO-56 wind-height conversion", "Open-Meteo 10 m wind to 2 m (factor 0.748)", "Published method", "",
     "Allen, R.G. et al. (1998) Crop evapotranspiration, FAO Irrigation and Drainage Paper 56."),
    ("Design", "ColorBrewer palettes", "Colour-blind-safe map colours", "Apache 2.0 (Cynthia Brewer, Penn State)",
     "https://colorbrewer2.org/", "Colour specifications by Cynthia A. Brewer, Geography, Pennsylvania State University."),
    ("Design", "viridis colour map", "Generic sequential palette", "CC0", "https://bids.github.io/colormap/",
     "van der Walt, S. and Smith, N. (matplotlib colour maps)."),
    ("Design", "Cairo and Inter fonts", "Interface typography", "SIL Open Font License 1.1",
     "https://fonts.google.com/", "Cairo (Mohamed Gaber, Accademia di Belle Arti di Urbino); Inter (Rasmus Andersson)."),
    ("Software", "Streamlit", "Web application framework", "Apache 2.0", "https://streamlit.io/", ""),
    ("Software", "pandas, NumPy, SciPy", "Data handling, statistics, spatial search", "BSD-3-Clause", "https://pandas.pydata.org/", ""),
    ("Software", "Plotly", "Interactive charts", "MIT", "https://plotly.com/python/", ""),
    ("Software", "Folium and Leaflet", "Interactive maps", "MIT (Folium), BSD-2-Clause (Leaflet)", "https://python-visualization.github.io/folium/", ""),
    ("Software", "Matplotlib and contourpy", "Finished map (PNG/PDF) and contour lines", "Matplotlib licence (BSD-compatible), BSD-3-Clause",
     "https://matplotlib.org/", ""),
    ("Software", "GeoPandas, Shapely, pyproj, rasterio", "Geographic files, clipping, coordinate systems, GeoTIFF export",
     "BSD-3-Clause / MIT", "https://geopandas.org/", ""),
]

DISCLAIMER = {
    "en": ("Values are modelled grid estimates (about 55 km cells), not station measurements. "
           "ClimaScope is provided for education and research without warranty; check local observations "
           "before taking decisions."),
    "ar": ("القيم تقديرات نموذجية على شبكة (خلايا حوالي 55 كم) وليست قياسات محطات. "
           "ClimaScope مقدَّم للتعليم والبحث بدون أي ضمان، وراجع القياسات المحلية قبل أي قرار."),
}


def credit_line(lang: str = "en") -> str:
    if lang == "ar":
        return f"صُمم وطُوّر بواسطة {AUTHOR} \u00b7 {COPYRIGHT}"
    return f"Designed and developed by {AUTHOR} \u00b7 {COPYRIGHT}"


def data_notice_md(provider: str, lang: str = "en", accessed: str | None = None) -> str:
    """The credit line shown right next to the data. Open-Meteo requires a visible link wherever its data are displayed."""
    from datetime import date

    p = (provider or "").lower()
    day = accessed or date.today().isoformat()
    parts = []
    if "nasa" in p:
        parts.append(
            (f"البيانات: [NASA POWER](https://power.larc.nasa.gov/) (مركز لانجلي للأبحاث، مشروع POWER)، تاريخ الوصول {day}."
             if lang == "ar" else
             f"Data: [NASA POWER](https://power.larc.nasa.gov/) (NASA Langley Research Center POWER Project), accessed {day}."))
    if "open-meteo" in p or "open_meteo" in p:
        parts.append(
            (f"[Weather data by Open-Meteo.com](https://open-meteo.com/) بترخيص [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)، "
             "وتحتوي معلومات معدّلة من Copernicus Climate Change Service. تم التعديل: تجميع شهري وتحويل وحدات وتحويل الرياح من 10 م إلى 2 م."
             if lang == "ar" else
             "[Weather data by Open-Meteo.com](https://open-meteo.com/), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
             "Contains modified Copernicus Climate Change Service information. Changes made: monthly aggregation, unit conversion and "
             "10 m wind converted to 2 m."))
    return " ".join(parts)


def export_credit_text(provider: str, lang: str = "en") -> str:
    """Plain-text credit written inside exported files (GeoJSON, Shapefile zip, CSV column, GeoTIFF tag)."""
    import re

    notice = data_notice_md(provider, "en") or "Data: user-supplied file."
    notice = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", notice)
    return (f"{notice} Modelled grid estimates, not station measurements. "
            f"Made with {APP_NAME} by {AUTHOR}, {COPYRIGHT}.")


def data_credit_short() -> str:
    return "Data: NASA POWER; Open-Meteo / Copernicus ERA5. Map background: Natural Earth (public domain); OpenStreetMap optional. Boundary: geoBoundaries (CC BY 4.0)."


def credits_markdown() -> str:
    lines = [f"# Credits and licences: {APP_NAME}", "", f"{COPYRIGHT}. Designed and developed by {AUTHOR}.", "",
             "ClimaScope uses the open data, methods and software below. Their rights belong to their owners.", ""]
    group = None
    for g, name, use, lic, link, cite in ITEMS:
        if g != group:
            lines += [f"## {g}", ""]
            group = g
        lines.append(f"- **{name}**: {use}. Licence/terms: {lic}." + (f" <{link}>" if link else ""))
        if cite:
            lines.append(f"  - Acknowledgement/citation: {cite}")
    lines += ["", "## Disclaimer", "", DISCLAIMER["en"], ""]
    return "\n".join(lines)
