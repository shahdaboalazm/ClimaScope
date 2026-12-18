"""Tests for the plain-language layer (Simple mode)."""
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from core.insights import compare_story, confidence_level, monthly_extremes, trend_story
from core.places import PLACES, PLACES_BY_ID, custom_place
from core.report import build_report_html


def _stats(**kw):
    base = dict(mean_annual=22.0, slope=0.05, lin_p=0.001, mk_p=0.002, n_years=30, y0=1996, y1=2025)
    base.update(kw)
    return base


# ------------------------------------------------------------ confidence
@pytest.mark.parametrize("n,lp,mp,expected", [
    (30, 0.001, 0.001, "strong"),
    (8, 0.01, 0.01, "moderate"),
    (30, 0.01, 0.40, "inconclusive"),
    (30, 0.40, 0.01, "inconclusive"),
    (30, 0.40, 0.50, "none"),
])
def test_confidence_levels(n, lp, mp, expected):
    assert confidence_level(n, lp, mp) == expected


# ------------------------------------------------------------ temperature stories
def test_temp_story_strong_english_numbers():
    s = trend_story("temp", "Cairo", _stats(), "en")
    # 0.05 per year x 29 years = 1.45 -> "1.4" or "1.5" (float formatting); must say risen + Cairo + period
    assert "Cairo" in s["headline"] and "risen" in s["headline"]
    assert "1996" in s["headline"] and "2025" in s["headline"]
    assert s["level"] == "strong"
    assert any("per decade" in b for b in s["bullets"])


def test_temp_story_falling_arabic():
    s = trend_story("temp", "أسوان", _stats(slope=-0.04), "ar")
    assert "انخفضت" in s["headline"] and "أسوان" in s["headline"]


def test_temp_story_no_trend_does_not_claim_change():
    s = trend_story("temp", "Cairo", _stats(lin_p=0.5, mk_p=0.6, slope=0.002), "en")
    assert s["level"] == "none"
    assert "No clear" in s["headline"] and "risen" not in s["headline"]


def test_temp_story_inconclusive_wording():
    s = trend_story("temp", "Cairo", _stats(lin_p=0.01, mk_p=0.3), "en")
    assert s["level"] == "inconclusive" and "inconclusive" in s["headline"]


def test_story_has_source_caveat():
    s = trend_story("temp", "Cairo", _stats(), "en")
    assert any("not a single weather-station" in b for b in s["bullets"])


# ------------------------------------------------------------ rain
def test_rain_arid_warning_and_units():
    s = trend_story("rain", "Aswan", _stats(mean_annual=1.5, slope=-0.02, lin_p=0.6, mk_p=0.7), "en")
    assert any("very dry" in b for b in s["bullets"])
    assert any("mm" in b for b in s["bullets"])


def test_rain_not_arid_has_no_warning():
    s = trend_story("rain", "Alexandria", _stats(mean_annual=180, slope=-1.0), "en")
    assert not any("very dry" in b for b in s["bullets"])


# ------------------------------------------------------------ months
def test_monthly_extremes_temperature():
    monthly = dict(zip(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"],
                       [14, 15, 18, 22, 26, 28, 29.5, 29, 27, 24, 19, 15]))
    out = monthly_extremes(monthly, "temp", "en")[0]
    assert "July" in out and "January" in out
    assert "يوليو" in monthly_extremes(monthly, "temp", "ar")[0]


def test_monthly_extremes_skipped_with_too_few_months():
    assert monthly_extremes({"JAN": 1, "FEB": 2}, "temp", "en") == []


def test_monthly_extremes_skipped_for_dry_rain():
    monthly = {m: 0.1 for m in ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]}
    assert monthly_extremes(monthly, "rain", "en") == []


# ------------------------------------------------------------ compare
def test_compare_temperature_names_warmer_place():
    a = _stats(mean_annual=21.8)
    b = _stats(mean_annual=26.1)
    s = compare_story("temp", "Cairo", "Aswan", a, b, "en")
    assert "Aswan is about 4.3" in s["headline"] and "warmer than Cairo" in s["headline"]
    assert s["level"] == "info" and len(s["bullets"]) == 3


def test_compare_similar_temperature():
    s = compare_story("temp", "A", "B", _stats(mean_annual=22.0), _stats(mean_annual=22.1), "en")
    assert "almost the same" in s["headline"]


def test_compare_rain_arabic():
    s = compare_story("rain", "الإسكندرية", "أسوان", _stats(mean_annual=180), _stats(mean_annual=2), "ar")
    assert "أكثر مطراً" in s["headline"] or "متقاربة" in s["headline"]


# ------------------------------------------------------------ places / report
def test_places_are_valid_and_unique():
    ids = [p["id"] for p in PLACES]
    assert len(ids) == len(set(ids)) == len(PLACES_BY_ID)
    for p in PLACES:
        assert 21 <= p["lat"] <= 32 and 24 <= p["lon"] <= 37, p["id"]  # inside Egypt's bounding box
        assert p["en"] and p["ar"]


def test_custom_place():
    p = custom_place(30.0, 31.0)
    assert p["id"] == "30.00_31.00" and p["lat"] == 30.0


def test_report_html_escapes_and_is_rtl_for_arabic():
    story = {"headline": "<script>alert(1)</script>", "level": "strong", "level_label": "قوي",
             "meaning": "m", "bullets": ["a & b"]}
    out = build_report_html("T", story, ["<div>chart</div>"], lang="ar", footer="f")
    assert 'dir="rtl"' in out and "<script>alert" not in out and "a &amp; b" in out
    assert "<div>chart</div>" in out  # chart html passes through untouched


# ------------------------------------------------------------ simple_mode analysis (network patched)
def _fake_nasa(kind_values):
    def fetch(lat, lon, start, end, param):
        rows = []
        for yr in range(2000, 2025):
            base = kind_values(yr)
            row = {"PARAMETER": param, "YEAR": yr, "LAT": round(lat, 4), "LON": round(lon, 4)}
            months = [base + 6 * np.sin((m - 4) / 12 * 2 * np.pi) for m in range(12)]
            for name, v in zip(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], months):
                row[name] = round(float(v), 3)
            row["ANN"] = round(float(np.mean(months)), 3)
            rows.append(row)
        return pd.DataFrame(rows), 1, {"provider": "NASA POWER"}
    return fetch


def test_simple_mode_hot_question_end_to_end():
    pytest.importorskip("streamlit")
    import simple_mode
    from i18n.translations import get_text

    # Warming of 0.04 deg/year with a little noise -> should be reported as a strong rise
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.1, 25)
    with patch.object(simple_mode, "_fetch_point", _fake_nasa(lambda yr: 22 + 0.04 * (yr - 2000) + noise[yr - 2000])):
        res = simple_mode._build_result("hot", [PLACES_BY_ID["cairo"]], "temp", "en", get_text("en"))
    assert res["story"]["level"] == "strong"
    assert "risen" in res["story"]["headline"] and "Cairo" in res["story"]["headline"]
    assert res["file_name"] == "ClimateReport_cairo_temp.html"
    assert res["report"].startswith(b"<!doctype html>")


def test_simple_mode_compare_two_places():
    pytest.importorskip("streamlit")
    import simple_mode
    from i18n.translations import get_text

    def fetch(lat, lon, start, end, param):
        offset = 5.0 if lat < 25 else 0.0  # the southern place is 5 degrees warmer
        return _fake_nasa(lambda yr: 22 + offset)(lat, lon, start, end, param)

    with patch.object(simple_mode, "_fetch_point", fetch):
        res = simple_mode._build_result(
            "compare", [PLACES_BY_ID["cairo"], PLACES_BY_ID["aswan"]], "temp", "en", get_text("en")
        )
    assert "Aswan" in res["story"]["headline"] and "warmer than Cairo" in res["story"]["headline"]


def test_simple_mode_rain_converted_to_mm_per_year():
    pytest.importorskip("streamlit")
    import simple_mode
    from i18n.translations import get_text

    # constant 0.5 mm/day in every month -> about 182 mm/year
    def fetch(lat, lon, start, end, param):
        rows = []
        for yr in range(2000, 2025):
            row = {"PARAMETER": param, "YEAR": yr, "LAT": lat, "LON": lon, "ANN": 0.5}
            row.update({m: 0.5 for m in ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]})
            rows.append(row)
        return pd.DataFrame(rows), 1, {}

    with patch.object(simple_mode, "_fetch_point", fetch):
        a = simple_mode._analyze_place(PLACES_BY_ID["alexandria"], "rain", "en", get_text("en"))
    assert a["stats"]["mean_annual"] == pytest.approx(182.6, abs=0.5)
    assert a["unit"] == "mm"
