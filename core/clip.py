"""Optional clipping of the IDW surface by a boundary the user uploads (Shapefile .zip, GeoJSON, GeoPackage)."""
from __future__ import annotations

import io
import json
import os
import tempfile
import zipfile

from pathlib import Path

import numpy as np

EGYPT_BOUNDARY_PATH = Path(__file__).resolve().parent.parent / "data" / "egypt_boundary.geojson"
EGYPT_BUFFER_DEG = 0.05  # ~5 km: the shipped outline is simplified, so keep coastal cells that sit on it
SIMPLIFY_DEG = 0.001  # ~100 m: keeps the boundary shape, makes the point-in-polygon test fast


def load_boundary_wkt(file_bytes: bytes, file_name: str) -> str:
    """Read the uploaded boundary and return ONE polygon geometry in WGS84 (EPSG:4326) as WKT.

    A text string is used so that Streamlit can cache on it and the IDW code stays free of geopandas.
    """
    import geopandas as gpd

    name = file_name.lower()
    with tempfile.TemporaryDirectory() as tmp:
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                for member in zf.namelist():  # refuse path tricks like ../../x
                    target = os.path.realpath(os.path.join(tmp, member))
                    if not target.startswith(os.path.realpath(tmp) + os.sep) and target != os.path.realpath(tmp):
                        raise ValueError("The ZIP file contains unsafe paths.")
                zf.extractall(tmp)
            shp = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs if f.lower().endswith(".shp")]
            if not shp:
                raise ValueError("No .shp file was found inside the ZIP.")
            gdf = gpd.read_file(shp[0])
        elif name.endswith((".geojson", ".json", ".gpkg")):
            path = os.path.join(tmp, "boundary" + os.path.splitext(name)[1])
            with open(path, "wb") as f:
                f.write(file_bytes)
            gdf = gpd.read_file(path)
        else:
            raise ValueError("Unsupported boundary format. Use a zipped Shapefile, GeoJSON or GeoPackage.")

    if gdf.empty:
        raise ValueError("The boundary file has no features.")
    if gdf.crs is None:
        raise ValueError("The boundary has no coordinate system (.prj missing), so it cannot be placed on the map.")

    gdf = gdf.to_crs(epsg=4326)
    gdf = gdf[gdf.geometry.notna() & gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    if gdf.empty:
        raise ValueError("The boundary must contain polygons (not points or lines).")

    union = gdf.geometry.union_all() if hasattr(gdf.geometry, "union_all") else gdf.geometry.unary_union
    union = union.simplify(SIMPLIFY_DEG, preserve_topology=True)
    return union.wkt


def make_inside_mask(boundary_wkt: str):
    """Return f(lat_array, lon_array) -> boolean array: True where the point is inside the boundary."""
    import shapely

    geom = shapely.from_wkt(boundary_wkt)
    shapely.prepare(geom)

    def inside(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        return np.asarray(shapely.contains_xy(geom, np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)))

    return inside


def egypt_boundary_available() -> bool:
    return EGYPT_BOUNDARY_PATH.exists()


def load_egypt_boundary_wkt(path: Path | str | None = None, buffer_deg: float = EGYPT_BUFFER_DEG) -> str:
    """Built-in Egypt outline (data/egypt_boundary.geojson, WGS84) as WKT, with a small coastal margin."""
    from shapely.geometry import shape
    from shapely.ops import unary_union

    p = Path(path) if path else EGYPT_BOUNDARY_PATH
    if not p.exists():
        raise FileNotFoundError("data/egypt_boundary.geojson is missing. Run scripts/fetch_egypt_boundary.py once.")
    fc = json.loads(p.read_text(encoding="utf-8"))
    feats = fc["features"] if fc.get("type") == "FeatureCollection" else [fc]
    geom = unary_union([shape(f["geometry"] if "geometry" in f else f) for f in feats])
    if buffer_deg:
        geom = geom.buffer(buffer_deg)
    return geom.simplify(SIMPLIFY_DEG, preserve_topology=True).wkt
