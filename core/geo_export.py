import io
import os
import tempfile
import json
import zipfile
import geopandas as gpd
import pandas as pd

# Re-exported for backwards compatibility (the logic lives in core.crs).
from core.crs import detect_auto_utm_epsg, get_crs_options  # noqa: F401


def build_geodataframe(
    df: pd.DataFrame,
    lat_col: str,
    lon_col: str,
    target_epsg: int = 4326,
) -> gpd.GeoDataFrame:
    """Convert cleaned DataFrame to GeoDataFrame and reproject if needed."""
    clean_df = df.copy()
    clean_df[lat_col] = pd.to_numeric(clean_df[lat_col], errors="coerce")
    clean_df[lon_col] = pd.to_numeric(clean_df[lon_col], errors="coerce")
    clean_df = clean_df.dropna(subset=[lat_col, lon_col])

    gdf = gpd.GeoDataFrame(
        clean_df,
        geometry=gpd.points_from_xy(clean_df[lon_col], clean_df[lat_col]),
        crs="EPSG:4326",
    )

    if target_epsg != 4326:
        gdf = gdf.to_crs(epsg=target_epsg)
        gdf["X_PROJ"] = gdf.geometry.x.round(3)
        gdf["Y_PROJ"] = gdf.geometry.y.round(3)

    return gdf


def _truncate_shapefile_columns(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Ensure attribute field names are <= 10 chars and unique for Shapefile DBF format."""
    renamed = gdf.copy()
    new_cols = []
    used = set()

    for col in renamed.columns:
        if col == "geometry":
            new_cols.append(col)
            continue

        base = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in str(col))[:10]
        if not base:
            base = "FIELD"

        candidate = base
        counter = 1
        while candidate.upper() in used:
            suffix = str(counter)
            candidate = f"{base[:10 - len(suffix)]}{suffix}"
            counter += 1

        used.add(candidate.upper())
        new_cols.append(candidate)

    renamed.columns = new_cols
    return renamed


def export_to_geojson_bytes(gdf: gpd.GeoDataFrame, credit: str = "") -> bytes:
    """Serialize GeoDataFrame to UTF-8 GeoJSON bytes.

    RFC 7946 GeoJSON is always WGS84 lon/lat, so a projected GeoDataFrame is
    reprojected first (the X_PROJ/Y_PROJ attributes keep the projected values).
    """
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    text = gdf.to_json(drop_id=True)
    if credit:  # GeoJSON allows extra top-level members; readers ignore them
        obj = json.loads(text)
        obj["credits"] = credit
        text = json.dumps(obj, ensure_ascii=False)
    return text.encode("utf-8")


def export_to_shapefile_zip_bytes(gdf: gpd.GeoDataFrame, layer_name: str = "climate_points", credit: str = "") -> bytes:
    """Write ESRI Shapefile components into an in-memory ZIP archive."""
    shp_gdf = _truncate_shapefile_columns(gdf)

    with tempfile.TemporaryDirectory() as tmpdir:
        shp_path = os.path.join(tmpdir, f"{layer_name}.shp")
        shp_gdf.to_file(shp_path, driver="ESRI Shapefile", encoding="utf-8")
        if credit:
            with open(os.path.join(tmpdir, "README_CREDITS.txt"), "w", encoding="utf-8") as fh:
                fh.write(credit + "\n")

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for fname in os.listdir(tmpdir):
                full_path = os.path.join(tmpdir, fname)
                zf.write(full_path, arcname=fname)

    return zip_buffer.getvalue()


def export_to_csv_bytes(gdf: gpd.GeoDataFrame, credit: str = "") -> bytes:
    """Export attribute table (without geometry object) to CSV bytes."""
    plain_df = pd.DataFrame(gdf.drop(columns=["geometry"]))
    if credit:
        plain_df["CREDIT"] = credit
    return plain_df.to_csv(index=False).encode("utf-8-sig")