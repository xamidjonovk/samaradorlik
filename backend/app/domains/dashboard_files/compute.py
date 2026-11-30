"""Spec + grid → the dashboard. No model is called.

The half of the old two-phase design that survives. Upstream, generate_spec()
asked an LLM WHAT to show and compute() derived the numbers from the table;
the split existed so a figure the model invented could never reach a screen.

The model is gone and the user picks the cells, but the property it protected
is unchanged and now rests here: every figure on a dashboard is read out of a
real cell of the uploaded file. Nothing on this path may originate a number.
Where a value cannot be read, the block is DROPPED with a reason — never
rendered as 0, which would be a figure nobody supplied.

OUTPUT is ReportDashboardData, exactly the shape the existing renderer
consumes, so components/reports/ReportDashboard.tsx is reused untouched:

    {banners: [...], kpis: [...], tables: [...], highlights: [...],
     sheet_name, sheet_names, row_count}

A TABLE is not a slot grid. Its columns each carry one range and one action,
and the row count falls out of the action — see _table.

HOW THE SLOT GRID REACHES THE SCREEN. A banner's slots become its `columns`
(the labels) plus `values` (the numbers) with `row_count` set — which is
precisely how BannerBlock already lays a banner out: it splits `columns` into
`row_count` rows and reads `values[column.key]` for each. A 3x2 banner is six
columns over two rows, and the renderer needed no change to draw it.
"""
from __future__ import annotations

from typing import Any

from app.domains.dashboard_files.grid import cells_in, ref_values
from app.domains.data_reports.excel import coerce_number

#: Mirrors the tones the renderer knows. Cycled so a multi-slot banner is not
#: one flat colour; the slot colours the USER picked live in the spec and drive
#: the editor's grid highlighting, not the rendered card.
_TONES = ("primary", "info", "success", "warning")

_EMPTY_METRICS = {"plan": None, "fact": None, "percent": None, "difference": None}


def _sheet(grid: dict[str, Any], name: str) -> dict[str, Any] | None:
    for sheet in grid.get("sheets") or []:
        if sheet.get("name") == name:
            return sheet
    return None


def _numbers(sheet: dict[str, Any], ref: str) -> list[float]:
    """Numeric cells of a range, in reading order.

    Non-numeric cells are SKIPPED rather than coerced to zero: a text cell
    counted as 0 drags an average down with nothing on screen to show for it.
    """
    out: list[float] = []
    for row in cells_in(sheet, ref):
        for cell in row:
            n = coerce_number(cell)
            if n is not None:
                out.append(n)
    return out


def _rows_of(sheet: dict[str, Any], ref: str) -> list[Any]:
    """Every cell of a range, in reading order — what "the whole range" means.

    This used to take the first cell of each row, which is the same answer for
    the vertical ranges these reports are full of and a WRONG one for anything
    else: a header row selected across D3:O3 came back as "D3" alone, and the
    dashboard then rendered completely with eleven names missing. Nothing
    raised, because one value is a perfectly valid answer.
    """
    return ref_values(sheet, ref)


def resolve(grid: dict[str, Any], source: dict[str, Any]) -> Any:
    """A source → its value. None means "cannot be read", never zero."""
    sheet = _sheet(grid, source.get("sheet"))
    if sheet is None:
        return None
    ref = source.get("ref") or ""
    action = source.get("action")

    if action == "cell":
        rows = cells_in(sheet, ref)
        return rows[0][0] if rows and rows[0] else None
    if action == "list":
        return _rows_of(sheet, ref)

    values = _numbers(sheet, ref)
    if not values:
        return None
    if action == "min":
        return min(values)
    if action == "max":
        return max(values)
    if action == "avg":
        return sum(values) / len(values)
    return None


def _label(grid: dict[str, Any], label: dict[str, Any]) -> str:
    if label.get("mode") == "ref":
        value = resolve(grid, label.get("source") or {})
        return "" if value is None else str(value)
    return str(label.get("text") or "")


def _slot_value(grid: dict[str, Any], slot: dict[str, Any]) -> float | None:
    raw = resolve(grid, slot.get("value") or {})
    return coerce_number(raw)


def _ranked(
    grid: dict[str, Any], names_src: dict[str, Any], values_src: dict[str, Any], limit: int
) -> list[dict[str, Any]]:
    """Pair the label column with the figure column, then take the extremes.

    The two ranges are zipped VALUE BY VALUE, each read in the order cells
    appear — validate_spec has already refused a pair whose sizes disagree,
    because a mismatch would attach the wrong district to the wrong figure and
    read perfectly.

    A row whose figure is not a number is dropped from the ranking rather than
    ranked as zero, which would put it at the bottom of a "worst" list as if
    the file had said so.
    """
    sheet_n = _sheet(grid, names_src.get("sheet"))
    sheet_v = _sheet(grid, values_src.get("sheet"))
    if sheet_n is None or sheet_v is None:
        return []

    names = _rows_of(sheet_n, names_src.get("ref") or "")
    values = _rows_of(sheet_v, values_src.get("ref") or "")

    pairs: list[dict[str, Any]] = []
    for name, raw in zip(names, values):
        number = coerce_number(raw)
        if number is None or name is None:
            continue
        pairs.append({"name": str(name), "value": number})

    reverse = values_src.get("action") == "top"
    pairs.sort(key=lambda item: item["value"], reverse=reverse)
    return pairs[:limit]


def _banner(grid: dict[str, Any], element: dict[str, Any], index: int) -> dict[str, Any] | None:
    columns: list[dict[str, Any]] = []
    values: dict[str, Any] = {}

    for i, slot in enumerate(element.get("slots") or []):
        number = _slot_value(grid, slot)
        if number is None:
            # One unreadable slot drops the banner. A banner with a hole reads
            # as a figure that happens to be missing, not as a definition that
            # was never finished.
            return None
        key = f"s{i}"
        # Per SLOT, not per banner: a banner mixing "so'm" and "%" is the
        # normal case, and one unit for the block would mislabel half of it.
        columns.append({
            "key": key,
            "label": _label(grid, slot.get("label") or {}),
            "unit": str(slot.get("unit") or ""),
        })
        values[key] = number

    if not columns:
        return None

    banner: dict[str, Any] = {
        "title": element.get("title") or "",
        "columns": columns,
        "values": values,
        "row_count": element.get("rows") or 1,
        "totals": dict(_EMPTY_METRICS),
        "sectors": [],
        "regions": [],
        "index": index,
    }
    mini = element.get("mini_table")
    if mini:
        banner["mini_table"] = _table(grid, mini, 0)
    return banner


def _column_cells(grid: dict[str, Any], source: dict[str, Any]) -> dict[str, Any] | None:
    """One table column → the rows it produces.

    Returns {kind, values, offsets}. `offsets` are 0-based positions INSIDE
    this column's own range, and they are what lets a ranking or a filter say
    which rows of the file it kept, so every other column can show those same
    rows.

    None means the column could not be read at all.
    """
    sheet = _sheet(grid, source.get("sheet"))
    if sheet is None:
        return None
    ref = source.get("ref") or ""
    action = source.get("action")

    if action == "list":
        values = _rows_of(sheet, ref)
        return {"kind": "list", "values": values, "offsets": list(range(len(values)))}

    if action == "filter":
        op = source.get("op")
        operand = source.get("operand")
        target = coerce_number(operand)
        kept: list[tuple[int, Any]] = []
        for offset, raw in enumerate(_rows_of(sheet, ref)):
            if raw is None:
                continue
            number = coerce_number(raw)
            if op == "eq":
                # Numbers compare as numbers so "100" matches 100.0; anything
                # else compares as trimmed, case-folded text, which is what
                # filtering a column of district names means.
                hit = (
                    number == target if number is not None and target is not None
                    else str(raw).strip().casefold() == str(operand).strip().casefold()
                )
            elif number is None or target is None:
                # A cell that is not a number has no "greater than". Skipping
                # it is the same rule the aggregates follow — never coerced to
                # zero, which would quietly pass or fail the test.
                hit = False
            else:
                hit = number > target if op == "gt" else number < target
            if hit:
                kept.append((offset, raw))
        return {
            "kind": "filter",
            "values": [value for _, value in kept],
            "offsets": [offset for offset, _ in kept],
        }

    if action in ("top", "bottom"):
        pairs: list[tuple[int, float]] = []
        for offset, raw in enumerate(_rows_of(sheet, ref)):
            number = coerce_number(raw)
            # A row whose figure is not a number is dropped from the ranking
            # rather than ranked as zero, which would plant it at the bottom
            # of a "worst" list as if the file had said so.
            if number is not None:
                pairs.append((offset, number))
        pairs.sort(key=lambda pair: pair[1], reverse=action == "top")
        pairs = pairs[: int(source.get("limit") or 0)]
        return {
            "kind": "rank",
            "values": [value for _, value in pairs],
            "offsets": [offset for offset, _ in pairs],
        }

    value = resolve(grid, source)
    if value is None:
        return None
    # cell / min / max / avg — one row, and it sits on the first.
    return {"kind": "one", "values": [value], "offsets": [0]}


def _table(grid: dict[str, Any], element: dict[str, Any], index: int) -> dict[str, Any] | None:
    """A list of columns as a real table.

    The user named the columns and gave each one a range and an action. HOW
    MANY ROWS the table has was never asked, because the action answers it:
    an aggregate is one row, a top-N is N rows, a whole range is as many rows
    as were dragged.

    A ROW-SELECTING COLUMN DECIDES THE ROWS. A ranking picks which rows of the
    file survive and in what sequence; a filter picks which ones satisfy a
    comparison and keeps the file's order. Either way every whole-range column
    is then read at those same positions — so the name and the figure on one
    line always come from one line of the sheet. validate_spec has already
    refused a table with two of them, or with ranges whose heights disagree,
    because either would pair a name with someone else's number and read
    perfectly.

    WITHOUT a ranking the rows are in file order and the columns may disagree
    on length. The table is then as long as its longest column and the short
    ones simply stop: a blank cell is a cell nobody filled, while repeating a
    value down a column would be a figure the file never gave.
    """
    columns_spec = element.get("columns") or []
    if not isinstance(columns_spec, list) or not columns_spec:
        return None

    resolved: list[dict[str, Any] | None] = [
        _column_cells(grid, (column or {}).get("source") or {}) for column in columns_spec
    ]

    order: list[int] | None = None
    for column in resolved:
        # A ranking or a filter decides which rows survive; validate_spec has
        # already refused a table holding more than one of them.
        if column and column["kind"] in ("rank", "filter"):
            order = column["offsets"]
            break

    if order is not None:
        n_rows = len(order)
    else:
        n_rows = max((len(c["values"]) for c in resolved if c), default=0)
    if n_rows <= 0:
        return None

    def cell(column: dict[str, Any] | None, row: int) -> Any:
        if column is None:
            return None
        if column["kind"] in ("rank", "filter"):
            return column["values"][row] if row < len(column["values"]) else None
        if column["kind"] == "one":
            return column["values"][0] if row == 0 else None
        # A whole range: read at the ranking's position when there is one, and
        # in file order when there is not.
        at = order[row] if order is not None else row
        return column["values"][at] if 0 <= at < len(column["values"]) else None

    # Is a column a column of numbers? Asked of the DATA, not assumed from the
    # position: the renderer right-aligns and formats a numeric column, and a
    # column of district names formatted as a number would come out blank.
    numeric: list[bool] = []
    for i, column in enumerate(resolved):
        if i == 0:
            numeric.append(False)  # columns[0] is the row-name column
            continue
        seen = [cell(column, r) for r in range(n_rows)]
        present = [v for v in seen if v is not None and v != ""]
        numeric.append(bool(present) and all(coerce_number(v) is not None for v in present))

    columns = [
        {
            "column": f"c{i}",
            "label": str((column or {}).get("label") or ""),
            "numeric": numeric[i],
            "unit": str((column or {}).get("unit") or ""),
        }
        for i, column in enumerate(columns_spec)
    ]

    out_rows: list[dict[str, Any]] = []
    for r in range(n_rows):
        values: dict[str, Any] = {}
        for i, column in enumerate(resolved):
            raw = cell(column, r)
            if raw is None:
                continue  # absent, not zero — the renderer draws an em dash
            if numeric[i]:
                number = coerce_number(raw)
                if number is None:
                    continue
                values[f"c{i}"] = number
            else:
                values[f"c{i}"] = str(raw)
        out_rows.append({"name": str(values.get("c0") or ""), "values": values})

    return {
        "title": element.get("title") or "",
        "direction": element.get("direction") or "best",
        "columns": columns,
        "rows": out_rows,
        "index": index,
    }


def _kpi(grid: dict[str, Any], element: dict[str, Any], index: int) -> dict[str, Any] | None:
    slot = element.get("slot") or {}
    number = _slot_value(grid, slot)
    if number is None:
        return None
    return {
        "label": element.get("title") or _label(grid, slot.get("label") or {}),
        "value": number,
        # A ticket IS a slot, so it carries a slot's unit.
        "unit": str(slot.get("unit") or ""),
        "tone": _TONES[index % len(_TONES)],
        "column": "",
        "aggregate": "first",
        "index": index,
    }


def _highlight(grid: dict[str, Any], element: dict[str, Any], index: int) -> dict[str, Any] | None:
    items = _ranked(
        grid,
        element.get("names") or {},
        element.get("values") or {},
        int(element.get("limit") or 0),
    )
    if not items:
        return None
    return {
        "title": element.get("title") or "",
        "direction": element.get("direction") or "best",
        "unit": str(element.get("unit") or ""),
        "items": items,
        "index": index,
    }


def compute(spec: dict[str, Any], grid: dict[str, Any]) -> dict[str, Any]:
    """The dashboard as the renderer wants it. Runs on every upload."""
    sheet_names = list(grid.get("sheet_names") or [])
    out: dict[str, Any] = {
        "banners": [],
        "kpis": [],
        "highlights": [],
        "charts": [],
        "notes": [],
        "tables": [],
        "sheet_name": sheet_names[0] if sheet_names else None,
        "sheet_names": sheet_names,
        "row_count": (grid.get("sheets") or [{}])[0].get("n_rows") if grid.get("sheets") else 0,
    }
    if not isinstance(spec, dict):
        return out

    for i, element in enumerate(spec.get("banners") or []):
        banner = _banner(grid, element, i)
        if banner is not None:
            out["banners"].append(banner)

    for i, element in enumerate(spec.get("kpis") or []):
        kpi = _kpi(grid, element, i)
        if kpi is not None:
            out["kpis"].append(kpi)

    for i, element in enumerate(spec.get("tables") or []):
        table = _table(grid, element, i)
        if table is not None:
            out["tables"].append(table)

    for i, element in enumerate(spec.get("highlights") or []):
        highlight = _highlight(grid, element, i)
        if highlight is not None:
            out["highlights"].append(highlight)

    return out
