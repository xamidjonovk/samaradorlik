"""Excel → the raw grid, with real A1 addresses.

The second parse path, alongside `app.domains.data_reports.excel`. They answer different
questions and neither replaces the other:

  data_reports.excel.parse_workbook  → a NORMALISED table: it hunts for the header
      row, drops the banner and the blank spacers, and returns rows as dicts
      keyed by column name. Addresses are gone by design — the old spec
      referred to columns by name precisely because that is all it had.

  grid.read_grid (here)        → the sheet EXACTLY as it sits in the file:
      every cell at its true address, blank rows included, merges reported.

The manual builder needs this one. The user clicks a cell and drags a range,
and the admin confirms that what is drawn matches the file — neither is
possible once the banner row and the blank spacers have been tidied away.

Both paths stay. Upload validation still compares header text through the
normalised parse, and the optional prose summary still reads the tidy table.

Presentation is deliberately NOT done here. `values` carries what Excel
stores; `formats` carries the number-format string for the cells that have
one. A percent cell holding 0.927 comes back as 0.927 with format "0.0%", and
the frontend renders "92,7%". Formatting here would mean the numbers the user
picks and the numbers compute() reads had passed through a lossy string.
"""
from __future__ import annotations

import io
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

from app.domains.data_reports.excel import ExcelParseError, repair_xlsx

#: Per sheet. A real hokimiyat workbook is a few hundred rows; the cap exists
#: so one pathological file cannot ship a million cells to a browser that has
#: to render every one of them as a selectable target.
MAX_ROWS = 600
MAX_COLS = 80

#: Parts in one ref ("B5,B7,B11" is three). A person picking cells by hand
#: does not reach fifty; the cap is there so a hand-edited spec cannot turn one
#: column into thousands of reads.
MAX_REF_PARTS = 50

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def a1(row: int, col: int) -> str:
    """(1-based row, 1-based col) → "B5"."""
    return f"{get_column_letter(col)}{row}"


def parse_ref(ref: str) -> tuple[int, int, int, int]:
    """ONE part: "B5" or "B5:D12" → (row1, col1, row2, col2), 1-based inclusive.

    Normalised so row1 <= row2 and col1 <= col2: a range dragged upwards or
    leftwards arrives here reversed, and every caller would otherwise have to
    remember to sort it.

    A ref may hold several comma-separated parts — see parse_parts, which is
    what callers dealing with a user's selection should use.
    """
    try:
        col1, row1, col2, row2 = range_boundaries(str(ref).strip().upper())
    except Exception as exc:  # noqa: BLE001 — openpyxl raises several types
        raise ExcelParseError(f"Yaroqsiz katak manzili: {ref}") from exc
    if row1 is None or row2 is None or col1 is None or col2 is None:
        # A whole-column ("B:B") or whole-row ("5:5") reference. The builder
        # never produces one — selection is always bounded — and accepting it
        # would mean an unbounded read.
        raise ExcelParseError(f"To'liq ustun yoki qator manzili qo'llab-quvvatlanmaydi: {ref}")
    return min(row1, row2), min(col1, col2), max(row1, row2), max(col1, col2)


def parse_parts(ref: str) -> list[tuple[int, int, int, int]]:
    """A ref as its PARTS: "B5,B7,B11" → three boxes, read in file order.

    Districts worth showing are rarely adjacent, and dragging one rectangle
    over them drags in the rows between. So a ref is a union of rectangles,
    and everything that reads cells walks the parts in order.

    Two normalisations, both so the union behaves like one column:

    - the parts are SORTED in reading order and exact duplicates dropped. The
      promise everywhere else is "a whole range is the file's order"; honouring
      the order the user happened to click would quietly break it for a union.
    - every part must be the same WIDTH. cells_in returns rows, and parts of
      different widths would return ragged ones — after which "one value per
      row" silently means something different per part.
    """
    text = str(ref or "").strip()
    if not text:
        raise ExcelParseError("Katak manzili bo'sh")
    raw_parts = [p.strip() for p in text.split(",")]
    if any(not p for p in raw_parts):
        raise ExcelParseError(f"Yaroqsiz katak manzili: {ref}")
    if len(raw_parts) > MAX_REF_PARTS:
        raise ExcelParseError(
            f"Juda ko'p katak tanlangan: {len(raw_parts)} ta, "
            f"ko'pi bilan {MAX_REF_PARTS} ta bo'lishi mumkin"
        )

    parts = [parse_ref(p) for p in raw_parts]
    widths = {c2 - c1 for _, c1, _, c2 in parts}
    if len(widths) > 1:
        raise ExcelParseError(
            "Tanlangan bo'laklarning ustunlari soni bir xil bo'lishi kerak"
        )

    seen: set[tuple[int, int, int, int]] = set()
    out: list[tuple[int, int, int, int]] = []
    for part in sorted(parts):
        if part in seen:
            continue
        seen.add(part)
        out.append(part)
    return out


def join_ref(parts: list[tuple[int, int, int, int]]) -> str:
    """The canonical text of a parsed ref — what gets stored."""
    return ",".join(
        a1(r1, c1) if (r1, c1) == (r2, c2) else f"{a1(r1, c1)}:{a1(r2, c2)}"
        for r1, c1, r2, c2 in parts
    )


def ref_size(ref: str) -> int:
    """How many VALUES a ref yields — every cell of every part.

    Not rows. "D3:O3" is one row and twelve values, and reading it as one was
    a real bug: a header row selected across columns came back as its first
    cell while the dashboard rendered completely around the eleven missing
    names. Height and value count coincide for the vertical ranges that
    dominate these reports, which is exactly why the difference went unnoticed.
    """
    return sum((r2 - r1 + 1) * (c2 - c1 + 1) for r1, c1, r2, c2 in parse_parts(ref))


def is_single_cell(ref: str) -> bool:
    parts = parse_parts(ref)
    if len(parts) != 1:
        return False
    r1, c1, r2, c2 = parts[0]
    return r1 == r2 and c1 == c2


def _value(cell_value: Any) -> Any:
    """Excel's value, JSON-safe.

    Mirrors data_reports.excel._cell_value so a number reads the same through either
    path: dates become ISO strings, blank and whitespace-only strings become
    None. A cell that looks empty in Excel must not become a selectable "" in
    the grid.
    """
    if cell_value is None:
        return None
    if isinstance(cell_value, datetime):
        # openpyxl hands back a datetime even for a date-only cell. Emitting
        # "2026-03-15T00:00:00" in a grid the admin checks against the file is
        # noise: midnight in a date cell means "no time", not midnight. The
        # number_format travels alongside, so the frontend still knows whether
        # to render it as a date or a timestamp.
        if (cell_value.hour, cell_value.minute, cell_value.second, cell_value.microsecond) == (0, 0, 0, 0):
            return cell_value.date().isoformat()
        return cell_value.isoformat()
    if isinstance(cell_value, date):
        return cell_value.isoformat()
    if isinstance(cell_value, str):
        stripped = cell_value.strip()
        return stripped or None
    if isinstance(cell_value, float) and cell_value != cell_value:  # NaN
        return None
    return cell_value


def _open(data: bytes):
    if data[:8] == _OLE2_MAGIC:
        raise ExcelParseError(
            "Fayl eski .xls formatida — Excelda «Farqli saqlash → .xlsx» qiling"
        )
    try:
        # read_only=False on purpose: merged-cell ranges are not exposed by the
        # read-only worksheet, and a merged title row rendered as N separate
        # cells is exactly the mismatch the admin's confirmation step exists to
        # catch. The cost is holding the sheet in memory, which the caps bound.
        return load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 — openpyxl raises a zoo of these
        raise ExcelParseError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc


def _read_sheet(ws) -> dict[str, Any]:
    n_rows = ws.max_row or 0
    n_cols = ws.max_column or 0
    rows = min(n_rows, MAX_ROWS)
    cols = min(n_cols, MAX_COLS)

    values: list[list[Any]] = []
    formats: dict[str, str] = {}
    for r in range(1, rows + 1):
        row_values: list[Any] = []
        for c in range(1, cols + 1):
            cell = ws.cell(row=r, column=c)
            row_values.append(_value(cell.value))
            fmt = cell.number_format
            # "General" is the default and covers the overwhelming majority of
            # cells; sending it for each one would double the payload to say
            # nothing. Only cells that actually carry a format are listed.
            if fmt and fmt != "General":
                formats[a1(r, c)] = fmt
        values.append(row_values)

    # Merges outside the cap would address cells the client never received.
    merges = [
        str(m) for m in ws.merged_cells.ranges
        if m.min_row <= rows and m.min_col <= cols
    ]

    return {
        "name": ws.title,
        # The TRUE size, so the UI can say what it is not showing rather than
        # presenting a truncated sheet as the whole file.
        "n_rows": n_rows,
        "n_cols": n_cols,
        "rows": rows,
        "cols": cols,
        "truncated": rows < n_rows or cols < n_cols,
        "values": values,
        "formats": formats,
        "merges": merges,
        "error": None,
    }


def _read_all(data: bytes) -> list[dict[str, Any]]:
    wb = _open(data)
    try:
        out: list[dict[str, Any]] = []
        # Hidden sheets hold helper calculations. They are not part of "the
        # table that is in the file" and the user cannot see them in Excel
        # either, so offering their cells as selectable would be a trap.
        for ws in wb.worksheets:
            if ws.sheet_state != "visible":
                continue
            try:
                out.append(_read_sheet(ws))
            except Exception as exc:  # noqa: BLE001
                # One broken sheet must not cost the whole file — the same rule
                # data_reports.excel follows, and for the same reason: a workbook is
                # usually broken in one place, not everywhere.
                out.append({
                    "name": ws.title, "n_rows": 0, "n_cols": 0,
                    "rows": 0, "cols": 0, "truncated": False,
                    "values": [], "formats": {}, "merges": [],
                    "error": f"Varaqni o'qib bo'lmadi: {exc}",
                })
        return out
    finally:
        wb.close()


def read_grid(data: bytes) -> dict[str, Any]:
    """The workbook as a grid of addressable cells.

    Returns {sheets: [...], sheet_names: [...], truncated: bool}. See the
    module docstring for why this exists next to data_reports.excel.parse_workbook.
    """
    sheets = _read_all(data)
    if sheets and all(s["error"] for s in sheets):
        # Every sheet failed — the file itself is likely damaged in a way
        # openpyxl rejects but the XML repair can fix. Worth one retry;
        # data_reports.excel does the same and it recovers real files.
        repaired = repair_xlsx(data)
        if repaired is not None:
            sheets = _read_all(repaired)

    return {
        "sheets": sheets,
        "sheet_names": [s["name"] for s in sheets],
        "truncated": any(s["truncated"] for s in sheets),
    }


def cells_in(sheet: dict[str, Any], ref: str) -> list[list[Any]]:
    """The values covered by `ref`, as rows.

    Several comma-separated parts are walked in order, so a union reads as one
    column. Out-of-range coordinates yield None rather than raising: a saved layout
    may address a cell that this month's file does not reach, and the caller
    (validate_spec, compute) decides what that means. Raising here would make
    a shorter file an error before anyone could explain it.
    """
    values = sheet.get("values") or []
    out: list[list[Any]] = []
    for r1, c1, r2, c2 in parse_parts(ref):
        for r in range(r1, r2 + 1):
            row = values[r - 1] if 0 < r <= len(values) else []
            out.append([row[c - 1] if 0 < c <= len(row) else None for c in range(c1, c2 + 1)])
    return out


def ref_values(sheet: dict[str, Any], ref: str) -> list[Any]:
    """Every cell of `ref`, flattened in READING ORDER.

    Left to right within a row, then the next row, parts in their own order.
    This is what "the whole range" means, and what a `list` column, a filter
    and a ranking's names all read — so a range selected across a header row
    yields its headers rather than only the first of them.
    """
    return [cell for row in cells_in(sheet, ref) for cell in row]


def ref_fits(sheet: dict[str, Any], ref: str) -> bool:
    """Whether every cell of `ref` was actually returned for this sheet."""
    rows = sheet.get("rows") or 0
    cols = sheet.get("cols") or 0
    return all(r2 <= rows and c2 <= cols for _, _, r2, c2 in parse_parts(ref))
