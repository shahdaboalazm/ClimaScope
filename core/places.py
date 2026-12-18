"""Ready-made places for the Simple mode (Egyptian cities, approximate city-centre coordinates)."""
from __future__ import annotations

PLACES: list[dict] = [
    {"id": "cairo", "en": "Cairo", "ar": "القاهرة", "lat": 30.04, "lon": 31.24},
    {"id": "giza", "en": "Giza", "ar": "الجيزة", "lat": 30.01, "lon": 31.21},
    {"id": "alexandria", "en": "Alexandria", "ar": "الإسكندرية", "lat": 31.20, "lon": 29.92},
    {"id": "port_said", "en": "Port Said", "ar": "بورسعيد", "lat": 31.27, "lon": 32.30},
    {"id": "damietta", "en": "Damietta", "ar": "دمياط", "lat": 31.42, "lon": 31.81},
    {"id": "mansoura", "en": "Mansoura", "ar": "المنصورة", "lat": 31.04, "lon": 31.38},
    {"id": "tanta", "en": "Tanta", "ar": "طنطا", "lat": 30.79, "lon": 31.00},
    {"id": "ismailia", "en": "Ismailia", "ar": "الإسماعيلية", "lat": 30.59, "lon": 32.27},
    {"id": "suez", "en": "Suez", "ar": "السويس", "lat": 29.97, "lon": 32.55},
    {"id": "fayoum", "en": "Fayoum", "ar": "الفيوم", "lat": 29.31, "lon": 30.84},
    {"id": "beni_suef", "en": "Beni Suef", "ar": "بني سويف", "lat": 29.07, "lon": 31.10},
    {"id": "minya", "en": "Minya", "ar": "المنيا", "lat": 28.11, "lon": 30.75},
    {"id": "asyut", "en": "Asyut", "ar": "أسيوط", "lat": 27.18, "lon": 31.18},
    {"id": "sohag", "en": "Sohag", "ar": "سوهاج", "lat": 26.56, "lon": 31.69},
    {"id": "qena", "en": "Qena", "ar": "قنا", "lat": 26.16, "lon": 32.72},
    {"id": "luxor", "en": "Luxor", "ar": "الأقصر", "lat": 25.69, "lon": 32.64},
    {"id": "aswan", "en": "Aswan", "ar": "أسوان", "lat": 24.09, "lon": 32.90},
    {"id": "hurghada", "en": "Hurghada", "ar": "الغردقة", "lat": 27.26, "lon": 33.81},
    {"id": "sharm", "en": "Sharm El-Sheikh", "ar": "شرم الشيخ", "lat": 27.91, "lon": 34.33},
    {"id": "el_arish", "en": "El-Arish", "ar": "العريش", "lat": 31.13, "lon": 33.80},
    {"id": "marsa_matrouh", "en": "Marsa Matrouh", "ar": "مرسى مطروح", "lat": 31.35, "lon": 27.24},
    {"id": "siwa", "en": "Siwa", "ar": "سيوة", "lat": 29.20, "lon": 25.52},
    {"id": "kharga", "en": "Kharga Oasis", "ar": "الخارجة", "lat": 25.45, "lon": 30.55},
]

PLACES_BY_ID = {p["id"]: p for p in PLACES}


def place_name(place: dict, lang: str) -> str:
    return place["ar"] if lang == "ar" else place["en"]


def custom_place(lat: float, lon: float) -> dict:
    return {
        "id": f"{lat:.2f}_{lon:.2f}",
        "en": f"{lat:.2f}°N, {lon:.2f}°E",
        "ar": f"{lat:.2f}°N، {lon:.2f}°E",
        "lat": float(lat),
        "lon": float(lon),
    }
