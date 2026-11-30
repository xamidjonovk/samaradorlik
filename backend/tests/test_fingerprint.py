"""Is this the right file?

The interesting cases are the ones where a WRONG file would sail through, and
the one where a RIGHT file must not be turned away.
"""
from __future__ import annotations

import io

from openpyxl import Workbook

from app.domains.dashboard_files.fingerprint import compare, row_counts, take


def _book(sheets: dict[str, tuple[list[str], list[list]]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for name, (headers, rows) in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(["Banner"])          # the banner row every report has
        ws.append([])                  # and the blank spacer
        ws.append(headers)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


DISTRICTS = [["Bekobod", 100, 87], ["Ohangaron", 200, 210]]
HEADERS = ["Hudud nomi", "Reja", "Amalda"]


def _template() -> dict:
    return take(_book({"Hisobot": (HEADERS, DISTRICTS)}))


def test_the_same_file_matches():
    assert compare(_template(), _template()) == []


def test_more_rows_still_matches():
    """THE case this must not break. Districts get added; a report that grew
    by two rows is the same report. Rejecting it would make the product refuse
    the very thing it exists to collect."""
    grown = take(_book({"Hisobot": (HEADERS, DISTRICTS + [["Chirchiq", 150, 120]])}))
    assert compare(_template(), grown) == []


def test_a_renamed_column_is_rejected_and_named():
    """"Noto'g'ri fayl" alone leaves the user guessing between a wrong file, a
    renamed sheet and an edited header — three problems, three fixes."""
    renamed = take(_book({"Hisobot": (["Hudud nomi", "Reja", "Bajarildi"], DISTRICTS)}))
    problems = compare(_template(), renamed)
    assert problems
    assert any("amalda" in p.lower() for p in problems)
    assert any("bajarildi" in p.lower() for p in problems)


def test_a_missing_sheet_is_rejected_and_named():
    other = take(_book({"Boshqa": (HEADERS, DISTRICTS)}))
    problems = compare(_template(), other)
    assert any("Hisobot" in p for p in problems)


def test_reordered_columns_are_rejected():
    """Same headers, different order. Every header still "matches", while the
    layout — which addresses cells by coordinate — now points every range at
    the wrong column."""
    swapped = take(_book({"Hisobot": (["Hudud nomi", "Amalda", "Reja"], DISTRICTS)}))
    problems = compare(_template(), swapped)
    assert any("tartibi" in p for p in problems)


def test_case_and_spacing_do_not_count_as_a_difference():
    """Forgiving in exactly the ways the parser already is, and unforgiving
    about anything else."""
    spaced = take(_book({"Hisobot": (["  hudud   nomi ", "REJA", "Amalda"], DISTRICTS)}))
    assert compare(_template(), spaced) == []


def test_row_counts_are_recorded_for_the_drift_check():
    """Recorded, never compared here — that is drift.py's business."""
    assert row_counts(_template()) == {"Hisobot": 2}
    grown = take(_book({"Hisobot": (HEADERS, DISTRICTS + [["Chirchiq", 150, 120]])}))
    assert row_counts(grown) == {"Hisobot": 3}


def test_an_empty_template_accepts_anything():
    """A fingerprint that was never taken cannot reject a file; the admin
    confirmation step is what produces one."""
    assert compare({}, _template()) == []
