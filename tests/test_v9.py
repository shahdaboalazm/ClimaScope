import json
import pytest
from core import basemap, credits
from core.brand import COLORS, STEPS


def _world(tmp_path):
    feats = [{"type": "Feature", "properties": {"name": "Egypt", "name_ar": "مصر", "iso": "EG"},
              "geometry": {"type": "Polygon", "coordinates": [[[25, 22], [37, 22], [37, 32], [25, 32], [25, 22]]]}}]
    p = tmp_path / "w.geojson"
    p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    return p


def test_basemap_missing_files_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(basemap, "WORLD_PATH", tmp_path / "nope.geojson")
    assert basemap.basemap_available() is False


def test_country_labels_one_language(monkeypatch, tmp_path):
    monkeypatch.setattr(basemap, "WORLD_PATH", _world(tmp_path))
    basemap._load.cache_clear() if hasattr(basemap._load, "cache_clear") else None
    ar = basemap.country_labels("ar", ((21, 24), (33, 38)), 1)
    en = basemap.country_labels("en", ((21, 24), (33, 38)), 1)
    assert any("مصر" in str(x) for x in ar) and not any("Egypt" in str(x) for x in ar)
    assert any("Egypt" in str(x) for x in en) and not any("مصر" in str(x) for x in en)


def test_natural_earth_is_credited():
    assert any(i[1] == "Natural Earth" for i in credits.ITEMS)
    assert "Natural Earth" in credits.data_credit_short()


def test_arabic_copy_is_not_feminine():
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[1]
    bad = re.compile(r"(اختاري|اسألي|خدي|تأكدي|راجعي|افصلي|ارفعي|اكتبي|جربي|حددي)")
    for f in ["core/brand.py", "core/credits.py", "core/loader.py", "core/ui.py", "i18n/translations.py", "simple_mode.py", "app.py"]:
        assert not bad.search((root / f).read_text(encoding="utf-8")), f
    assert "اختر" in STEPS["ar"][0][1]


def test_dark_theme_in_sync():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    cfg = (root / ".streamlit/config.toml").read_text()
    assert 'base = "dark"' in cfg and COLORS["nile"] in cfg and COLORS["sand"] in cfg
