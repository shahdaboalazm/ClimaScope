# ClimaScope

**Turn decades of satellite climate data into a clear answer, a real map and a report you can trust.**

🔗 **Live app:** https://clima-scope.streamlit.app/

ClimaScope is a bilingual (English / العربية) web app that turns climate data (NASA POWER, Open-Meteo / ERA5) into
answers anyone can read, and into GIS files engineers can use. It was built as a final course project and is my
first website, so it may contain mistakes. Feedback is very welcome.

![ClimaScope home page](docs/screenshots/01-home-en.png)

## What it does

**Simple mode** — for everyone, no GIS or statistics needed:
pick a place, ask a question (*Is it getting hotter? Is rainfall changing? Compare two places*), and get a plain-language
answer with a confidence level, charts and a one-page report.

![Simple mode result](docs/screenshots/02-simple-result.png)

**Advanced mode** — the full toolkit:

- Fetch NASA POWER or Open-Meteo (ERA5) data for any region, or upload your own CSV / Excel file.
- Smart cleaning report and outlier detection (including a spatial KNN method).
- Trend analysis: linear regression, Mann-Kendall test and Sen's slope.
- Interactive maps on ClimaScope's own dark basemap (one language, no tile servers).

![Points map](docs/screenshots/03-points-map.png)

- IDW interpolation to a grid (up to 300 × 300), optional clipping to Egypt's border, and contour lines.

![IDW surface and contours](docs/screenshots/04-idw-contours.png)

- Exports: GeoJSON, Shapefile, CSV, GeoTIFF, contour lines, and a **finished map** (PNG/PDF) with title, colour classes,
  contours, coordinates, north arrow, scale bar, legend and data source.

![Finished map](docs/screenshots/05-finished-map.png)

- Arabic interface with full right-to-left support.

![Arabic home page](docs/screenshots/06-home-ar.png)

## Run it locally

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python scripts/fetch_egypt_boundary.py
python scripts/fetch_basemap_data.py
python -m streamlit run app.py
```

The two `fetch_*` scripts run once. They create `data/egypt_boundary.geojson`, `data/world_countries.geojson` and
`data/water_egypt.geojson`.

Tests: `python -m pip install -r requirements-dev.txt` then `python -m pytest -q`.

## Notes and limits

- Values are **modelled grid estimates** (NASA POWER cells are about 0.5° × 0.625°), not weather-station measurements.
- Trend results depend on the period and the number of years; the app shows a confidence level instead of a bare p-value.
- Open-Meteo's free tier is for non-commercial use only and has request limits.
- Built with Python, Streamlit, pandas, NumPy, SciPy, Plotly, Folium, Matplotlib, GeoPandas, Shapely and rasterio.

## Credits

Designed and developed by **Shahd Aboalftoh Aboalazm**. © 2026 Shahd Aboalftoh Aboalazm.

Thanks to Eng. **[Instructor name]** for the teaching and guidance throughout **[Course name]**.

Data and sources:

- **NASA POWER**: the data was obtained from the NASA Langley Research Center (LaRC) Prediction of Worldwide Energy
  Resource (POWER) Project, funded through the NASA Earth Science/Applied Science Program.
- **Open-Meteo.com**: weather data under CC BY 4.0 (https://open-meteo.com/), ERA5 reanalysis from Copernicus
  Climate Change Service. Changes were made (monthly aggregation, unit conversion).
- **Natural Earth** (public domain) for the basemap, **geoBoundaries** (CC BY 4.0) for the Egypt border,
  **OpenStreetMap** as an optional layer.

Full list and licences: [CREDITS.md](CREDITS.md).

## Licence

Free to use for education, research and personal work, with credit. Reusing, modifying or redistributing the source
code needs the author's written permission. See [LICENSE](LICENSE). Third-party material keeps its own licences.
