from abc import ABC, abstractmethod
import pandas as pd

MONTH_COLS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
STANDARD_COLS = ["PARAMETER", "YEAR", "LAT", "LON"] + MONTH_COLS + ["ANN"]

CANONICAL_PARAMETERS = {
    "T2M": {"en": "Mean Temperature at 2m", "ar": "متوسط درجة الحرارة", "unit": "°C"},
    "T2M_MAX": {"en": "Max Temperature at 2m", "ar": "درجة الحرارة العظمى", "unit": "°C"},
    "T2M_MIN": {"en": "Min Temperature at 2m", "ar": "درجة الحرارة الصغرى", "unit": "°C"},
    "PRECTOTCORR": {"en": "Precipitation (Daily Mean)", "ar": "معدل التساقط المطري", "unit": "mm/day"},
    "RH2M": {"en": "Relative Humidity", "ar": "الرطوبة النسبية", "unit": "%"},
    "WS2M": {"en": "Wind Speed", "ar": "سرعة الرياح", "unit": "m/s"},
    "ALLSKY_SFC_SW_DWN": {"en": "Solar Radiation", "ar": "الإشعاع الشمسي", "unit": "MJ/m²/day"},
}


class ClimateProvider(ABC):
    """Base contract that every live climate data provider must implement."""

    id: str = ""
    name: str = ""
    short_name: str = ""
    resolution: str = ""
    min_year: int = 1981
    requires_api_key: bool = False
    supports_regional: bool = True
    supports_point: bool = True
    max_grid_points: int | None = None
    max_points: int | None = None  # max coordinates per fetch_points() call
    supported_params: list[str] = list(CANONICAL_PARAMETERS.keys())

    def get_capabilities_summary(self, lang: str = "en") -> str:
        if lang == "ar":
            return f"الدقة المكانية: {self.resolution} | متاح منذ: {self.min_year} | بدون مفتاح API"
        return f"Spatial Resolution: {self.resolution} | Available since: {self.min_year} | No API key required"

    @abstractmethod
    def fetch_point(
        self,
        lat: float,
        lon: float,
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> tuple[pd.DataFrame, int, dict]:
        """Return (standardized_df, header_row, metadata_dict)."""

    def fetch_points(
        self,
        coords: list[tuple[float, float]],
        start_year: int,
        end_year: int,
        parameters: list[str],
    ) -> tuple[pd.DataFrame, int, dict]:
        """Fetch an explicit list of (lat, lon) points (optional capability)."""
        raise NotImplementedError(f"{self.short_name} does not support fetching a list of points.")

    @abstractmethod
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
        """Return (standardized_df, header_row, metadata_dict)."""