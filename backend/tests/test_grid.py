"""The raw grid parser.

Pure in-memory: builds workbooks with openpyxl and reads them back, so these
run without a database or a stack.

What is worth pinning here is everything the NORMALISED parser deliberately
throws away. shared.excel hunts for the header row and drops the banner and
the blank spacers; this parser must keep them, because the admin confirms the
grid against the file by eye and the user picks cells out of it by address.
A blank row silently collapsed would shift every address below it.
"""
from __future__ import annotations

import io

import pytest
from openpyxl import Workbook

from app.domains.dashboard_files.grid import (
    a1, cells_in, is_single_cell, join_ref, parse_parts, parse_ref, read_grid,
    ref_fits, ref_size, ref_values, MAX_REF_PARTS, MAX_ROWS,
)
from app.domains.data_reports.excel import ExcelParseError


def _book(build) -> bytes:
    wb = Workbook()
    build(wb)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _report(wb):
    """A sheet shaped like a real hokimiyat report."""
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"] = "Toshkent viloyati bo'yicha hisobot"
    ws.merge_cells("A1:D1")
    # row 2 left blank on purpose
    ws["A3"], ws["B3"], ws["C3"], ws["D3"] = "Hudud nomi", "Reja", "Amalda", "Foiz"
    rows = [("Bekobod", 100, 87, 0.87), ("Ohangaron", 200, 210, 1.05),
            ("Chirchiq", 150, 120, 0.80), ("Jami", 450, 417, 0.927)]
    for i, (name, plan, fact, pct) in enumerate(rows, start=4):
        ws[f"A{i}"], ws[f"B{i}"], ws[f"C{i}"] = name, plan, fact
        ws[f"D{i}"] = pct
        ws[f"D{i}"].number_format = "0.0%"


# ---------------------------------------------------------------- addressing

def test_parse_ref_normalises_a_backwards_range():
    """A range dragged up-left arrives reversed; every caller would otherwise
    have to remember to sort it."""
    assert parse_ref("D12:B5") == (5, 2, 12, 4)
    assert parse_ref("B5:D12") == (5, 2, 12, 4)


def test_parse_ref_rejects_unbounded_references():
    """"B:B" would mean an unbounded read. The builder cannot produce one —
    selection is always a bounded drag — so it is a bug, not input."""
    for ref in ("B:B", "5:5"):
        with pytest.raises(ExcelParseError):
            parse_ref(ref)


def test_parse_ref_rejects_nonsense():
    with pytest.raises(ExcelParseError):
        parse_ref("not-a-ref")


def test_a1_and_single_cell():
    assert a1(7, 4) == "D7"
    assert is_single_cell("B5") is True
    assert is_single_cell("B5:B6") is False


# ------------------------------------------------------- the grid as written

def test_blank_rows_and_merges_survive():
    """The three things the normalised parser removes."""
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]

    assert sheet["values"][0][0] == "Toshkent viloyati bo'yicha hisobot"
    assert sheet["values"][1] == [None, None, None, None], "blank row 2 must stay"
    assert sheet["values"][2][0] == "Hudud nomi", "header must stay at row 3"
    assert sheet["merges"] == ["A1:D1"]


def test_addresses_are_true_addresses():
    """B4 is the first plan figure because the banner and the blank row are
    still above it. If either were dropped this would read 200."""
    sheet = read_grid(_book(_report))["sheets"][0]
    assert cells_in(sheet, "B4") == [[100]]
    assert cells_in(sheet, "B4:C6") == [[100, 87], [200, 210], [150, 120]]


def test_percent_cells_keep_their_stored_value():
    """0.927, not "92,7%". Formatting here would mean the number the user picks
    and the number compute() reads had passed through a lossy string."""
    sheet = read_grid(_book(_report))["sheets"][0]
    assert cells_in(sheet, "D7") == [[0.927]]
    assert sheet["formats"]["D7"] == "0.0%"


def test_general_format_is_not_sent():
    """Only cells that actually carry a format are listed — sending "General"
    for every cell would double the payload to say nothing."""
    sheet = read_grid(_book(_report))["sheets"][0]
    assert "B4" not in sheet["formats"]
    assert set(sheet["formats"]) == {"D4", "D5", "D6", "D7"}


def test_hidden_sheets_are_excluded():
    """Helper calculations. The user cannot see them in Excel either, so
    offering their cells as selectable targets would be a trap."""
    def build(wb):
        _report(wb)
        helper = wb.create_sheet("Xizmat")
        helper["A1"] = "ichki"
        helper.sheet_state = "hidden"

    grid = read_grid(_book(build))
    assert grid["sheet_names"] == ["Hisobot"]


def test_every_visible_sheet_is_returned():
    def build(wb):
        _report(wb)
        second = wb.create_sheet("2-varaq")
        second["A1"] = "Nom"
    grid = read_grid(_book(build))
    assert grid["sheet_names"] == ["Hisobot", "2-varaq"]


def test_blank_looking_cells_are_none_not_empty_string():
    """A cell holding only spaces looks empty in Excel and must not become a
    selectable "" in the grid."""
    def build(wb):
        ws = wb.active
        ws["A1"] = "   "
        ws["A2"] = "bor"
    sheet = read_grid(_book(build))["sheets"][0]
    assert sheet["values"][0][0] is None
    assert sheet["values"][1][0] == "bor"


def test_dates_become_iso_strings_without_a_meaningless_midnight():
    """openpyxl returns a datetime even for a date-only cell. A trailing
    T00:00:00 in a grid the admin checks against the file is noise; a real
    timestamp keeps its time."""
    from datetime import date, datetime

    def build(wb):
        ws = wb.active
        ws["A1"] = date(2026, 3, 15)
        ws["A2"] = datetime(2026, 3, 15, 14, 30)

    sheet = read_grid(_book(build))["sheets"][0]
    assert sheet["values"][0][0] == "2026-03-15"
    assert sheet["values"][1][0] == "2026-03-15T14:30:00"


# ------------------------------------------------------------------- bounds

def test_out_of_range_yields_none_rather_than_raising():
    """A saved layout may address a cell this month's file does not reach.
    The caller decides what that means; raising here would make a shorter file
    an error before anyone could explain it."""
    sheet = read_grid(_book(_report))["sheets"][0]
    assert cells_in(sheet, "Z99") == [[None]]
    assert ref_fits(sheet, "B4:C6") is True
    assert ref_fits(sheet, "B4:C99") is False


def test_oversized_sheet_is_capped_and_says_so():
    """The cap bounds what a pathological file can ship to a browser that has
    to render every cell as a selectable target. n_rows still reports the
    truth, so the UI can say what it is not showing."""
    def build(wb):
        ws = wb.active
        for r in range(1, MAX_ROWS + 51):
            ws.cell(row=r, column=1, value=r)

    sheet = read_grid(_book(build))["sheets"][0]
    assert sheet["n_rows"] == MAX_ROWS + 50
    assert sheet["rows"] == MAX_ROWS
    assert sheet["truncated"] is True
    assert len(sheet["values"]) == MAX_ROWS


def test_old_xls_is_rejected_with_a_readable_message():
    with pytest.raises(ExcelParseError) as err:
        read_grid(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"rest")
    assert ".xls" in str(err.value)


# ------------------------------------------------------- refs with parts

def test_a_union_reads_its_parts_in_file_order():
    """Districts worth showing are rarely adjacent. Dragging one rectangle
    over B5, B7 and B11 drags in B6 and B8-B10 as well, which is the whole
    reason a ref may be a union."""
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]
    assert cells_in(sheet, "A4,A6") == [["Bekobod"], ["Chirchiq"]]
    assert ref_size("A4,A6") == 2


def test_the_parts_are_sorted_and_deduplicated():
    """Everywhere else a whole range promises the FILE's order; honouring the
    order the user happened to click would quietly break that for a union."""
    assert join_ref(parse_parts("B11,B5,B7,B5")) == "B5,B7,B11"


def test_parts_of_different_widths_are_refused():
    """cells_in returns rows. Ragged ones would make "one value per row" mean
    something different per part, with nothing on screen to show for it."""
    with pytest.raises(ExcelParseError):
        parse_parts("B4,C4:D4")


def test_too_many_parts_are_refused():
    with pytest.raises(ExcelParseError):
        parse_parts(",".join(f"B{i}" for i in range(1, MAX_REF_PARTS + 2)))


def test_a_union_is_never_a_single_cell():
    """Two cells have a minimum and a mean; `cell` would drop one of them."""
    assert is_single_cell("B4") is True
    assert is_single_cell("B4,B6") is False


def test_a_union_fits_only_when_every_part_does():
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]
    assert ref_fits(sheet, "A4,A6") is True
    assert ref_fits(sheet, "A4,A600") is False


def test_a_blank_part_is_refused_rather_than_skipped():
    with pytest.raises(ExcelParseError):
        parse_parts("B4,,B6")


def test_a_horizontal_range_yields_every_cell_not_just_the_first():
    """THE BUG THIS EXISTS FOR. A header row selected across B3:D3 is one row
    and three values. Reading it as one came back as "Reja" alone while the
    dashboard rendered completely with two names missing — and one value is a
    perfectly valid answer, so nothing raised."""
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]
    assert ref_values(sheet, "B3:D3") == ["Reja", "Amalda", "Foiz"]
    assert ref_size("B3:D3") == 3


def test_a_vertical_range_is_unchanged():
    """The case that dominates these reports, and the reason the difference
    went unnoticed: here rows and values are the same number."""
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]
    assert ref_values(sheet, "A4:A6") == ["Bekobod", "Ohangaron", "Chirchiq"]
    assert ref_size("A4:A6") == 3


def test_a_block_reads_left_to_right_then_down():
    grid = read_grid(_book(_report))
    sheet = grid["sheets"][0]
    assert ref_values(sheet, "A4:B5") == ["Bekobod", 100, "Ohangaron", 200]
    assert ref_size("A4:B5") == 4
