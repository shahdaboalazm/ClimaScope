from datetime import date, timedelta
import time
import urllib.parse
import numpy as np
import pandas as pd
from providers.base import ClimateProvider, MONTH_COLS
from providers.http_utils import fetch_json

# Pin the reanalysis explicitly so results do not silently change if Open-Meteo
# changes its default "best match" model.
OPEN_METEO_MODEL = "era5"
CHUNK_SIZE = 10          # coordinates per request (keeps URLs short & under rate limits)
CHUNK_PAUSE_S = 0.4      # polite pause between chunks
MIN_MONTH_COVERAGE = 0.7  # a monthly mean needs >= 70 % of the days present
# Open-Meteo wind is at 10 m; NASA's WS2M is at 2 m.  FAO-56 log-profile factor.
WIND_10M_TO_2M = 4.87 / float(np.log(67.8 * 10 - 5.42))  # ~0.748
POST_PROCESS = {"WS2M": WIND_10M_TO_2M}

CANONICAL_TO_OPEN_METEO = {
    "T2M": "temperature_2m_mean",
    "T2M_MAX": "temperature_2m_max",
    "T2M_MIN": "temperature_2m_min",
    "PRECTOTCORR": "precipitation_sum",
    "RH2M": "relative_humidity_2m_mean",
    "WS2M": "wind_speed_10m_mean",
    "ALLSKY_SFC_SW_DWN": "shortwave_radiation_sum",
}


def build_grid_coordinates(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    step: float,
) -> tuple[list[float], list[float], int, int]:
    """Generate regular lat/lon grid pairs and return (lats, lons, n_lat, n_lon)."""
    if lat_max < lat_min or lon_max < lon_min:
        raise ValueError("Max coordinate must be greater than or equal to Min coordinate.")
    if step <= 0:
        raise ValueError("Grid step must be greater than 0.")

    lat_vals = np.round(np.arange(lat_min, lat_max + (step * 0.5), step), 4)
    lon_vals = np.round(np.arange(lon_min, lon_max + (step * 0.5), step), 4)

    lats, lons = [], []
    for la in lat_vals:
        for lo in lon_vals:
            lats.append(float(la))
            lons.append(float(lo))
    return lats, lons, len(lat_vals), len(lon_vals)


class OpenMeteoProvider(ClimateProvider):
    id = "open_meteo"
    name = "Open-Meteo Historical (ERA5 reanalysis)"
    short_name = "Open-Meteo ERA5"
    resolution = "0.25° (~28 km)"
    min_year = 1950
    requires_api_key = False
    supports_regional = True
    supports_point = True
    max_grid_points = 64
    max_points = 120
    supported_params = list(CANONICAL_TO_OPEN_METEO.keys())

    def _safe_date_bounds(self, start_year: int, end_year: int) -> tuple[str, str]:
        if end_year < start_year:
            raise ValueError("End year must be greater than or equal to start year.")
        start_str = f"{int(start_year)}-01-01"
        max_avail = date.today() - timedelta(days=5)
        raw_end = date(int(end_year), 12, 31)
        end_dt = min(raw_end, max_avail)
        return start_str, end_dt.isoformat()

    def _query_batch_coordinates(
        self,
        req_lats: list[float],
        req_lons: list[float],
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> pd.DataFrame:
        if not parameters:
            raise ValueError("Please select at least one climate parameter.")

        om_vars = [CANONICAL_TO_OPEN_METEO[p] for p in parameters if p in CANONICAL_TO_OPEN_METEO]
        if not om_vars:
            raise ValueError("None of the selected parameters are supported by Open-Meteo.")

        start_date, end_date = self._safe_date_bounds(start_year, end_year)

        locations: list[dict] = []
        n = len(req_lats)
        for start in range(0, n, CHUNK_SIZE):
            if start > 0:
                time.sleep(CHUNK_PAUSE_S)
            la = req_lats[start:start + CHUNK_SIZE]
            lo = req_lons[start:start + CHUNK_SIZE]
            query = urllib.parse.urlencode({
                "latitude": ",".join(f"{x:.4f}" for x in la),
                "longitude": ",".join(f"{x:.4f}" for x in lo),
                "start_date": start_date,
                "end_date": end_date,
                "daily": ",".join(om_vars),
                "models": OPEN_METEO_MODEL,
                "wind_speed_unit": "ms",
                "timezone": "UTC",
            })
            url = f"https://archive-api.open-meteo.com/v1/archive?{query}"
            payload = fetch_json(url, timeout=60)
            part = payload if isinstance(payload, list) else [payload]
            if len(part) != len(la):
                raise ValueError("Open-Meteo returned an unexpected number of locations.")
            locations.extend(part)

        all_rows = []

        for idx, loc in enumerate(locations):
            daily = loc.get("daily", {})
            times = daily.get("time", [])
            if not times:
                continue

            lat_val = req_lats[idx] if idx < len(req_lats) else float(loc.get("latitude", 0.0))
            lon_val = req_lons[idx] if idx < len(req_lons) else float(loc.get("longitude", 0.0))

            dt_index = pd.to_datetime(times)
            base_df = pd.DataFrame({"YEAR": dt_index.year, "MONTH": dt_index.month})
            days_in_month = dt_index.days_in_month.to_numpy()

            for canon_p in parameters:
                om_key = CANONICAL_TO_OPEN_METEO.get(canon_p)
                if not om_key or om_key not in daily:
                    continue

                series = pd.to_numeric(pd.Series(daily[om_key]), errors="coerce")
                temp = base_df.copy()
                temp["VAL"] = series.values * POST_PROCESS.get(canon_p, 1.0)
                temp["DIM"] = days_in_month

                grouped = temp.groupby(["YEAR", "MONTH"], as_index=False).agg(
                    VAL=("VAL", "mean"), N=("VAL", "count"), DIM=("DIM", "first")
                )
                # A monthly mean from a handful of days is not a monthly mean.
                grouped.loc[grouped["N"] < MIN_MONTH_COVERAGE * grouped["DIM"], "VAL"] = np.nan
                pivoted = grouped.pivot(index="YEAR", columns="MONTH", values="VAL")

                for yr, row_vals in pivoted.iterrows():
                    rec = {
                        "PARAMETER": canon_p,
                        "YEAR": int(yr),
                        "LAT": round(float(lat_val), 4),
                        "LON": round(float(lon_val), 4),
                    }
                    m_list = []
                    for m_num, m_name in enumerate(MONTH_COLS, start=1):
                        val = row_vals.get(m_num, np.nan)
                        if pd.notna(val):
                            rec[m_name] = round(float(val), 4)
                            m_list.append(float(val))
                        else:
                            rec[m_name] = np.nan
                    # Annual mean only when all 12 months are valid (no partial-year bias).
                    rec["ANN"] = round(float(np.mean(m_list)), 4) if len(m_list) == 12 else np.nan
                    all_rows.append(rec)

        df = pd.DataFrame(all_rows)
        if df.empty:
            raise ValueError("Open-Meteo returned no valid daily records for the selected area/years.")
        return df

    def fetch_point(
        self,
        lat: float,
        lon: float,
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> tuple[pd.DataFrame, int, dict]:
        df = self._query_batch_coordinates([lat], [lon], start_year, end_year, parameters)
        meta = {
            "provider": self.name,
            "resolution": self.resolution,
            "period": f"{start_year}–{end_year}",
            "mode": "Point",
            "notes": self._notes(parameters),
        }
        return df, 1, meta

    def _notes(self, parameters: list[str]) -> list[str]:
        notes = []
        if "WS2M" in parameters:
            notes.append(
                f"WS2M: Open-Meteo wind is measured at 10 m; converted to 2 m with the FAO-56 factor "
                f"(x{WIND_10M_TO_2M:.3f}) to be comparable with NASA POWER."
            )
        return notes

    def fetch_points(
        self,
        coords: list[tuple[float, float]],
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> tuple[pd.DataFrame, int, dict]:
        unique = list(dict.fromkeys((round(float(a), 4), round(float(b), 4)) for a, b in coords))
        if not unique:
            raise ValueError("No coordinates were provided.")
        if self.max_points and len(unique) > self.max_points:
            raise ValueError(
                f"{len(unique)} points requested, exceeding the safety limit of {self.max_points}."
            )
        df = self._query_batch_coordinates(
            [c[0] for c in unique], [c[1] for c in unique], start_year, end_year, parameters
        )
        meta = {
            "provider": self.name,
            "resolution": f"{self.resolution} (sampled at {len(unique)} given points)",
            "period": f"{start_year}–{end_year}",
            "mode": "Point list",
            "notes": self._notes(parameters),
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
        lats, lons, n_lat, n_lon = build_grid_coordinates(lat_min, lat_max, lon_min, lon_max, grid_step)
        total_pts = len(lats)
        if self.max_grid_points and total_pts > self.max_grid_points:
            raise ValueError(
                f"Grid has {total_pts} points ({n_lat}×{n_lon}), exceeding the safety limit of "
                f"{self.max_grid_points} points. Increase the grid step or narrow the bounding box."
            )

        df = self._query_batch_coordinates(lats, lons, start_year, end_year, parameters)
        meta = {
            "provider": self.name,
            "resolution": f"{self.resolution} (sampled at {grid_step}° grid: {total_pts} pts)",
            "period": f"{start_year}–{end_year}",
            "mode": "Regional Grid",
            "notes": self._notes(parameters),
        }
        return df, 1, meta