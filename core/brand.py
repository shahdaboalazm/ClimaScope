"""Name, author and colours of the app: one place, so nothing is out of sync."""

APP_NAME = "ClimaScope"
AUTHOR = "Shahd Aboalftoh Aboalazm"
YEAR = 2026
COPYRIGHT = f"\u00a9 {YEAR} {AUTHOR}"

TAGLINE = {
    "en": "Turn decades of satellite climate data into a clear answer, a real map and a report you can trust.",
    "ar": "حوّل عقوداً من بيانات المناخ الفضائية إلى إجابة واضحة وخريطة حقيقية وتقرير تثق به.",
}
STEPS = {
    "en": [("1", "Pick a place", "Any city or coordinate, from Alexandria to Aswan."),
           ("2", "Ask a question", "Is it getting hotter? How much rain falls?"),
           ("3", "Get a clear answer", "Plain words, a confidence level, charts and a ready report.")],
    "ar": [("1", "اختر مكاناً", "أي مدينة أو إحداثيات، من الإسكندرية إلى أسوان."),
           ("2", "اطرح سؤالاً", "هل الجو يزداد حرارة؟ وكم تبلغ الأمطار؟"),
           ("3", "احصل على إجابة واضحة", "بكلام بسيط ودرجة ثقة ورسوم وتقرير جاهز.")],
}

# Palette "deep Nile night": dark blue gradient page, teal primary, one warm terracotta accent, light ink.
COLORS = {
    "ink": "#E6EEF2",          # body text
    "heading": "#F2F7F9",      # headings
    "nile": "#1B7F93",         # primary (white text on it passes AA)
    "nile_dark": "#145A68",
    "nile_light": "#4FC3D6",   # links, highlights, chart line
    "sand": "#0B1E2D",         # page base
    "sand_dark": "#091723",    # sidebar
    "paper": "#12304A",        # cards, inputs
    "sun": "#E8A27C",          # accent
    "muted": "#9DB4C0",
    "line": "#25455C",
    "sage": "#7FB3A5",
}
