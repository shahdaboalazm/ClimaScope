# Credits and licences: ClimaScope

© 2026 Shahd Aboalftoh Aboalazm. Designed and developed by Shahd Aboalftoh Aboalazm.

ClimaScope uses the open data, methods and software below. Their rights belong to their owners.

## Data

- **NASA POWER**: Monthly climate data (temperature, rainfall, wind, ...), ~0.5° × 0.625° grid. Licence/terms: NASA open data; acknowledgement and access date requested. <https://power.larc.nasa.gov/>
  - Acknowledgement/citation: The data was obtained from the NASA Langley Research Center (LaRC) Prediction of Worldwide Energy Resource (POWER) Project funded through the NASA Earth Science/Applied Science Program. (NASA asks users to also state the POWER dataset version and the date the data was accessed.)
- **Open-Meteo (ERA5 reanalysis)**: Alternative climate data source and comparison. Licence/terms: CC BY 4.0 (credit, licence link and a note of changes required, with a link next to the data); free for non-commercial use only. <https://open-meteo.com/>
  - Acknowledgement/citation: Weather data by Open-Meteo.com (https://open-meteo.com/), licence CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes were made: monthly aggregation, unit conversion and 10 m wind converted to 2 m. Contains modified Copernicus Climate Change Service information. Hersbach, H. et al. (2023) ERA5 hourly data on single levels from 1940 to present. Copernicus Climate Change Service (C3S) Climate Data Store. doi:10.24381/cds.adbb2d47
## Boundary

- **geoBoundaries (gbOpen)**: Egypt border used for clipping. Licence/terms: CC BY 4.0. <https://www.geoboundaries.org/>
  - Acknowledgement/citation: Runfola, D. et al. (2020) geoBoundaries: A global database of political administrative boundaries. PLoS ONE 15(4): e0231866.
## Basemap

- **Natural Earth**: ClimaScope's own dark basemap and the finished map (countries, Nile, lakes). Licence/terms: Public domain. <https://www.naturalearthdata.com/>
  - Acknowledgement/citation: Made with Natural Earth. Free vector and raster map data at naturalearthdata.com.
- **OpenStreetMap (optional layer)**: Optional background layer, only when switched on. Licence/terms: ODbL 1.0; tile usage policy applies. <https://www.openstreetmap.org/copyright>
  - Acknowledgement/citation: © OpenStreetMap contributors.
## Method

- **Mann-Kendall test; Sen's slope**: Trend significance and size. Licence/terms: Published methods.
  - Acknowledgement/citation: Mann, H.B. (1945) Econometrica 13:245-259; Kendall, M.G. (1975) Rank Correlation Methods; Sen, P.K. (1968) J. Am. Stat. Assoc. 63:1379-1389.
- **Inverse Distance Weighting (IDW)**: Spatial interpolation of the climate surface. Licence/terms: Published method.
  - Acknowledgement/citation: Shepard, D. (1968) Proc. 23rd ACM National Conference, 517-524.
- **FAO-56 wind-height conversion**: Open-Meteo 10 m wind to 2 m (factor 0.748). Licence/terms: Published method.
  - Acknowledgement/citation: Allen, R.G. et al. (1998) Crop evapotranspiration, FAO Irrigation and Drainage Paper 56.
## Design

- **ColorBrewer palettes**: Colour-blind-safe map colours. Licence/terms: Apache 2.0 (Cynthia Brewer, Penn State). <https://colorbrewer2.org/>
  - Acknowledgement/citation: Colour specifications by Cynthia A. Brewer, Geography, Pennsylvania State University.
- **viridis colour map**: Generic sequential palette. Licence/terms: CC0. <https://bids.github.io/colormap/>
  - Acknowledgement/citation: van der Walt, S. and Smith, N. (matplotlib colour maps).
- **Cairo and Inter fonts**: Interface typography. Licence/terms: SIL Open Font License 1.1. <https://fonts.google.com/>
  - Acknowledgement/citation: Cairo (Mohamed Gaber, Accademia di Belle Arti di Urbino); Inter (Rasmus Andersson).
## Software

- **Streamlit**: Web application framework. Licence/terms: Apache 2.0. <https://streamlit.io/>
- **pandas, NumPy, SciPy**: Data handling, statistics, spatial search. Licence/terms: BSD-3-Clause. <https://pandas.pydata.org/>
- **Plotly**: Interactive charts. Licence/terms: MIT. <https://plotly.com/python/>
- **Folium and Leaflet**: Interactive maps. Licence/terms: MIT (Folium), BSD-2-Clause (Leaflet). <https://python-visualization.github.io/folium/>
- **Matplotlib and contourpy**: Finished map (PNG/PDF) and contour lines. Licence/terms: Matplotlib licence (BSD-compatible), BSD-3-Clause. <https://matplotlib.org/>
- **GeoPandas, Shapely, pyproj, rasterio**: Geographic files, clipping, coordinate systems, GeoTIFF export. Licence/terms: BSD-3-Clause / MIT. <https://geopandas.org/>

## Disclaimer

Values are modelled grid estimates (about 55 km cells), not station measurements. ClimaScope is provided for education and research without warranty; check local observations before taking decisions.
