"""Shape drift: the failure with no symptom.

A saved layout addresses cells by coordinate. Validation tolerates a different
row count, because districts get added. So a longer file passes validation,
the layout still points at the old rows, and the dashboard renders completely
while quietly leaving the new districts out of every figure.

These tests pin the warning that stops that, and — just as important — pin
that a file of the SAME shape is not warned about, since a warning on every
upload would be ignored within a month.
"""
from __future__ import annotations

import io

from openpyxl import Workbook

from app.domains.dashboard_files.drift import changed_sheets, check, spec_refs
from app.domains.dashboard_files.fingerprint import take


def _book(rows: int, sheet: str = "Hisobot") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(["Banner"])
    ws.append([])
    ws.append(["Hudud nomi", "Reja", "Amalda"])
    for i in range(rows):
        ws.append([f"Tuman {i + 1}", 100 + i, 90 + i])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _src(ref, action="min", sheet="Hisobot"):
    return {"sheet": sheet, "ref": ref, "action": action}


def _spec():
    return {
        "banners": [{"cols": 2, "rows": 1, "slots": [
            {"label": {"mode": "text", "text": "Past"}, "value": _src("B4:B15")},
            {"label": {"mode": "ref", "source": _src("B3", "cell")}, "value": _src("C4:C15", "max")},
        ]}],
        "kpis": [{"slot": {"label": {"mode": "text", "text": "x"}, "value": _src("B4", "cell")}}],
        "highlights": [{
            "names": _src("A4:A15", "list"),
            "values": _src("B4:B15", "bottom"),
        }],
    }


def test_the_same_shape_is_not_warned_about():
    """The common case, and the product's auto-update property depends on it.
    A warning on every upload would be ignored within a month."""
    fp = take(_book(12))
    result = check(_spec(), fp, take(_book(12)))
    assert result["drifted"] is False
    assert result["message"] == ""


def test_extra_rows_are_flagged_with_the_numbers():
    """Twelve districts became fourteen. The fingerprint still matches — same
    sheets, same headers — and the layout still says B4:B15."""
    result = check(_spec(), take(_book(12)), take(_book(14)))
    assert result["drifted"] is True
    assert result["sheets"] == {"Hisobot": (12, 14)}
    assert "12 qator edi, endi 14" in result["message"]


def test_fewer_rows_are_flagged_too():
    """A shorter file is the same problem from the other side: the range now
    covers rows that are not there."""
    result = check(_spec(), take(_book(12)), take(_book(9)))
    assert result["drifted"] is True
    assert result["sheets"] == {"Hisobot": (12, 9)}


def test_the_affected_ranges_are_named():
    """The user has to know WHICH ranges to look at, not just that something
    moved."""
    result = check(_spec(), take(_book(12)), take(_book(14)))
    refs = {item["ref"] for item in result["affected"]}
    assert refs == {"B4:B15", "C4:C15", "A4:A15"}


def test_single_cells_are_not_flagged():
    """A single cell is where it was. Flagging it would bury the ranges that
    actually matter in noise."""
    result = check(_spec(), take(_book(12)), take(_book(14)))
    refs = {item["ref"] for item in result["affected"]}
    assert "B4" not in refs, "the ticket's single cell must not be listed"
    assert "B3" not in refs, "a label cell must not be listed"


def test_every_kind_of_element_is_searched_for_refs():
    """A ref hiding in a mini_table or a label would be missed silently.

    The refs planted here are DISTINCT from the ones _spec() already carries.
    An earlier version of this test reused B4:B15 and C4:C15, which the banner
    contributes anyway — so it passed while searching neither the mini_table
    nor the tables, and went on passing when tables changed shape entirely."""
    spec = _spec()
    spec["banners"][0]["mini_table"] = {"columns": [
        {"label": "m", "source": _src("D4:D15", "avg")},
    ]}
    spec["tables"] = [{"columns": [
        {"label": "t", "source": _src("E4:E15", "list")},
    ]}]
    found = {ref for _, ref in spec_refs(spec)}
    assert {"D4:D15", "E4:E15", "B4:B15", "C4:C15", "A4:A15", "B4", "B3"} <= found


def test_a_sheet_that_did_not_move_is_not_reported():
    def two_sheets(rows_a: int, rows_b: int) -> bytes:
        wb = Workbook()
        for name, count in (("Hisobot", rows_a), ("Ikkinchi", rows_b)):
            ws = wb.create_sheet(name)
            ws.append(["Banner"]); ws.append([]); ws.append(["Nom", "Qiymat"])
            for i in range(count):
                ws.append([f"r{i}", i])
        wb.remove(wb["Sheet"])
        buf = io.BytesIO(); wb.save(buf)
        return buf.getvalue()

    moved = changed_sheets(take(two_sheets(12, 5)), take(two_sheets(14, 5)))
    assert moved == {"Hisobot": (12, 14)}


def test_the_message_explains_the_invisible_part():
    """The failure being prevented has no symptom, so the wording carries the
    whole weight: a correct-looking dashboard missing two districts."""
    message = check(_spec(), take(_book(12)), take(_book(14)))["message"]
    assert "eski kataklarga" in message
    assert "hisobga olinmasligi mumkin" in message
