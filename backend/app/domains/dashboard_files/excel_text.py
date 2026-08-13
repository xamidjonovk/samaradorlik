"""Whole workbook → CSV-ish text for the LLM.

`data_reports.parse_excel` deliberately reads ONE sheet (the largest) and caps
at MAX_ROWS, because it only needs enough structure to derive chart specs. This
feature wants the opposite: the model should see every user-visible sheet the
employee uploaded, so a claim can be grounded in any visible row. Hidden
helper/calculation sheets are deliberately excluded.

CSV rather than JSON: the same table costs roughly half the tokens without the
repeated key names, and the model reads it just as well when the header row is
right above the data.

The analysis API receives extracted text rather than the raw workbook, so text
extraction is what "sending the whole file" means here.
"""
from __future__ import annotations

import io
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook

from app.domains.data_reports.excel import repair_xlsx

#: Hard ceiling on extracted text: ~400k chars is roughly 100k tokens.
#: Past this the tail is dropped and the prompt says so, which is safer than a
#: silently half-read sheet.
MAX_SHEET_CHARS = 400_000


class WorkbookTextError(Exception):
    """Workbook could not be read — message is shown to the uploader."""


def _cell(value: Any) -> str:
    """One cell as CSV text. Dates go out ISO so the model never has to guess
    between day-first and month-first."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time().isoformat() == "00:00:00" else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ").strip()
    # Quote only when needed — every stray quote costs tokens.
    if "," in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


def workbook_to_text(data: bytes, *, max_chars: int = MAX_SHEET_CHARS) -> dict[str, Any]:
    """Return {text, sheet_names, total_rows, truncated}.

    Every visible, non-empty sheet is emitted in workbook order under a
    `### VARAQ:` heading. Hidden/veryHidden helper sheets are not user-facing
    data and never reach the AI prompt. Fully blank rows are skipped so
    trailing Excel padding does not eat the budget.
    """
    try:
        return _extract(data, max_chars)
    except WorkbookTextError:
        raise
    except Exception as exc:  # noqa: BLE001 — buzuq XML: bir marta tuzatib ko'ramiz
        repaired = repair_xlsx(data)
        if repaired is None:
            raise WorkbookTextError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc
        try:
            return _extract(repaired, max_chars)
        except WorkbookTextError:
            raise
        except Exception as retry_exc:  # noqa: BLE001
            raise WorkbookTextError(
                f"Excel faylni o'qib bo'lmadi: {retry_exc}"
            ) from retry_exc


def _extract(data: bytes, max_chars: int) -> dict[str, Any]:
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises a zoo of exceptions
        raise WorkbookTextError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc

    chunks: list[str] = []
    sheet_names: list[str] = []
    total_rows = 0
    used = 0
    truncated = False

    try:
        for sheet in wb.worksheets:
            if sheet.sheet_state != "visible":
                continue
            if truncated:
                break
            header = f"### VARAQ: {sheet.title}"
            sheet_lines: list[str] = []
            sheet_rows = 0

            for row in sheet.iter_rows(values_only=True):
                cells = [_cell(v) for v in row]
                if not any(cells):
                    continue
                # Trailing empties carry no information but do cost tokens.
                while cells and cells[-1] == "":
                    cells.pop()
                line = ",".join(cells)

                if used + len(line) + 1 > max_chars:
                    truncated = True
                    break
                sheet_lines.append(line)
                used += len(line) + 1
                sheet_rows += 1

            if sheet_lines:
                sheet_names.append(sheet.title)
                total_rows += sheet_rows
                chunks.append(f"{header}\n" + "\n".join(sheet_lines))
                used += len(header) + 1
    finally:
        wb.close()

    if not chunks:
        raise WorkbookTextError("Excel fayl bo'sh")

    return {
        "text": "\n\n".join(chunks),
        "sheet_names": sheet_names,
        "total_rows": total_rows,
        "truncated": truncated,
    }
