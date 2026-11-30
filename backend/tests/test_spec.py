"""Spec validation: what it accepts, and what it refuses to guess about.

The refusals carry the weight here. A block that silently resolves to the
wrong cells renders perfectly and lies; a block that is dropped with a reason
is visibly missing and explains itself. Every test below is a case where
guessing would have produced a plausible dashboard.
"""
from __future__ import annotations

import io

from openpyxl import Workbook

from app.domains.dashboard_files.grid import read_grid
from app.domains.dashboard_files.spec import validate_slot, validate_source, validate_spec


def _grid() -> dict:
    """Rows 1-2 are a banner and a blank; the header is row 3; data is 4-7,
    with row 7 being the «Jami» total."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"] = "Toshkent viloyati"
    ws.merge_cells("A1:D1")
    ws["A3"], ws["B3"], ws["C3"], ws["D3"] = "Hudud nomi", "Reja", "Amalda", "Foiz"
    for i, (name, plan, fact, pct) in enumerate(
        [("Bekobod", 100, 87, 0.87), ("Ohangaron", 200, 210, 1.05),
         ("Chirchiq", 150, 120, 0.80), ("Jami", 450, 417, 0.927)], start=4):
        ws[f"A{i}"], ws[f"B{i}"], ws[f"C{i}"], ws[f"D{i}"] = name, plan, fact, pct
    ws2 = wb.create_sheet("2-varaq")
    ws2["A1"] = "Nom"
    buf = io.BytesIO()
    wb.save(buf)
    return read_grid(buf.getvalue())


def _src(ref="B4:B6", action="min", **kw):
    return {"sheet": "Hisobot", "ref": ref, "action": action, **kw}


def _slot(ref="B4:B6", action="min", label="Eng past reja"):
    return {"label": {"mode": "text", "text": label}, "value": _src(ref, action), "color": "#4F6BED"}


def _col(label, ref, action="list", **kw):
    return {"label": label, "source": _src(ref, action, **kw), "color": "#4F6BED"}


def _table(*columns, direction="best", title="Tumanlar"):
    return {"title": title, "direction": direction, "columns": list(columns)}


# --------------------------------------------------------------- sources

def test_a_valid_range_source_passes():
    source, reject = validate_source(_src(), _grid(), allow=('cell','min','max','avg'), what="x")
    assert reject is None
    assert source == {"sheet": "Hisobot", "ref": "B4:B6", "action": "min"}


def test_a_missing_sheet_is_named_along_with_the_ones_that_exist():
    """The LLM-era resolver fell back to the largest sheet, which is how
    'take sheet 3' quietly read sheet 1 and still looked full."""
    source, reject = validate_source(
        _src() | {"sheet": "Yo'q varaq"}, _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "Yo'q varaq" in reject and "Hisobot" in reject and "2-varaq" in reject


def test_a_ref_past_the_end_of_the_sheet_is_refused():
    source, reject = validate_source(
        _src(ref="B4:B99"), _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "chegarasidan tashqarida" in reject


def test_cell_action_on_a_range_is_refused():
    source, reject = validate_source(
        _src(ref="B4:B6", action="cell"), _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "bitta katak emas" in reject


def test_an_aggregate_on_a_single_cell_is_refused():
    """One cell has no minimum distinct from itself. Treating it as `cell`
    would hide a mis-click behind a correct-looking number."""
    source, reject = validate_source(
        _src(ref="B4", action="min"), _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "bitta katak" in reject


def test_a_range_with_no_numbers_is_refused():
    source, reject = validate_source(
        _src(ref="A4:A6", action="avg"), _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "raqam yo'q" in reject


def test_a_ranking_is_refused_where_it_cannot_render():
    """THE rule the six element types exist to express: a ranking is a list
    and a slot holds one number."""
    source, reject = validate_source(
        _src(action="top", limit=3), _grid(), allow=('cell','min','max','avg'), what="x")
    assert source is None
    assert "Eng yaxshi/past" in reject


def test_a_ranking_without_a_count_is_refused():
    source, reject = validate_source(
        _src(action="top"), _grid(), allow=('top','bottom'), what="x")
    assert source is None
    assert "nechta" in reject


def test_a_ranking_count_outside_the_range_is_refused():
    source, reject = validate_source(
        _src(action="top", limit=99), _grid(), allow=('top','bottom'), what="x")
    assert source is None


# ----------------------------------------------------------------- slots

def test_a_slot_needs_both_a_label_and_a_datum():
    grid = _grid()
    slot, reject = validate_slot(
        {"value": _src(), "label": {"mode": "text", "text": ""}}, grid, what="x")
    assert slot is None and "nom kiritilmagan" in reject


def test_a_label_may_be_read_from_a_cell():
    grid = _grid()
    slot, reject = validate_slot({
        "label": {"mode": "ref", "source": _src(ref="B3", action="cell")},
        "value": _src(),
    }, grid, what="x")
    assert reject is None
    assert slot["label"] == {"mode": "ref", "source": {"sheet": "Hisobot", "ref": "B3", "action": "cell"}}


def test_a_label_read_from_a_range_is_refused():
    """A heading is one cell. A range would be several headings pretending to
    be one, so `cell` is the only action the label position accepts."""
    grid = _grid()
    slot, reject = validate_slot({
        "label": {"mode": "ref", "source": _src(ref="B4:B6", action="min")},
        "value": _src(),
    }, grid, what="x")
    assert slot is None
    assert "ishlatilmaydi" in reject


# -------------------------------------------------------------- elements

def test_a_three_by_two_banner_keeps_all_six_slots():
    grid = _grid()
    spec, rejects = validate_spec({"banners": [{
        "title": "Mart", "cols": 3, "rows": 2,
        "slots": [_slot() for _ in range(6)],
    }]}, grid)
    assert rejects == []
    assert len(spec["banners"]) == 1
    assert len(spec["banners"][0]["slots"]) == 6


def test_a_banner_whose_slot_count_disagrees_with_its_size_is_dropped():
    grid = _grid()
    spec, rejects = validate_spec({"banners": [{
        "cols": 3, "rows": 2, "slots": [_slot() for _ in range(5)],
    }]}, grid)
    assert spec["banners"] == []
    assert "6 ta maydon kerak" in rejects[0]


def test_one_broken_slot_drops_the_whole_banner():
    """A banner with a hole reads as a figure that happens to be missing,
    not as a definition nobody finished."""
    grid = _grid()
    bad = _slot(ref="B4:B99")
    spec, rejects = validate_spec({"banners": [{
        "cols": 2, "rows": 1, "slots": [_slot(), bad],
    }]}, grid)
    assert spec["banners"] == []
    assert "2-maydon" in rejects[0]


def test_a_banner_carries_its_mini_table():
    grid = _grid()
    spec, _ = validate_spec({"banners": [{
        "cols": 1, "rows": 1, "slots": [_slot()],
        "mini_table": _table(_col("Hudud", "A4:A6"), _col("Reja", "B4:B6")),
    }]}, grid)
    assert len(spec["banners"][0]["mini_table"]["columns"]) == 2


# ---------------------------------------------------------------- tables

def test_a_table_is_a_list_of_named_columns():
    grid = _grid()
    spec, rejects = validate_spec(
        {"tables": [_table(_col("Hudud", "A4:A6"), _col("Reja", "B4:B6", "avg"))]}, grid)
    assert rejects == []
    table = spec["tables"][0]
    assert [c["label"] for c in table["columns"]] == ["Hudud", "Reja"]
    assert table["columns"][1]["source"]["action"] == "avg"


def test_an_unnamed_column_is_refused():
    """A heading is the user's words, and a table column has exactly one."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(_col("", "A4:A6"))]}, grid)
    assert spec["tables"] == []
    assert "nom kiritilmagan" in rejects[0]


def test_two_ranking_columns_are_refused():
    """Each ranking demands its own row order, so a table holding both would
    have to pick one — and the other column's figures would sit on rows they
    do not belong to, reading perfectly."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        _col("Reja", "B4:B6", "top", limit=2),
        _col("Amalda", "C4:C6", "bottom", limit=2),
    )]}, grid)
    assert spec["tables"] == []
    assert "bitta qator tanlovchi ustun" in rejects[0]


def test_a_ranking_forces_every_range_column_to_the_same_height():
    """The rows are paired by position inside each range. A4:A6 next to a
    ranking over B4:B7 would pair position 1 of one with position 1 of the
    other while they sit on different lines of the sheet."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        _col("Hudud", "A4:A6"),
        _col("Reja", "B4:B7", "top", limit=2),
    )]}, grid)
    assert spec["tables"] == []
    assert "teng bo'lishi kerak" in rejects[0]


def test_a_ranking_and_an_aggregate_column_may_differ_in_height():
    """An aggregate reads its whole range and returns one row; it is never
    paired position by position, so nothing can drift out of line."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        _col("Hudud", "A4:A6"),
        _col("Reja", "B4:B6", "top", limit=2),
        _col("O'rtacha", "C4:C7", "avg"),
    )]}, grid)
    assert rejects == []
    assert len(spec["tables"][0]["columns"]) == 3


def test_an_old_slot_grid_table_is_dropped_by_name():
    """v2 tables were a cols x rows slot grid, each slot with its own range.
    There is no faithful conversion to one range per column, so it is refused
    out loud rather than reshaped into something the user never drew."""
    grid = _grid()
    spec, rejects = validate_spec(
        {"tables": [{"cols": 2, "rows": 1, "slots": [_slot(), _slot()]}]}, grid)
    assert spec["tables"] == []
    assert "qaytadan tuzing" in rejects[0]


def test_a_unit_is_typed_trimmed_and_capped():
    """A unit is the user's word, like a label — never read from the file. It
    is a caption on a card, so it is normalised rather than passed through."""
    grid = _grid()
    slot, reject = validate_slot(
        dict(_slot(), unit="  mlrd   so'm  "), grid, what="x")
    assert reject is None
    assert slot["unit"] == "mlrd so'm"

    slot, _ = validate_slot(dict(_slot(), unit="x" * 100), grid, what="x")
    assert len(slot["unit"]) == 24


def test_a_slot_without_a_unit_gets_an_empty_one():
    grid = _grid()
    slot, reject = validate_slot(_slot(), grid, what="x")
    assert reject is None and slot["unit"] == ""


def test_a_table_column_keeps_its_unit():
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        _col("Hudud", "A4:A6"),
        dict(_col("Reja", "B4:B6"), unit="%"),
    )]}, grid)
    assert rejects == []
    assert [c["unit"] for c in spec["tables"][0]["columns"]] == ["", "%"]


def test_a_ticket_holds_exactly_one_slot():
    grid = _grid()
    spec, rejects = validate_spec({"kpis": [{"title": "Reja", "slot": _slot()}]}, grid)
    assert rejects == []
    assert spec["kpis"][0]["slot"]["value"]["ref"] == "B4:B6"


def test_a_ranking_element_pairs_names_with_values():
    grid = _grid()
    spec, rejects = validate_spec({"highlights": [{
        "title": "Eng past uchtalik",
        "names": _src(ref="A4:A6", action="list"),
        "values": _src(ref="B4:B6", action="bottom", limit=3),
    }]}, grid)
    assert rejects == []
    h = spec["highlights"][0]
    assert h["direction"] == "worst" and h["limit"] == 3


def test_a_ranking_unit_is_typed_trimmed_and_capped():
    grid = _grid()
    spec, rejects = validate_spec({"highlights": [{
        "title": "x", "unit": "  mlrd   so'm  ",
        "names": _src(ref="A4:A6", action="list"),
        "values": _src(ref="B4:B6", action="bottom", limit=3),
    }]}, grid)
    assert rejects == []
    assert spec["highlights"][0]["unit"] == "mlrd so'm"


def test_mismatched_name_and_value_ranges_are_refused():
    """They are zipped row by row. A mismatch pairs the wrong district with
    the wrong figure — and the result reads perfectly."""
    grid = _grid()
    spec, rejects = validate_spec({"highlights": [{
        "names": _src(ref="A4:A6", action="list"),
        "values": _src(ref="B4:B7", action="bottom", limit=3),
    }]}, grid)
    assert spec["highlights"] == []
    assert "mos kelmaydi" in rejects[0]


def test_a_ranking_needs_a_ranking_action():
    """min returns one number; the element renders a list."""
    grid = _grid()
    spec, rejects = validate_spec({"highlights": [{
        "names": _src(ref="A4:A6", action="list"),
        "values": _src(ref="B4:B6", action="min"),
    }]}, grid)
    assert spec["highlights"] == []
    assert "ishlatilmaydi" in rejects[0] or "reyting amalini" in rejects[0]


def test_an_unreadable_file_yields_an_empty_spec_not_an_error():
    spec, rejects = validate_spec({"banners": [{}]}, {"sheets": [], "sheet_names": []})
    assert spec["banners"] == [] and rejects == []


def test_the_list_action_exists_because_labels_are_neither_cell_nor_aggregate():
    """A ranking's name range is a COLUMN OF LABELS, read as is. It is not a
    single cell and not an aggregate, and it is kept out of the slot actions
    so a column of labels can never land where one value belongs."""
    grid = _grid()

    source, reject = validate_source(
        _src(ref="A4:A6", action="list"), grid, allow=("list",), what="x")
    assert reject is None and source["action"] == "list"

    # ...and it is refused in a slot, where it would have to collapse into one.
    slot, reject = validate_slot(
        {"label": {"mode": "text", "text": "x"}, "value": _src(ref="A4:A6", action="list")},
        grid, what="x")
    assert slot is None and "ishlatilmaydi" in reject


# ---------------------------------------------------------------- filter

def test_a_filter_column_needs_a_condition_and_a_value():
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        dict(_col("Reja", "B4:B6", "filter"), source=_src("B4:B6", "filter")),
    )]}, grid)
    assert spec["tables"] == []
    assert "filtr shartini tanlang" in rejects[0]

    spec, rejects = validate_spec({"tables": [_table(
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "gt"}},
    )]}, grid)
    assert spec["tables"] == []
    assert "filtr qiymatini kiriting" in rejects[0]


def test_greater_than_refuses_a_non_numeric_operand():
    """"> Chilonzor" has no meaning, and comparing it as text would answer
    something nobody asked."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "gt", "operand": "Chilonzor"}},
    )]}, grid)
    assert spec["tables"] == []
    assert "raqam emas" in rejects[0]


def test_equals_accepts_text_because_a_district_is_a_word():
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        {"label": "Hudud", "color": "",
         "source": _src("A4:A6", "filter") | {"op": "eq", "operand": "Chirchiq"}},
    )]}, grid)
    assert rejects == []
    assert spec["tables"][0]["columns"][0]["source"]["operand"] == "Chirchiq"


def test_a_filter_and_a_ranking_in_one_table_are_refused():
    """Each demands its own set of surviving rows. Whichever lost would have
    its figures sitting on lines they do not belong to, reading perfectly."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "gt", "operand": "50"}},
        _col("Amalda", "C4:C6", "top", limit=2),
    )]}, grid)
    assert spec["tables"] == []
    assert "bitta qator tanlovchi ustun" in rejects[0]


def test_a_filter_cannot_land_in_a_banner_slot():
    """A slot holds one number; a filter returns a list of rows."""
    grid = _grid()
    source, reject = validate_source(
        _src("B4:B6", "filter") | {"op": "gt", "operand": "50"},
        grid, allow=('cell', 'min', 'max', 'avg'), what="x")
    assert source is None
    assert "bitta qiymat kiradi" in reject


# ------------------------------------------------- refs made of parts

def test_a_union_ref_is_accepted_and_canonicalised():
    grid = _grid()
    source, reject = validate_source(
        _src("B6,B4", "list"), grid, allow=('list',), what="x")
    assert reject is None
    assert source["ref"] == "B4,B6"


def test_a_union_counts_every_part_when_heights_are_paired():
    """The ranking pairs by position, so what must match is the number of
    VALUES each ref yields — not the span of its bounding box, and not its
    row count either."""
    grid = _grid()
    spec, rejects = validate_spec({"tables": [_table(
        _col("Hudud", "A4,A6"),
        _col("Reja", "B4,B6", "top", limit=2),
    )]}, grid)
    assert rejects == []
    assert len(spec["tables"][0]["columns"]) == 2

    spec, rejects = validate_spec({"tables": [_table(
        _col("Hudud", "A4,A5,A6"),
        _col("Reja", "B4,B6", "top", limit=2),
    )]}, grid)
    assert spec["tables"] == []
    assert "3 ta qiymat" in rejects[0] and "2 tasidan" in rejects[0]


def test_a_horizontal_names_range_is_measured_in_values_not_rows():
    """Jamshid's screen: names across D3:O3 (one row, twelve values) beside
    five figures. Counting the names as one row let the pair through, and the
    table rendered with eleven names missing."""
    grid = _grid()
    spec, rejects = validate_spec({"highlights": [{
        "names": _src(ref="B3:D3", action="list"),
        "values": _src(ref="B4:B6", action="bottom", limit=3),
    }]}, grid)
    assert rejects == []
    assert spec["highlights"][0]["limit"] == 3

    spec, rejects = validate_spec({"highlights": [{
        "names": _src(ref="B3:C3", action="list"),
        "values": _src(ref="B4:B6", action="bottom", limit=3),
    }]}, grid)
    assert spec["highlights"] == []
    assert "mos kelmaydi" in rejects[0]
