import io

import pandas as pd

LAT_CANDIDATES = {"LAT", "LATITUDE", "Y", "NORTHING"}
LON_CANDIDATES = {"LON", "LONG", "LONGITUDE", "X", "EASTING"}
CLIMATE_KEYWORDS = LAT_CANDIDATES | LON_CANDIDATES | {
    "PARAMETER", "YEAR", "DATE", "STATION", "ELEVATION", "JAN", "ANN", "TEMP", "RAIN"
}
END_HEADER_MARKER = "-END HEADER-"
CANDIDATE_SEPS = [",", ";", "\t"]


def _first_keyword_row(rows: list[list]) -> int | None:
    """Index of the first row that has two or more known climate/coordinate keywords."""
    for idx, row in enumerate(rows):
        tokens = {str(cell).strip().upper() for cell in row if pd.notna(cell)}
        if len(tokens & CLIMATE_KEYWORDS) >= 2:
            return idx
    return None


def _detect_header_row_from_rows(rows: list[list]) -> int:
    """البحث الذكي عن صف العناوين الفعلي في أي ملف مناخي."""
    # 1. البحث عن سطر نهاية مقدمة NASA POWER
    for idx, row in enumerate(rows):
        row_text = " ".join(str(cell).strip().upper() for cell in row if pd.notna(cell))
        if END_HEADER_MARKER in row_text:
            return idx + 1

    # 2. البحث عن أول صف يحتوي على كلمتين مفتاحيتين أو أكثر (مثل LAT و LON)
    idx = _first_keyword_row(rows)
    return 0 if idx is None else idx


def _sep_from_line(line: str) -> str:
    counts = {s: line.count(s) for s in CANDIDATE_SEPS}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _decode_bytes(raw: bytes) -> str:
    """UTF-8 (with or without BOM) first, then Windows Arabic, then Latin-1."""
    for enc in ("utf-8-sig", "cp1256", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _locate_csv_header(lines: list[str], manual_header_row: int | None = None) -> tuple[int, str]:
    """Return (0-based header line index, delimiter)."""
    if manual_header_row:
        idx = max(int(manual_header_row) - 1, 0)
        return idx, _sep_from_line(lines[idx] if idx < len(lines) else "")

    for i, line in enumerate(lines):
        if END_HEADER_MARKER in line.upper():
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            return i + 1, _sep_from_line(nxt)

    for sep in CANDIDATE_SEPS:
        idx = _first_keyword_row([line.split(sep) for line in lines])
        if idx is not None:
            return idx, sep

    return 0, _sep_from_line(lines[0] if lines else "")


def detect_coord_columns(columns: list[str]) -> tuple[str | None, str | None]:
    """التعرف التلقائي على أعمدة دائرة العرض وخط الطول بأي مسمى شائع."""
    detected_lat = next((c for c in columns if c.upper() in LAT_CANDIDATES), None)
    detected_lon = next((c for c in columns if c.upper() in LON_CANDIDATES), None)
    return detected_lat, detected_lon


def load_climate_file(file_source, manual_header_row: int | None = None) -> tuple[pd.DataFrame, int]:
    """قراءة أي ملف CSV أو Excel لبيانات مناخية مع تخطي المقدمات تلقائياً."""
    is_path = isinstance(file_source, str)
    filename = file_source.lower() if is_path else file_source.name.lower()

    if filename.endswith(".csv"):
        if is_path:
            with open(file_source, "rb") as f:
                raw_bytes = f.read()
        elif hasattr(file_source, "getvalue"):
            raw_bytes = file_source.getvalue()
        else:
            raw_bytes = file_source.read()

        text = _decode_bytes(raw_bytes)
        lines = text.splitlines()
        header_idx, sep = _locate_csv_header(lines[:80], manual_header_row)
        df = pd.read_csv(io.StringIO(text), sep=sep, skiprows=header_idx)

    elif filename.endswith((".xlsx", ".xls")):
        if manual_header_row:
            header_idx = manual_header_row - 1
        else:
            preview = pd.read_excel(file_source, header=None, nrows=50)
            rows = preview.values.tolist()
            header_idx = _detect_header_row_from_rows(rows)

        if not is_path:
            file_source.seek(0)
        df = pd.read_excel(file_source, skiprows=header_idx)

    else:
        raise ValueError("صيغة الملف غير مدعومة. يرجى رفع ملف CSV أو Excel.")

    # تنظيف أسماء الأعمدة وحذف الصفوف والأعمدة الفارغة تماماً
    df.columns = [str(col).strip() for col in df.columns]
    df = df.dropna(how="all", axis=0).dropna(how="all", axis=1).reset_index(drop=True)

    if df.shape[1] < 2 or df.empty:
        raise ValueError(
            "تعذّر قراءة الجدول (عمود واحد أو ملف فارغ). تأكد من رقم صف العناوين ومن الفاصل بين الأعمدة."
        )

    return df, header_idx + 1
