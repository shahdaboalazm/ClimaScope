import io
import urllib.parse
import pandas as pd
from core.loader import load_climate_file
from providers.base import ClimateProvider, CANONICAL_PARAMETERS
from providers.http_utils import fetch_bytes, fetch_json

MONTH_NUM_TO_COL = {
    1: "JAN", 2: "FEB", 3: "MAR", 4: "APR",
    5: "MAY", 6: "JUN", 7: "JUL", 8: "AUG",
    9: "SEP", 10: "OCT", 11: "NOV", 12: "DEC",
    13: "ANN",
}


MAX_TILE_DEG = 10.0   # NASA POWER regional API: each side of one request must be 2-10 degrees
MIN_TILE_DEG = 2.0


def split_span(lo: float, hi: float, max_span: float = MAX_TILE_DEG) -> list[tuple[float, float]]:
    """Cut [lo, hi] into equal pieces no longer than max_span (adjacent pieces share an edge)."""
    span = hi - lo
    n = max(1, int(-(-span // max_span)))  # ceil
    step = span / n
    return [(round(lo + i * step, 4), round(lo + (i + 1) * step, 4)) for i in range(n)]


class NasaPowerProvider(ClimateProvider):
    id = "nasa_power"
    name = "NASA POWER (MERRA-2 / CERES)"
    short_name = "NASA POWER"
    resolution = "0.5° × 0.625° (~55 km)"
    min_year = 1981
    requires_api_key = False
    supports_regional = True
    supports_point = True
    max_grid_points = None
    supported_params = list(CANONICAL_PARAMETERS.keys())

    def fetch_point(
        self,
        lat: float,
        lon: float,
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> tuple[pd.DataFrame, int, dict]:
        if not parameters:
            raise ValueError("Please select at least one climate parameter.")
        if end_year < start_year:
            raise ValueError("End year must be greater than or equal to start year.")

        query = urllib.parse.urlencode({
            "parameters": ",".join(parameters),
            "community": "AG",
            "longitude": round(float(lon), 4),
            "latitude": round(float(lat), 4),
            "start": int(start_year),
            "end": int(end_year),
            "format": "JSON",
        })
        url = f"https://power.larc.nasa.gov/api/temporal/monthly/point?{query}"
        payload = fetch_json(url, timeout=45)

        param_dict = payload.get("properties", {}).get("parameter", {})
        if not param_dict:
            raise ValueError("NASA POWER returned no records for the selected point.")

        rows = []
        for param_name, ym_values in param_dict.items():
            by_year: dict[int, dict[str, float]] = {}
            for ym_str, val in ym_values.items():
                if len(ym_str) != 6:
                    continue
                yr = int(ym_str[:4])
                m_num = int(ym_str[4:6])
                col_name = MONTH_NUM_TO_COL.get(m_num)
                if col_name:
                    by_year.setdefault(yr, {})[col_name] = float(val)

            for yr in sorted(by_year.keys()):
                row = {
                    "PARAMETER": param_name,
                    "YEAR": yr,
                    "LAT": round(float(lat), 4),
                    "LON": round(float(lon), 4),
                }
                for m_idx in range(1, 14):
                    c_name = MONTH_NUM_TO_COL[m_idx]
                    row[c_name] = by_year[yr].get(c_name, -999.0)
                rows.append(row)

        df = pd.DataFrame(rows)
        if df.empty:
            raise ValueError("No valid yearly rows parsed from NASA POWER.")

        meta = {
            "provider": self.name,
            "resolution": self.resolution,
            "period": f"{start_year}–{end_year}",
            "mode": "Point",
            "notes": [],
        }
        return df, 1, meta

    def fetch_regional(
        self,
        lat_min: float,
        lat_max: float,
        lon_min: float,
        lon_max: float,
        start_year: int,
        end_year: int,
        parameters: list[str],
        grid_step: float = 0.5,
    ) -> tuple[pd.DataFrame, int, dict]:
        if not parameters:
            raise ValueError("Please select at least one climate parameter.")
        if end_year <= start_year:
            raise ValueError("NASA POWER regional endpoint requires at least a 2-year span (End Year > Start Year).")

        lat_span = lat_max - lat_min
        lon_span = lon_max - lon_min
        if not (lat_span >= MIN_TILE_DEG and lon_span >= MIN_TILE_DEG):
            raise ValueError(
                "NASA POWER regional API requires Latitude and Longitude spans of at least 2° "
                f"(current: {lat_span:.2f}° Lat × {lon_span:.2f}° Lon)."
            )

        # The API accepts at most 10° per side, so a larger area (e.g. all of Egypt) is fetched in tiles.
        tiles = [(a, b, c, d)
                 for (a, b) in split_span(lat_min, lat_max)
                 for (c, d) in split_span(lon_min, lon_max)]
        dfs = []
        last_header_row = 1
        for param in parameters:
            for t_lat_min, t_lat_max, t_lon_min, t_lon_max in tiles:
                query = urllib.parse.urlencode({
                    "parameters": param,
                    "community": "AG",
                    "latitude-min": round(float(t_lat_min), 4),
                    "latitude-max": round(float(t_lat_max), 4),
                    "longitude-min": round(float(t_lon_min), 4),
                    "longitude-max": round(float(t_lon_max), 4),
                    "start": int(start_year),
                    "end": int(end_year),
                    "format": "CSV",
                })
                url = f"https://power.larc.nasa.gov/api/temporal/monthly/regional?{query}"
                csv_bytes = fetch_bytes(url, timeout=60)

                buf = io.BytesIO(csv_bytes)
                buf.name = f"nasa_power_{param}.csv"
                part_df, last_header_row = load_climate_file(buf)
                dfs.append(part_df)

        combined_df = pd.concat(dfs, ignore_index=True)
        if len(tiles) > 1:
            combined_df = combined_df.drop_duplicates().reset_index(drop=True)  # tiles share their edge nodes
        meta = {
            "provider": self.name,
            "resolution": self.resolution,
            "period": f"{start_year}–{end_year}",
            "mode": "Regional Grid",
            "notes": [],
        }
        return combined_df, last_header_row, meta