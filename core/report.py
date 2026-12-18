"""One-page, self-contained HTML report (open in a browser; Print -> Save as PDF)."""
from __future__ import annotations

import html
from datetime import date

from core.credits import credit_line, data_credit_short

LEVEL_COLORS = {
    "strong": "#1F5F6B", "moderate": "#2E7D6B", "inconclusive": "#B7791F", "none": "#64748B", "info": "#1F5F6B",
}


def build_report_html(
    title: str,
    story: dict,
    charts_html: list[str] | None = None,
    lang: str = "en",
    footer: str = "",
    generated_label: str = "Generated",
) -> str:
    ar = lang == "ar"
    e = html.escape
    color = LEVEL_COLORS.get(story.get("level", "info"), "#1F5F6B")
    bullets = "".join(f"<li>{e(b)}</li>" for b in story.get("bullets", []))
    charts = "".join(f'<div class="chart">{c}</div>' for c in (charts_html or []))
    direction = "rtl" if ar else "ltr"
    return f"""<!doctype html>
<html lang="{'ar' if ar else 'en'}" dir="{direction}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<style>
  body {{ font-family: 'IBM Plex Sans Arabic', 'Cairo', Inter, system-ui, sans-serif; color:#0f172a;
         max-width: 860px; margin: 2rem auto; padding: 0 1rem; line-height: 1.7; }}
  h1 {{ font-size: 1.1rem; color:#475569; font-weight: 600; margin: 0 0 1rem; }}
  .headline {{ font-size: 1.6rem; font-weight: 700; line-height: 1.5; padding: .6rem 1rem;
               border-inline-start: 6px solid {color}; background: #f8fafc; }}
  .badge {{ display:inline-block; margin: .8rem 0; padding: .15rem .7rem; border-radius: 999px;
            color:#fff; background:{color}; font-size:.9rem; }}
  ul {{ padding-inline-start: 1.2rem; }}
  .chart {{ margin: 1rem 0; }}
  footer {{ margin-top: 2rem; color:#64748b; font-size:.85rem; border-top:1px solid #e2e8f0; padding-top:.6rem; }}
  @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
<h1>{e(title)}</h1>
<div class="headline">{e(story.get('headline', ''))}</div>
<span class="badge">{e(story.get('level_label', ''))}</span>
<p>{e(story.get('meaning', ''))}</p>
<ul>{bullets}</ul>
{charts}
<footer>{e(footer)} {e(generated_label)}: <span dir="ltr">{date.today().isoformat()}</span><br>
<span dir="ltr">{e(data_credit_short())}</span><br>{e(credit_line(lang))}</footer>
</body>
</html>
"""
