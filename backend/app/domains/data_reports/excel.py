"""Excel → typed rows.

Deliberately forgiving: real hokimiyat spreadsheets have merged title banners,
blank spacer rows and stray notes under the table. The parser therefore hunts
for the header row instead of assuming row 1, and stops at the first fully
blank row after data starts.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook

#: Rows kept in the DB payload. Charts aggregate server-side, so this only
#: bounds what the AI sees and what a future drill-down could show.
MAX_ROWS = 5000
#: How far down we hunt for a header row before giving up.
HEADER_SCAN_LIMIT = 25


class ExcelParseError(Exception):
    """Sheet could not be understood — message is shown to the uploader."""


#: Share of non-empty cells that must parse as numbers for a column to count
#: as numeric. Real sheets sprinkle "-", "yo'q" and notes through number
#: columns; demanding 100% would demote them to text and kill every chart.
NUMERIC_RATIO = 0.7


def _cell_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def normalize_header(text: str) -> str:
    """Collapse newlines/repeated spaces — Excel headers are full of both.

    "Reja\\n(mln so'm)" and "Reja  (mln so'm)" must land on one canonical name,
    otherwise the AI's column reference never matches.
    """
    return re.sub(r"\s+", " ", str(text)).strip()


def coerce_number(value: Any) -> float | None:
    """Parse a cell that *means* a number even when Excel stored it as text.

    Handles thin/non-breaking space thousand separators, comma decimals,
    percent signs and parenthesised negatives — all common in hokimiyat sheets.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = text.rstrip("%").strip()
    # Strip every flavour of thousands separator Excel emits.
    for space in (" ", " ", " ", " ", "'"):
        text = text.replace(space, "")
    # "1,5" is a decimal comma; "1,234.5" is a thousands comma.
    if "," in text and "." in text:
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    if not text or text in {"-", "."}:
        return None

    try:
        result = float(text)
    except ValueError:
        return None
    return -result if negative else result


def _is_blank(row: tuple) -> bool:
    return all(_cell_value(c) is None for c in row)


def _looks_like_header(row: tuple) -> bool:
    """A header row is mostly non-empty text and has ≥2 distinct labels."""
    values = [_cell_value(c) for c in row]
    labels = [v for v in values if isinstance(v, str)]
    if len(labels) < 2:
        return False
    # Reject rows that are mostly numbers — that is data, not a header.
    numeric = [v for v in values if isinstance(v, (int, float))]
    return len(labels) > len(numeric)


#: Placeholders that mean "no value" in Uzbek spreadsheets. Counting them as
#: text would demote an otherwise numeric column and kill its charts.
_BLANKS = {"-", "--", "—", "–", "n/a", "na", "yo'q", "yoq", "нет", "х", "x"}


def _infer_type(values: list[Any]) -> str:
    seen = [
        v for v in values
        if v is not None and not (isinstance(v, str) and v.strip().casefold() in _BLANKS)
    ]
    if not seen:
        return "text"
    # Dates first — ISO strings would also fail coerce_number, so order matters.
    dated = sum(1 for v in seen if isinstance(v, str) and _is_isoish(v))
    if dated / len(seen) >= NUMERIC_RATIO:
        return "date"
    numeric = sum(1 for v in seen if coerce_number(v) is not None)
    if numeric / len(seen) >= NUMERIC_RATIO:
        return "number"
    return "text"


def _is_isoish(value: str) -> bool:
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def _dedupe(names: list[str]) -> list[str]:
    out: list[str] = []
    seen: dict[str, int] = {}
    for name in names:
        if name in seen:
            seen[name] += 1
            out.append(f"{name} ({seen[name]})")
        else:
            seen[name] = 0
            out.append(name)
    return out


def _parse_rows(sheet_name: str, raw: list[tuple]) -> dict[str, Any]:
    """Bitta varaqning xom qatorlaridan typed jadval yasaydi.

    `parse_excel` va `parse_workbook` ikkalasi ham shu funksiyani chaqiradi —
    sarlavhani topish, ustun turini aniqlash qoidalari bitta joyda qoladi.
    """
    if not raw:
        raise ExcelParseError("Varaq bo'sh")

    header_idx = next(
        (i for i, row in enumerate(raw[:HEADER_SCAN_LIMIT]) if _looks_like_header(row)),
        None,
    )
    if header_idx is None:
        raise ExcelParseError(
            "Jadval sarlavhasi topilmadi — birinchi qatorda ustun nomlari bo'lishi kerak"
        )

    header = raw[header_idx]
    # Trailing empty header cells mark the right edge of the table.
    width = max(
        (i + 1 for i, c in enumerate(header) if _cell_value(c) is not None),
        default=0,
    )
    names = _dedupe([
        normalize_header(_cell_value(header[i]) or f"Ustun {i + 1}")
        for i in range(width)
    ])

    rows: list[dict[str, Any]] = []
    truncated = False
    for row in raw[header_idx + 1:]:
        if _is_blank(row):
            if rows:
                break  # blank line after data → end of table
            continue
        if len(rows) >= MAX_ROWS:
            truncated = True
            break
        rows.append({
            names[i]: _cell_value(row[i]) if i < len(row) else None
            for i in range(width)
        })

    if not rows:
        raise ExcelParseError("Jadvalda ma'lumot qatori topilmadi")

    columns = [
        {"name": name, "type": _infer_type([r.get(name) for r in rows])}
        for name in names
    ]

    return {
        "sheet_name": sheet_name,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }


def parse_excel(data: bytes) -> dict[str, Any]:
    """Return {sheet_name, columns, rows, row_count, truncated}.

    `rows` are dicts keyed by column name so downstream code never depends on
    positional indexes.
    """
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises a zoo of exceptions
        raise ExcelParseError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc

    try:
        sheet = _pick_sheet(wb)
        raw = list(sheet.iter_rows(values_only=True))
        title = sheet.title
    finally:
        wb.close()

    if not raw:
        raise ExcelParseError("Excel fayl bo'sh")
    return _parse_rows(title, raw)


#: Ko'pi bilan shuncha varaq o'qiladi. Bittasi ham tashlanmasligi kerak, lekin
#: 50 varaqli faylni to'liq LLM'ga berish ham mumkin emas.
MAX_SHEETS = 12


def parse_workbook(data: bytes) -> dict[str, Any]:
    """HAMMA varaqni o'qiydi: {sheets: [...], sheet_names: [...], skipped: [...]}.

    NEGA KERAK: `parse_excel` faqat eng katta varaqni oladi. To'rt varaqli
    faylda «3-varaqdagi ma'lumotdan foydalan» degan ko'rsatma shuning uchun
    bajarilmasdi — o'sha varaq umuman o'qilmagan bo'lardi. Dashboard endi
    varaqni nomi bo'yicha tanlaydi, ya'ni hamma varaq qo'lda bo'lishi shart.

    Sarlavhasi yoki ma'lumoti yo'q varaqlar (muqova, ko'rsatma varag'i)
    `skipped` ro'yxatiga tushadi va butun faylni yiqitmaydi.
    """
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises a zoo of exceptions
        raise ExcelParseError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc

    try:
        raw_sheets = [
            (ws.title, list(ws.iter_rows(values_only=True)))
            for ws in wb.worksheets[:MAX_SHEETS]
        ]
    finally:
        wb.close()

    sheets: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for title, raw in raw_sheets:
        try:
            sheets.append(_parse_rows(title, raw))
        except ExcelParseError as exc:
            skipped.append({"sheet_name": title, "reason": str(exc)})

    if not sheets:
        reason = skipped[0]["reason"] if skipped else "Excel faylda varaq yo'q"
        raise ExcelParseError(reason)

    return {
        "sheets": sheets,
        "sheet_names": [s["sheet_name"] for s in sheets],
        "skipped": skipped,
    }


def _pick_sheet(wb):
    """Largest sheet by cell count — title//instruction tabs are usually tiny."""
    best = None
    best_size = -1
    for ws in wb.worksheets:
        size = (ws.max_row or 0) * (ws.max_column or 0)
        if size > best_size:
            best, best_size = ws, size
    if best is None:
        raise ExcelParseError("Excel faylda varaq yo'q")
    return best
