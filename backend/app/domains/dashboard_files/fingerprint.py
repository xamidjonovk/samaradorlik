"""Is this the right file?

Taken when the admin confirms the template, checked on every employee upload.

WHAT IS COMPARED, and why not more. Jamshid's call: sheet names and column
headers. NOT the row count — districts get added, and a report that grew by
two rows is still the same report. Rejecting it would make the product refuse
the very thing it exists to collect.

The row count is still RECORDED, because the layout addresses cells by
coordinate and a file that grew has moved them. That is the drift check's
business (see drift.py); it warns, it does not reject.

Headers come from the NORMALISED parse (app.domains.data_reports.excel.parse_workbook),
not from the grid. That parser already hunts for the header row past the
banner and the blank spacers, which is exactly the question being asked here —
"are these the same columns?" — and re-deriving it from raw coordinates would
be a second, subtly different answer to a question already answered well.

Comparison is forgiving in the ways the parser already is — whitespace and
case run through normalize_header — and unforgiving about anything else. A
header that changed meaning is a different report, whatever it looks like.
"""
from __future__ import annotations

from typing import Any

from app.domains.data_reports.excel import normalize_header, parse_workbook

FINGERPRINT_VERSION = 1


def _header(text: str) -> str:
    """Normalise a header for comparison only.

    normalize_header collapses whitespace and trims; case folding is added on
    top, HERE rather than in the shared parser. "REJA" and "Reja" are the same
    column and Excel users capitalise freely, but normalize_header is also
    what the parser uses to LOOK UP columns by name, and making that
    case-insensitive would change lookup behaviour across the product to fix a
    comparison question.
    """
    return normalize_header(text).casefold()


def take(data: bytes) -> dict[str, Any]:
    """Fingerprint a workbook. Stored on DashboardItem when the admin confirms."""
    parsed = parse_workbook(data)
    sheets = []
    for sheet in parsed.get("sheets") or []:
        sheets.append({
            "name": sheet.get("sheet_name") or "",
            "headers": [
                _header(str(column.get("name") or ""))
                for column in (sheet.get("columns") or [])
            ],
            # Recorded, never compared here. See the module docstring.
            "row_count": sheet.get("row_count") or 0,
        })
    return {"version": FINGERPRINT_VERSION, "sheets": sheets}


def _by_name(fp: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {sheet.get("name") or "": sheet for sheet in (fp.get("sheets") or [])}


def compare(template: dict[str, Any], uploaded: dict[str, Any]) -> list[str]:
    """Reasons the uploaded file is not the template's file. Empty means it is.

    Every message names the specific thing that differs. "Noto'g'ri fayl" on
    its own leaves the user to guess between a wrong file, a renamed sheet and
    an edited header — three problems with three different fixes.
    """
    problems: list[str] = []
    want = _by_name(template)
    got = _by_name(uploaded)

    if not want:
        return problems

    missing = [name for name in want if name not in got]
    if missing:
        problems.append(
            "Faylda quyidagi varaqlar yo'q: " + ", ".join(sorted(missing))
        )

    for name, want_sheet in want.items():
        got_sheet = got.get(name)
        if got_sheet is None:
            continue

        want_headers = list(want_sheet.get("headers") or [])
        got_headers = list(got_sheet.get("headers") or [])
        if want_headers == got_headers:
            continue

        want_set, got_set = set(want_headers), set(got_headers)
        gone = [h for h in want_headers if h not in got_set]
        extra = [h for h in got_headers if h not in want_set]

        if gone:
            problems.append(
                f'"{name}" varag\'ida ustun yo\'q: ' + ", ".join(gone)
            )
        if extra:
            problems.append(
                f'"{name}" varag\'ida ortiqcha ustun: ' + ", ".join(extra)
            )
        if not gone and not extra:
            # Same columns, different order. The layout addresses cells by
            # coordinate, so a reordered file points every range at the wrong
            # column while every header still "matches".
            problems.append(
                f'"{name}" varag\'ida ustunlar tartibi o\'zgargan: '
                f"kutilgan {', '.join(want_headers)}"
            )

    return problems


def row_counts(fp: dict[str, Any]) -> dict[str, int]:
    """{sheet name: data row count} — what the drift check compares."""
    return {
        sheet.get("name") or "": int(sheet.get("row_count") or 0)
        for sheet in (fp.get("sheets") or [])
    }
