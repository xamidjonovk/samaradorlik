"""compute(): spec + grid → the dashboard.

This is the code that decides whether the figures on screen are true, so the
tests are written around the ways a wrong number could reach a user looking
perfectly ordinary.
"""
from __future__ import annotations

import io

from openpyxl import Workbook

from app.domains.dashboard_files.compute import compute, resolve
from app.domains.dashboard_files.grid import read_grid


def _grid() -> dict:
    """Banner at row 1, blank row 2, header row 3, data rows 4-6, «Jami» at 7."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"] = "Toshkent viloyati"
    ws["A3"], ws["B3"], ws["C3"] = "Hudud nomi", "Reja", "Amalda"
    for i, (name, plan, fact) in enumerate(
        [("Bekobod", 100, 87), ("Ohangaron", 200, 210), ("Chirchiq", 150, 120),
         ("Jami", 450, 417)], start=4):
        ws[f"A{i}"], ws[f"B{i}"], ws[f"C{i}"] = name, plan, fact
    buf = io.BytesIO()
    wb.save(buf)
    return read_grid(buf.getvalue())


def _src(ref, action, **kw):
    return {"sheet": "Hisobot", "ref": ref, "action": action, **kw}


def _slot(ref="B4:B6", action="min", label="Eng past"):
    return {"label": {"mode": "text", "text": label}, "value": _src(ref, action)}


def _col(label, ref, action="list", **kw):
    """One table column: a typed heading, one range and one action."""
    return {"label": label, "source": _src(ref, action, **kw), "color": ""}


def _table_spec(*columns, direction="best", title="Tumanlar"):
    return {"title": title, "direction": direction, "columns": list(columns)}


# ------------------------------------------------------------- the actions

def test_cell_reads_one_cell():
    assert resolve(_grid(), _src("B4", "cell")) == 100


def test_min_max_avg_over_a_range():
    grid = _grid()
    assert resolve(grid, _src("B4:B6", "min")) == 100
    assert resolve(grid, _src("B4:B6", "max")) == 200
    assert resolve(grid, _src("B4:B6", "avg")) == 150


def test_the_user_selected_range_decides_what_counts():
    """B4:B6 is the three districts; B4:B7 pulls the «Jami» total in and the
    average nearly doubles. compute does NOT silently drop a total row — the
    user chose the range, and quietly ignoring part of a deliberate selection
    would be its own kind of lie. The editor warns; the maths obeys."""
    grid = _grid()
    assert resolve(grid, _src("B4:B6", "avg")) == 150
    assert resolve(grid, _src("B4:B7", "avg")) == 225


def test_text_cells_are_skipped_not_counted_as_zero():
    """A text cell coerced to 0 drags an average down with nothing on screen
    to show for it."""
    grid = _grid()
    # A4:B6 covers district names AND plan figures.
    assert resolve(grid, _src("A4:B6", "avg")) == 150, "names must not count as zeroes"
    assert resolve(grid, _src("A4:B6", "min")) == 100


def test_a_range_with_no_numbers_yields_none_not_zero():
    assert resolve(_grid(), _src("A4:A6", "avg")) is None


def test_list_reads_one_value_per_row():
    assert resolve(_grid(), _src("A4:A6", "list")) == ["Bekobod", "Ohangaron", "Chirchiq"]


# -------------------------------------------------------------- the banner

def test_a_banner_becomes_columns_values_and_row_count():
    """The mapping the renderer already understands: BannerBlock splits
    `columns` into `row_count` rows and reads values[column.key]."""
    grid = _grid()
    spec = {"banners": [{
        "title": "Mart", "cols": 3, "rows": 2,
        "slots": [
            _slot("B4:B6", "min", "Eng past reja"),
            _slot("B4:B6", "max", "Eng yuqori reja"),
            _slot("B4:B6", "avg", "O'rtacha reja"),
            _slot("C4:C6", "min", "Eng past amalda"),
            _slot("C4:C6", "max", "Eng yuqori amalda"),
            _slot("C4:C6", "avg", "O'rtacha amalda"),
        ],
    }]}
    banner = compute(spec, grid)["banners"][0]

    assert banner["row_count"] == 2
    assert [c["label"] for c in banner["columns"]][:2] == ["Eng past reja", "Eng yuqori reja"]
    assert banner["values"]["s0"] == 100
    assert banner["values"]["s2"] == 150
    assert banner["values"]["s4"] == 210


def test_one_unreadable_slot_drops_the_whole_banner():
    """A banner with a hole reads as a figure that happens to be missing, not
    as a definition nobody finished."""
    grid = _grid()
    spec = {"banners": [{"cols": 2, "rows": 1, "slots": [
        _slot("B4:B6", "min"),
        _slot("A4:A6", "avg"),  # no numbers there
    ]}]}
    assert compute(spec, grid)["banners"] == []


def test_a_label_can_come_from_a_cell():
    grid = _grid()
    spec = {"banners": [{"cols": 1, "rows": 1, "slots": [{
        "label": {"mode": "ref", "source": _src("B3", "cell")},
        "value": _src("B4:B6", "max"),
    }]}]}
    banner = compute(spec, grid)["banners"][0]
    assert banner["columns"][0]["label"] == "Reja"


def test_a_banner_carries_its_mini_table():
    grid = _grid()
    spec = {"banners": [{
        "cols": 1, "rows": 1, "slots": [_slot()],
        "mini_table": _table_spec(_col("Hudud", "A4:A6"), _col("Reja", "B4:B6")),
    }]}
    mini = compute(spec, grid)["banners"][0]["mini_table"]
    assert [c["label"] for c in mini["columns"]] == ["Hudud", "Reja"]
    assert len(mini["rows"]) == 3


# ------------------------------------------------------- the table layout

def test_the_action_decides_how_many_rows_a_column_produces():
    """The user names the columns; nobody is asked for a row count, because
    the action already answers it. A whole range is as many rows as were
    dragged, an average is one."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),                      # 3 qator
        _col("Reja", "B4:B6"),                       # 3 qator
    )]}
    table = compute(spec, grid)["tables"][0]
    assert len(table["rows"]) == 3
    assert [r["name"] for r in table["rows"]] == ["Bekobod", "Ohangaron", "Chirchiq"]
    assert [r["values"]["c1"] for r in table["rows"]] == [100, 200, 150]


def test_an_aggregate_column_is_exactly_one_row():
    grid = _grid()
    spec = {"tables": [_table_spec(_col("O'rtacha", "B4:B6", "avg"))]}
    table = compute(spec, grid)["tables"][0]
    assert len(table["rows"]) == 1


def test_a_ranking_column_is_exactly_n_rows():
    grid = _grid()
    spec = {"tables": [_table_spec(_col("Eng yuqori", "B4:B6", "top", limit=2))]}
    table = compute(spec, grid)["tables"][0]
    assert len(table["rows"]) == 2


def test_a_ranking_column_decides_the_order_of_every_other_column():
    """THE PROPERTY THIS WHOLE SHAPE EXISTS FOR.

    B4:B6 is 100, 200, 150 — so the top two are Ohangaron (200) and Chirchiq
    (150), in that order. The name column is read at the ranking's positions,
    NOT in file order: pairing row 1 of one range with row 1 of the other
    would put Bekobod next to 200 and read perfectly."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),
        _col("Reja", "B4:B6", "top", limit=2),
    )]}
    table = compute(spec, grid)["tables"][0]

    assert [r["name"] for r in table["rows"]] == ["Ohangaron", "Chirchiq"]
    assert [r["values"]["c1"] for r in table["rows"]] == [200, 150]


def test_a_bottom_ranking_orders_from_the_smallest():
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),
        _col("Reja", "B4:B6", "bottom", limit=3),
    )]}
    table = compute(spec, grid)["tables"][0]
    assert [r["name"] for r in table["rows"]] == ["Bekobod", "Chirchiq", "Ohangaron"]


def test_columns_of_different_lengths_leave_blanks_rather_than_repeating():
    """Jamshid's rule: the table is as long as its longest column and the
    short ones simply stop. A repeated value would be a figure the file never
    gave, and a truncated table would drop districts silently."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),            # 3 qator
        _col("O'rtacha", "B4:B6", "avg"),  # 1 qator
    )]}
    table = compute(spec, grid)["tables"][0]

    assert len(table["rows"]) == 3
    assert table["rows"][0]["values"]["c1"] == 150
    assert "c1" not in table["rows"][1]["values"]
    assert "c1" not in table["rows"][2]["values"]


def test_the_first_column_holds_names_and_is_not_coerced_to_a_number():
    """ReportTable documents columns[0] as the names column. A district is a
    word; coercing it would blank the column."""
    grid = _grid()
    spec = {"tables": [_table_spec(_col("Hudud", "A4:A6"), _col("Reja", "B4:B6"))]}
    table = compute(spec, grid)["tables"][0]
    assert table["columns"][0]["numeric"] is False
    assert table["columns"][1]["numeric"] is True
    assert table["rows"][0]["values"]["c0"] == "Bekobod"


def test_a_column_of_words_is_not_declared_numeric():
    """Asked of the DATA, not the position: a text column formatted as a
    number comes out blank on screen."""
    grid = _grid()
    spec = {"tables": [_table_spec(_col("Reja", "B4:B6"), _col("Hudud", "A4:A6"))]}
    table = compute(spec, grid)["tables"][0]
    assert table["columns"][1]["numeric"] is False
    assert table["rows"][0]["values"]["c1"] == "Bekobod"


def test_a_table_no_column_of_which_can_be_read_is_dropped():
    grid = _grid()
    spec = {"tables": [_table_spec(_col("Yo'q", "A4:A6"))]}
    spec["tables"][0]["columns"][0]["source"]["sheet"] = "Yo'q varaq"
    assert compute(spec, grid)["tables"] == []


def test_a_filter_column_keeps_only_the_rows_that_pass():
    """B4:B6 is 100, 200, 150. Greater than 120 keeps two of them, in FILE
    order — a filter selects, it does not sort."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "gt", "operand": "120"}},
    )]}
    table = compute(spec, grid)["tables"][0]
    assert [r["name"] for r in table["rows"]] == ["Ohangaron", "Chirchiq"]
    assert [r["values"]["c1"] for r in table["rows"]] == [200, 150]


def test_a_filter_decides_the_rows_of_every_other_column():
    """THE SAME PROPERTY A RANKING HAS. Reading the name column in file order
    would put Bekobod next to 200 and the table would look perfect."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "lt", "operand": "160"}},
    )]}
    table = compute(spec, grid)["tables"][0]
    assert [r["name"] for r in table["rows"]] == ["Bekobod", "Chirchiq"]
    assert [r["values"]["c1"] for r in table["rows"]] == [100, 150]


def test_equals_matches_text_as_text_and_numbers_as_numbers():
    grid = _grid()
    spec = {"tables": [_table_spec(
        {"label": "Hudud", "color": "",
         "source": _src("A4:A6", "filter") | {"op": "eq", "operand": " chirchiq "}},
    )]}
    assert compute(spec, grid)["tables"][0]["rows"][0]["name"] == "Chirchiq"

    spec = {"tables": [_table_spec(
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "eq", "operand": "200"}},
    )]}
    rows = compute(spec, grid)["tables"][0]["rows"]
    assert len(rows) == 1 and rows[0]["values"]["c0"] == "200"


def test_a_filter_that_matches_nothing_drops_the_table():
    """Not a table with no rows — that reads as "the file had nothing", which
    is a different claim from "nothing passed the test"."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        {"label": "Reja", "color": "",
         "source": _src("B4:B6", "filter") | {"op": "gt", "operand": "9999"}},
    )]}
    assert compute(spec, grid)["tables"] == []


def test_a_text_cell_never_passes_a_greater_than():
    """Same rule as the aggregates: never coerced to zero, which would quietly
    pass or fail the test with nothing on screen to show for it."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        {"label": "Hudud", "color": "",
         "source": _src("A4:A6", "filter") | {"op": "gt", "operand": "0"}},
    )]}
    assert compute(spec, grid)["tables"] == []


def test_a_list_column_over_a_header_row_yields_every_heading():
    """Jamshid's screen, reduced. «Yonalish nomi» was D3:O3 — one row, twelve
    headings — and came back as the first of them, so the table rendered five
    figures beside four blank names and nothing raised."""
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Ko'rsatkich", "A3:C3"),
        _col("Bekobod", "A4:C4"),
    )]}
    table = compute(spec, grid)["tables"][0]
    assert [r["name"] for r in table["rows"]] == ["Hudud nomi", "Reja", "Amalda"]
    assert [r["values"]["c1"] for r in table["rows"]] == ["Bekobod", "100", "87"]


def test_a_ranking_pairs_a_horizontal_names_range_value_by_value():
    grid = _grid()
    spec = {"highlights": [{
        "title": "x", "direction": "best", "limit": 2,
        "names": _src("B3:C3", "list"),
        "values": _src("B4:C4", "top", limit=2),
    }]}
    items = compute(spec, grid)["highlights"][0]["items"]
    assert [i["name"] for i in items] == ["Reja", "Amalda"]
    assert [i["value"] for i in items] == [100, 87]


# ------------------------------------------------- refs made of parts

def test_a_union_column_reads_exactly_the_cells_that_were_picked():
    """B4 and B6 without B5 — the whole reason a ref may be a union."""
    grid = _grid()
    spec = {"tables": [_table_spec(_col("Hudud", "A4,A6"), _col("Reja", "B4,B6"))]}
    table = compute(spec, grid)["tables"][0]
    assert [r["name"] for r in table["rows"]] == ["Bekobod", "Chirchiq"]
    assert [r["values"]["c1"] for r in table["rows"]] == [100, 150]


def test_an_aggregate_over_a_union_ignores_the_rows_between():
    grid = _grid()
    spec = {"kpis": [{"title": "O'rtacha", "slot": _slot("B4,B6", "avg")}]}
    assert compute(spec, grid)["kpis"][0]["value"] == 125


# ---------------------------------------------------------------- units

def test_a_banner_slot_carries_its_own_unit():
    """Per slot, not per banner: a banner mixing so'm and % is the normal
    case, and one unit for the block would mislabel half of it."""
    grid = _grid()
    spec = {"banners": [{"cols": 2, "rows": 1, "slots": [
        dict(_slot("B4:B6", "max", "Reja"), unit="mlrd so'm"),
        dict(_slot("B4:B6", "avg", "Foiz"), unit="%"),
    ]}]}
    banner = compute(spec, grid)["banners"][0]
    assert [c["unit"] for c in banner["columns"]] == ["mlrd so'm", "%"]


def test_a_ticket_carries_the_unit_of_its_slot():
    grid = _grid()
    spec = {"kpis": [{"title": "Umumiy reja",
                      "slot": dict(_slot("B4:B6", "max"), unit="dona")}]}
    assert compute(spec, grid)["kpis"][0]["unit"] == "dona"


def test_a_ranking_carries_one_unit_for_the_whole_element():
    """A ranking reads ONE range, so every figure in it counts the same thing
    — unlike a banner, where each slot is its own kind of number."""
    grid = _grid()
    spec = {"highlights": [{
        "title": "x", "direction": "worst", "limit": 2, "unit": "mlrd so'm",
        "names": _src("A4:A6", "list"),
        "values": _src("B4:B6", "bottom", limit=2),
    }]}
    assert compute(spec, grid)["highlights"][0]["unit"] == "mlrd so'm"


def test_a_table_column_carries_its_unit():
    grid = _grid()
    spec = {"tables": [_table_spec(
        _col("Hudud", "A4:A6"),
        dict(_col("Reja", "B4:B6"), unit="ming so'm"),
    )]}
    table = compute(spec, grid)["tables"][0]
    assert [c["unit"] for c in table["columns"]] == ["", "ming so'm"]


def test_a_unit_never_changes_the_stored_number():
    """The scale word is a RENDERING instruction — formatUzValue divides by a
    billion on screen. compute must hand over the figure the file holds, or
    the value would be scaled twice."""
    grid = _grid()
    spec = {"tables": [_table_spec(dict(_col("Reja", "B4:B6"), unit="mlrd so'm"))]}
    rows = compute(spec, grid)["tables"][0]["rows"]
    assert [r["values"]["c0"] for r in rows] == ["100", "200", "150"]


# -------------------------------------------------------------- the ticket

def test_a_ticket_is_one_labelled_number():
    grid = _grid()
    spec = {"kpis": [{"title": "Umumiy reja", "slot": _slot("B4:B6", "max")}]}
    kpi = compute(spec, grid)["kpis"][0]
    assert kpi["label"] == "Umumiy reja" and kpi["value"] == 200


# ------------------------------------------------------------- the ranking

def test_a_bottom_ranking_takes_the_lowest_in_order():
    grid = _grid()
    spec = {"highlights": [{
        "title": "Eng past ikkitalik", "direction": "worst", "limit": 2,
        "names": _src("A4:A6", "list"),
        "values": _src("B4:B6", "bottom", limit=2),
    }]}
    items = compute(spec, grid)["highlights"][0]["items"]
    assert items == [{"name": "Bekobod", "value": 100}, {"name": "Chirchiq", "value": 150}]


def test_a_top_ranking_takes_the_highest_in_order():
    grid = _grid()
    spec = {"highlights": [{
        "direction": "best", "limit": 2,
        "names": _src("A4:A6", "list"),
        "values": _src("B4:B6", "top", limit=2),
    }]}
    items = compute(spec, grid)["highlights"][0]["items"]
    assert [i["name"] for i in items] == ["Ohangaron", "Chirchiq"]


def test_a_ranking_longer_than_the_range_returns_what_exists():
    grid = _grid()
    spec = {"highlights": [{
        "direction": "worst", "limit": 20,
        "names": _src("A4:A6", "list"),
        "values": _src("B4:B6", "bottom", limit=20),
    }]}
    assert len(compute(spec, grid)["highlights"][0]["items"]) == 3


def test_a_row_with_no_number_drops_out_of_the_ranking():
    """Ranked as zero it would sit at the bottom of a "worst" list as if the
    file had said so."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"], ws["B1"] = "Bekobod", 100
    ws["A2"], ws["B2"] = "Ohangaron", "—"
    ws["A3"], ws["B3"] = "Chirchiq", 150
    buf = io.BytesIO()
    wb.save(buf)
    grid = read_grid(buf.getvalue())

    spec = {"highlights": [{
        "direction": "worst", "limit": 3,
        "names": _src("A1:A3", "list"),
        "values": _src("B1:B3", "bottom", limit=3),
    }]}
    items = compute(spec, grid)["highlights"][0]["items"]
    assert [i["name"] for i in items] == ["Bekobod", "Chirchiq"]


def test_names_and_values_stay_paired_row_by_row():
    """The quietest failure of the lot: a shifted pairing attaches the wrong
    district to the wrong figure and reads perfectly."""
    grid = _grid()
    spec = {"highlights": [{
        "direction": "best", "limit": 3,
        "names": _src("A4:A6", "list"),
        "values": _src("C4:C6", "top", limit=3),
    }]}
    items = compute(spec, grid)["highlights"][0]["items"]
    assert items[0] == {"name": "Ohangaron", "value": 210}


# --------------------------------------------------------------- the whole

def test_an_empty_spec_produces_an_empty_dashboard_not_an_error():
    data = compute({}, _grid())
    assert data["banners"] == [] and data["kpis"] == []
    assert data["sheet_names"] == ["Hisobot"]


def test_nothing_on_this_path_originates_a_number():
    """Every figure must be traceable to a cell. A spec pointing at a sheet
    that is gone yields NO dashboard, not a dashboard of zeroes."""
    grid = _grid()
    spec = {"banners": [{"cols": 1, "rows": 1, "slots": [{
        "label": {"mode": "text", "text": "x"},
        "value": {"sheet": "Yo'q", "ref": "B4:B6", "action": "min"},
    }]}]}
    assert compute(spec, grid)["banners"] == []


# ---------------------------------------------- merges and end-to-end shape

def test_a_merged_cell_is_readable_through_any_of_its_coordinates():
    """A merged banner row draws as one cell, but B1 and C1 are still real
    addresses. A layout saved against either must resolve."""
    from openpyxl import Workbook as WB
    wb = WB()
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"] = "Toshkent viloyati"
    ws.merge_cells("A1:C1")
    ws["A2"], ws["B2"] = "Bekobod", 100
    buf = io.BytesIO()
    wb.save(buf)
    grid = read_grid(buf.getvalue())

    # openpyxl stores a merged value in the anchor only; the rest read as None.
    # That is Excel's own model, and compute must not invent a value for them.
    assert resolve(grid, {"sheet": "Hisobot", "ref": "A1", "action": "cell"}) == "Toshkent viloyati"
    assert resolve(grid, {"sheet": "Hisobot", "ref": "B1", "action": "cell"}) is None


def test_the_output_is_the_shape_the_renderer_consumes():
    """The seam the whole redesign was planned around: compute emits
    ReportDashboardData, so ReportDashboard.tsx is reused untouched."""
    data = compute({"banners": [], "kpis": [], "tables": [], "highlights": []}, _grid())
    for key in ("banners", "kpis", "highlights", "charts", "notes", "tables"):
        assert key in data, f"the renderer reads data.{key}"
    assert "sheet_names" in data and "row_count" in data


def test_a_ticket_and_a_ranking_coexist_in_one_dashboard():
    grid = _grid()
    spec = {
        "kpis": [{"title": "Eng yuqori reja", "slot": _slot("B4:B6", "max")}],
        "highlights": [{
            "direction": "worst", "limit": 2,
            "names": _src("A4:A6", "list"),
            "values": _src("B4:B6", "bottom", limit=2),
        }],
    }
    data = compute(spec, grid)
    assert data["kpis"][0]["value"] == 200
    assert len(data["highlights"][0]["items"]) == 2
