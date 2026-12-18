# ClimaScope

**See the climate of any place in Egypt, in plain words, on a real map.**

ClimaScope turns climate data (NASA POWER, Open-Meteo / ERA5) into answers anyone can read, and into GIS files
engineers can use.

- **Simple mode**: pick a place, ask a question (is it getting hotter? how much rain?), get a plain-language
  answer with a confidence level, charts and a one-page report.
- **Advanced mode**: fetch or upload data, clean it, detect outliers, run trend tests (linear regression,
  Mann-Kendall, Sen's slope), interpolate with IDW and export GeoJSON, Shapefile, CSV, GeoTIFF, contour lines and
  a finished PNG/PDF map.

## Run it

```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Run the tests with `python -m pip install -r requirements-dev.txt` then `python -m pytest -q`.

The built-in Egypt border is `data/egypt_boundary.geojson`. Create it once with
`python scripts/fetch_egypt_boundary.py`.

## Credits

Designed and developed by **Shahd Aboalftoh Aboalazm**. Copyright (c) 2026 Shahd Aboalftoh Aboalazm.

Data, basemaps, methods and software come from the sources listed in [CREDITS.md](CREDITS.md)
(NASA POWER, Open-Meteo, Copernicus ERA5, Natural Earth, OpenStreetMap, geoBoundaries and open-source libraries).
Their rights belong to their owners.

Values are modelled grid estimates, not station measurements. Provided for education and research without warranty.

## Licence

Free to use for education, research and personal work, with credit. Reusing or modifying the source code needs
the author's written permission. See [LICENSE](LICENSE). Third-party material keeps its own licences ([CREDITS.md](CREDITS.md)).


## Map background (one-time step)

ClimaScope draws its own dark basemap from Natural Earth (public domain), so labels appear in one language only
(the app language). Run once, then commit the two files it creates:

    python scripts/fetch_basemap_data.py

This creates `data/world_countries.geojson` and `data/water_egypt.geojson`. Without them the app falls back to the
optional OpenStreetMap layer.
