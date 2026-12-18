"""Turn statistics into plain-language findings (English / Arabic).

Pure functions: numbers in, text out. No Streamlit, no pandas needed, easy to test.

Every story is a dict:
    headline     one sentence with the main finding
    level        "strong" | "moderate" | "inconclusive" | "none" | "info"
    level_label  short, translated confidence label
    meaning      one or two sentences saying what the level means
    bullets      supporting facts (averages, rate per decade, hottest month ...)
"""
from __future__ import annotations

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"],
    "ar": ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
           "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
}
MONTH_KEYS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS_IN_MONTH = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
ARID_ANNUAL_RAIN_MM = 50.0

LEVEL_LABELS = {
    "en": {"strong": "Strong evidence", "moderate": "Moderate evidence",
           "inconclusive": "Inconclusive", "none": "No clear trend", "info": "For information"},
    "ar": {"strong": "دليل قوي", "moderate": "دليل متوسط",
           "inconclusive": "غير حاسم", "none": "لا يوجد اتجاه واضح", "info": "للاطلاع"},
}

MEANINGS = {
    "en": {
        "strong": "Both statistical tests agree and there are enough years, so this change is very unlikely to be chance.",
        "moderate": "Both tests agree, but the record is short (under 10 years), so treat it with some caution.",
        "inconclusive": "One test sees a trend and the other does not, so we cannot be sure. More years of data would help.",
        "none": "Year-to-year ups and downs are larger than any steady change, so no real trend can be claimed.",
    },
    "ar": {
        "strong": "الاختباران الإحصائيان متفقان وعدد السنوات كافٍ، لذلك من غير المرجّح أن يكون هذا التغيّر مجرد صدفة.",
        "moderate": "الاختباران متفقان لكن السجل قصير (أقل من 10 سنوات)، فالنتيجة تحتاج حذراً.",
        "inconclusive": "أحد الاختبارين يرى اتجاهاً والآخر لا يراه، فلا يمكن الجزم. وجود سنوات أكثر سيساعد.",
        "none": "التذبذب الطبيعي من سنة لأخرى أكبر من أي تغيّر ثابت، فلا يمكن الادعاء بوجود اتجاه حقيقي.",
    },
}


def confidence_level(n_years: int, lin_p: float, mk_p: float) -> str:
    """strong / moderate / inconclusive / none, from the two trend tests."""
    lin_sig, mk_sig = lin_p < 0.05, mk_p < 0.05
    if lin_sig and mk_sig:
        return "strong" if n_years >= 10 else "moderate"
    if lin_sig or mk_sig:
        return "inconclusive"
    return "none"


def _t(lang: str) -> str:
    return "ar" if lang == "ar" else "en"


def _unit_word(kind: str, lang: str) -> str:
    if kind == "temp":
        return "°م" if lang == "ar" else "°C"
    return "مم" if lang == "ar" else "mm"


def monthly_extremes(monthly: dict, kind: str, lang: str = "en") -> list[str]:
    """Hottest/coldest (or wettest/driest) month as bullet text. `monthly` maps JAN..DEC -> value."""
    lang = _t(lang)
    vals = {k: v for k, v in monthly.items() if k in MONTH_KEYS and v == v}
    if len(vals) < 6:
        return []
    hi = max(vals, key=vals.get)
    lo = min(vals, key=vals.get)
    names = MONTHS[lang]
    u = _unit_word(kind, lang)
    hi_n, lo_n = names[MONTH_KEYS.index(hi)], names[MONTH_KEYS.index(lo)]
    if kind == "temp":
        if lang == "ar":
            return [f"أسخن شهر: {hi_n} (حوالي {vals[hi]:.1f}{u})، وأبرد شهر: {lo_n} (حوالي {vals[lo]:.1f}{u})."]
        return [f"Hottest month: {hi_n} (about {vals[hi]:.1f}{u}); coldest: {lo_n} (about {vals[lo]:.1f}{u})."]
    if vals[hi] < 0.5:
        return []
    if lang == "ar":
        return [f"أكثر شهر مطراً: {hi_n} (حوالي {vals[hi]:.1f} {u})، وأجفّ شهر: {lo_n} (حوالي {vals[lo]:.1f} {u})."]
    return [f"Wettest month: {hi_n} (about {vals[hi]:.1f} {u}); driest: {lo_n} (about {vals[lo]:.1f} {u})."]


def trend_story(kind: str, place: str, stats: dict, lang: str = "en", monthly: dict | None = None) -> dict:
    """Story for one place.

    kind  "temp" (values in °C) or "rain" (values in mm per YEAR).
    stats mean_annual, slope (per year, same unit), lin_p, mk_p, n_years, y0, y1
    """
    lang = _t(lang)
    ar = lang == "ar"
    u = _unit_word(kind, lang)
    span = max(int(stats["y1"]) - int(stats["y0"]), 1)
    slope = float(stats["slope"])
    total = slope * span
    level = confidence_level(int(stats["n_years"]), float(stats["lin_p"]), float(stats["mk_p"]))
    y0, y1 = int(stats["y0"]), int(stats["y1"])
    up = slope > 0

    if kind == "temp":
        amount = f"{abs(total):.1f}{u}"
        if level in ("strong", "moderate"):
            if ar:
                headline = f"{'ارتفعت' if up else 'انخفضت'} درجة الحرارة في {place} بحوالي {amount} من {y0} إلى {y1}."
            else:
                headline = f"Temperature in {place} has {'risen' if up else 'fallen'} by about {amount} between {y0} and {y1}."
        elif level == "inconclusive":
            if ar:
                headline = f"هناك إشارة إلى {'ارتفاع' if up else 'انخفاض'} في الحرارة في {place} (حوالي {amount}) لكن الدليل غير حاسم."
            else:
                headline = f"There are hints that temperature in {place} is {'rising' if up else 'falling'} (about {amount}), but the evidence is inconclusive."
        else:
            if ar:
                headline = f"لا يوجد اتجاه واضح في درجة الحرارة في {place} من {y0} إلى {y1}."
            else:
                headline = f"No clear temperature trend in {place} between {y0} and {y1}."
        rate = f"{slope * 10:+.2f}{u}"
        avg_line = (f"متوسط الحرارة السنوي: {stats['mean_annual']:.1f}{u}." if ar
                    else f"Average annual temperature: {stats['mean_annual']:.1f}{u}.")
        rate_line = (f"معدل التغيّر: {rate} لكل 10 سنوات." if ar else f"Rate of change: {rate} per decade.")
    else:
        amount = f"{abs(total):.0f} {u}"
        mean = float(stats["mean_annual"])
        if level in ("strong", "moderate"):
            if ar:
                headline = f"{'زادت' if up else 'قلّت'} الأمطار السنوية في {place} بحوالي {amount} من {y0} إلى {y1}."
            else:
                headline = f"Annual rainfall in {place} has {'increased' if up else 'decreased'} by about {amount} between {y0} and {y1}."
        elif level == "inconclusive":
            if ar:
                headline = f"هناك إشارة إلى {'زيادة' if up else 'نقص'} في الأمطار في {place} (حوالي {amount}) لكن الدليل غير حاسم."
            else:
                headline = f"There are hints that rainfall in {place} is {'increasing' if up else 'decreasing'} (about {amount}), but the evidence is inconclusive."
        else:
            if ar:
                headline = f"لا يوجد اتجاه واضح في الأمطار في {place} من {y0} إلى {y1}."
            else:
                headline = f"No clear rainfall trend in {place} between {y0} and {y1}."
        avg_line = (f"متوسط الأمطار السنوي: حوالي {mean:.0f} {u}." if ar
                    else f"Average annual rainfall: about {mean:.0f} {u}.")
        rate_line = (f"معدل التغيّر: {slope * 10:+.1f} {u} لكل 10 سنوات." if ar
                     else f"Rate of change: {slope * 10:+.1f} {u} per decade.")

    bullets = [avg_line, rate_line]
    if monthly:
        bullets += monthly_extremes(monthly, kind, lang)
    if kind == "rain" and float(stats["mean_annual"]) < ARID_ANNUAL_RAIN_MM:
        bullets.append(
            "المنطقة جافة جداً: الأمطار قليلة ومتقلّبة، لذلك يصعب الجزم بأي اتجاه."
            if ar else
            "This is a very dry area: rain is rare and erratic, so any trend is hard to establish."
        )
    bullets.append(
        f"المصدر: بيانات شبكية من NASA POWER (خلية بحجم 55 كم تقريباً)، وهي ليست قياس محطة أرصاد واحدة. الفترة: {y0}–{y1}."
        if ar else
        f"Source: NASA POWER gridded data (cells of about 55 km), not a single weather-station measurement. Period: {y0}–{y1}."
    )
    return {
        "headline": headline,
        "level": level,
        "level_label": LEVEL_LABELS[lang][level],
        "meaning": MEANINGS[lang][level],
        "bullets": bullets,
    }


def compare_story(kind: str, name_a: str, name_b: str, stats_a: dict, stats_b: dict, lang: str = "en") -> dict:
    """Story comparing two places (same variable, same period)."""
    lang = _t(lang)
    ar = lang == "ar"
    u = _unit_word(kind, lang)
    ma, mb = float(stats_a["mean_annual"]), float(stats_b["mean_annual"])
    diff = mb - ma

    if kind == "temp":
        if abs(diff) < 0.2:
            headline = (f"متوسط الحرارة في {name_a} و{name_b} متقارب (الفرق أقل من 0.2{u})." if ar
                        else f"Average temperature in {name_a} and {name_b} is almost the same (difference under 0.2{u}).")
        else:
            hot, cold = (name_b, name_a) if diff > 0 else (name_a, name_b)
            headline = (f"{hot} أسخن من {cold} بحوالي {abs(diff):.1f}{u} في المتوسط السنوي." if ar
                        else f"{hot} is about {abs(diff):.1f}{u} warmer than {cold} on average over the year.")
        mean_fmt = lambda v: f"{v:.1f}{u}"  # noqa: E731
    else:
        small = max(10.0, 0.1 * max(ma, mb))
        if abs(diff) < small:
            headline = (f"كمية الأمطار في {name_a} و{name_b} متقاربة." if ar
                        else f"Rainfall in {name_a} and {name_b} is similar.")
        else:
            wet, dry = (name_b, name_a) if diff > 0 else (name_a, name_b)
            headline = (f"{wet} أكثر مطراً من {dry} بحوالي {abs(diff):.0f} {u} في السنة." if ar
                        else f"{wet} gets about {abs(diff):.0f} {u} more rain per year than {dry}.")
        mean_fmt = lambda v: f"{v:.0f} {u}"  # noqa: E731

    bullets = []
    for name, st in ((name_a, stats_a), (name_b, stats_b)):
        lvl = confidence_level(int(st["n_years"]), float(st["lin_p"]), float(st["mk_p"]))
        lvl_label = LEVEL_LABELS[lang][lvl]
        per_decade = float(st["slope"]) * 10
        dec = f"{per_decade:+.2f}{u}" if kind == "temp" else f"{per_decade:+.1f} {u}"
        if ar:
            bullets.append(f"{name}: المتوسط السنوي {mean_fmt(st['mean_annual'])}، والتغيّر {dec} لكل 10 سنوات ({lvl_label}).")
        else:
            bullets.append(f"{name}: annual average {mean_fmt(st['mean_annual'])}; change {dec} per decade ({lvl_label}).")
    bullets.append(
        "المصدر: NASA POWER، نفس الفترة ونفس الطريقة للمكانين."
        if ar else "Source: NASA POWER, same period and method for both places."
    )
    return {
        "headline": headline,
        "level": "info",
        "level_label": LEVEL_LABELS[lang]["info"],
        "meaning": ("الفرق المعروض هو فرق متوسطين على بيانات شبكية، وليس قياس محطة." if ar
                    else "The difference shown is between two gridded averages, not station measurements."),
        "bullets": bullets,
    }
