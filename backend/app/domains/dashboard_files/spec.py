"""The dashboard definition: what to show, addressed by cell.

Replaces the column-name spec the LLM used to write. That one said "the Reja
column of the main sheet, summed, rows 4 to 15". This one says "B4:B15 of
Hisobot, summed" — because the user now builds the dashboard by dragging over
cells, and a drag has coordinates, not a column name.

SHAPE. The top level mirrors ReportDashboardData exactly:

    {version: 2, banners: [...], kpis: [...], tables: [...], highlights: [...]}

Not an ordered `elements` list, tempting as that is for a builder. The renderer
groups by section and always draws banners, then tickets, then tables, then
rankings; an ordered list would promise a sequence the renderer cannot honour.
Order within a section is the array order, which it does honour.

THREE SHAPES OF ELEMENT, and the differences are not cosmetic:

  slot-grid   banner, ticket
              A grid of cols x rows slots. Each slot is ONE label and ONE
              datum, so it accepts only the single-value actions. A ranking in
              a banner slot would be a list in a box built for one number.

  table       "Mini jadval", and a banner's mini_table
              A list of COLUMNS. The user names each column and gives it one
              range and one action; the number of ROWS is never asked for,
              because the action already answers it. See _validate_table for
              the two rules that keep a ranking column from pairing one file
              row's name with another file row's figure.

  ranking     highlight ("Eng yaxshi/past")
              Two ranges — names and values — plus a direction and a count.
              A whole element for one list, which a table column now also
              expresses; this one stays because it renders as a podium, not a
              grid.

VALIDATION REFUSES RATHER THAN GUESSES. A block that cannot be resolved is
dropped with a reason. The rule is inherited from the LLM-era validator and
matters more here, not less: a half-empty dashboard is obviously incomplete,
while a confidently wrong one is not. The reasons are Uzbek and reach the user.

One thing the old validator had is gone: its `trusted` flag existed solely to
strip hand-typed numbers out of specs a model had written, because a model
"calculating" a figure and presenting it as data was the failure it guarded
against. Every spec is now human-authored, so the distinction has no meaning.
"""
from __future__ import annotations

from typing import Any

from app.domains.dashboard_files.grid import (
    cells_in,
    is_single_cell,
    join_ref,
    parse_parts,
    ref_fits,
    ref_size,
)
from app.domains.data_reports.excel import ExcelParseError, coerce_number

SPEC_VERSION = 3

#: Return one number → a slot can hold them.
SINGLE_ACTIONS = ("cell", "min", "max", "avg")
#: Return a ranked list → only the Eng yaxshi/past element can hold them.
RANKING_ACTIONS = ("top", "bottom")
#: A range read AS IS, one value per row. Not an aggregate and not a single
#: cell: it is the column of row labels a ranking pairs its figures with.
#: Kept out of SINGLE_ACTIONS so it can never land in a slot, where a column
#: of labels would have to collapse into one.
LIST_ACTION = "list"
#: Keep the rows that satisfy a comparison, in file order. Like a ranking it
#: DECIDES WHICH ROWS SURVIVE, which is why the two are grouped below.
FILTER_ACTION = "filter"
FILTER_OPS = ("gt", "lt", "eq")
#: Actions that choose rows rather than merely reading them. A table may hold
#: at most one, because each would demand a different set of surviving rows and
#: the columns that follow it would then sit on lines they do not belong to.
ROW_SELECTING = RANKING_ACTIONS + (FILTER_ACTION,)
ACTIONS = SINGLE_ACTIONS + RANKING_ACTIONS + (LIST_ACTION, FILTER_ACTION)

#: ReportHighlightSpec documents 2..10 and the renderer is laid out for it.
#: Jamshid asked that the user choose N, so the cap is kept but generous —
#: a ranking longer than this stops being a highlight and becomes a table,
#: which is what the Mini table element is for.
MIN_RANKING = 2
MAX_RANKING = 20

#: Banner size. Jamshid asked that the user choose freely, so these are a
#: sanity bound and nothing more: a typed 500 would build 250 000 slot editors
#: and hang the browser before anyone saw the mistake. Every value inside the
#: bound is the user's to pick.
MAX_GRID_COLS = 12
MAX_GRID_ROWS = 24

#: A table column accepts everything a slot does PLUS the two ranking actions
#: and the whole-range read. The difference is that a table HAS rows, which is
#: exactly what a slot lacks — and the row count is never chosen, it follows
#: from the action: an aggregate gives 1, a ranking gives N, a whole range
#: gives however many rows were dragged.
TABLE_ACTIONS = SINGLE_ACTIONS + RANKING_ACTIONS + (LIST_ACTION, FILTER_ACTION)
MAX_TABLE_COLS = 8

#: A unit of measurement is the user's word for what the file's number counts,
#: so it is typed, exactly like a label. The cap is there because it is a
#: caption on a card, not a sentence: "mlrd so'm" is the longest real one.
MAX_UNIT_LEN = 24

_EMPTY: dict[str, Any] = {
    "version": SPEC_VERSION,
    "banners": [],
    "kpis": [],
    "tables": [],
    "highlights": [],
}


def empty_spec() -> dict[str, Any]:
    return {k: (list(v) if isinstance(v, list) else v) for k, v in _EMPTY.items()}


def _sheet_by_name(grid: dict[str, Any], name: Any) -> dict[str, Any] | None:
    """Strict: a named sheet that is absent resolves to nothing.

    The LLM-era resolver silently fell back to the largest sheet, and that is
    why "take the data from sheet 3" quietly read sheet 1 — with a full-looking
    dashboard as the result. Here the sheet name came from a real click, so its
    absence means the file changed and the user must be told.
    """
    if not name:
        return None
    wanted = str(name).strip()
    for sheet in grid.get("sheets") or []:
        if sheet.get("name") == wanted:
            return sheet
    return None


def _numeric(values: list[list[Any]]) -> list[float]:
    """Numbers in a range, in reading order.

    Non-numeric cells are SKIPPED, never coerced to zero. A text cell counted
    as 0 drags an average down with nothing on screen to show for it.
    """
    out: list[float] = []
    for row in values:
        for cell in row:
            n = coerce_number(cell)
            if n is not None:
                out.append(n)
    return out


def _unit(raw: Any) -> str:
    """The typed unit, trimmed and capped.

    It may carry a SCALE word ("mlrd so'm"), which makes the renderer divide
    the figure by a billion. That is deliberate and is why the editor shows the
    formatted value live — but it also means the string is not decoration, so
    it is normalised here rather than passed through untouched.
    """
    return " ".join(str(raw or "").split())[:MAX_UNIT_LEN]


def validate_source(
    raw: Any, grid: dict[str, Any], *, allow: tuple[str, ...], what: str
) -> tuple[dict[str, Any] | None, str | None]:
    """(source, reject reason). One of them is always None.

    `allow` is the set of actions this position accepts, and it is the
    mechanism that keeps a list out of a box built for one number. A boolean
    flag was not enough once labels needed a third shape.
    """
    if not isinstance(raw, dict):
        return None, f"{what}: manba ko'rsatilmagan"

    sheet_name = raw.get("sheet")
    sheet = _sheet_by_name(grid, sheet_name)
    if sheet is None:
        known = ", ".join(grid.get("sheet_names") or []) or "—"
        return None, f'{what}: "{sheet_name}" varag\'i topilmadi. Fayldagi varaqlar: {known}'

    ref = str(raw.get("ref") or "").strip()
    if not ref:
        return None, f"{what}: katak tanlanmagan"
    try:
        # A ref may be a union: "B5,B7,B11". parse_parts normalises the order
        # and refuses parts of different widths.
        parts = parse_parts(ref)
        ref = join_ref(parts)
    except ExcelParseError as exc:
        return None, f"{what}: {exc}"

    if not ref_fits(sheet, ref):
        return None, (
            f"{what}: {ref} varaq chegarasidan tashqarida "
            f"({sheet['name']}: {sheet['rows']} qator, {sheet['cols']} ustun)"
        )

    action = str(raw.get("action") or "").strip()
    if action not in ACTIONS:
        return None, f"{what}: noma'lum amal «{action}»"

    if action not in allow:
        if action in ROW_SELECTING:
            return None, (
                f"{what}: «{action}» amali bu yerga sig'maydi — bitta maydonga "
                "bitta qiymat kiradi, bu amal esa qatorlar ro'yxatini qaytaradi. "
                "Buning uchun jadval ustunini yoki «Eng yaxshi/past» elementini ishlating"
            )
        return None, f"{what}: «{action}» amali bu yerda ishlatilmaydi"

    single = is_single_cell(ref)
    if action == "cell" and not single:
        return None, f"{what}: {ref} bitta katak emas — amalni tanlang"
    if action != "cell" and single:
        # One cell has no minimum, maximum or mean distinct from itself.
        # Silently treating it as `cell` would hide a mis-click.
        return None, f"{what}: {ref} bitta katak — «{action}» amali oraliq uchun"

    limit: int | None = None
    if action in RANKING_ACTIONS:
        try:
            limit = int(raw.get("limit"))
        except (TypeError, ValueError):
            return None, f"{what}: reyting uchun nechta qator kerakligini kiriting"
        if not (MIN_RANKING <= limit <= MAX_RANKING):
            return None, f"{what}: reyting {MIN_RANKING} dan {MAX_RANKING} gacha bo'lishi kerak"

    op: str | None = None
    operand: Any = None
    if action == FILTER_ACTION:
        op = str(raw.get("op") or "").strip()
        if op not in FILTER_OPS:
            return None, f"{what}: filtr shartini tanlang"
        operand = str(raw.get("operand") or "").strip()
        if not operand:
            return None, f"{what}: filtr qiymatini kiriting"
        if op in ("gt", "lt") and coerce_number(operand) is None:
            # "> Chilonzor" has no meaning, and comparing it as text would
            # answer something nobody asked.
            return None, f"{what}: «{operand}» raqam emas — katta/kichik solishtirish uchun raqam kerak"

    if action in ("min", "max", "avg") + RANKING_ACTIONS:
        # A range with no numbers in it produces an empty list, and an empty
        # list renders as a table with no rows — indistinguishable from a
        # ranking whose figures were all genuinely blank.
        if not _numeric(cells_in(sheet, ref)):
            return None, f"{what}: {ref} oralig'ida raqam yo'q"

    out: dict[str, Any] = {"sheet": sheet["name"], "ref": ref, "action": action}
    if limit is not None:
        out["limit"] = limit
    if op is not None:
        out["op"] = op
        out["operand"] = operand
    return out, None


def validate_slot(
    raw: Any, grid: dict[str, Any], *, what: str
) -> tuple[dict[str, Any] | None, str | None]:
    """A slot: a label and a datum. Both required, neither invented.

    The label may be typed or read from a cell; the datum must come from the
    file. That asymmetry is the point — a heading is the user's words, a number
    is the file's.
    """
    if not isinstance(raw, dict):
        return None, f"{what}: maydon bo'sh"

    value, reject = validate_source(raw.get("value"), grid, allow=SINGLE_ACTIONS, what=f"{what} qiymati")
    if value is None:
        return None, reject

    label_raw = raw.get("label")
    label: dict[str, Any]
    if isinstance(label_raw, dict) and label_raw.get("mode") == "ref":
        # A heading is one cell. A range would be several headings pretending
        # to be one, so `cell` is the only action offered here.
        source, reject = validate_source(
            label_raw.get("source"), grid, allow=("cell",), what=f"{what} nomi"
        )
        if source is None:
            return None, reject
        label = {"mode": "ref", "source": source}
    else:
        text = str((label_raw or {}).get("text") or "").strip() if isinstance(label_raw, dict) else ""
        if not text:
            return None, f"{what}: nom kiritilmagan"
        label = {"mode": "text", "text": text}

    return {
        "label": label,
        "value": value,
        "color": str(raw.get("color") or ""),
        "unit": _unit(raw.get("unit")),
    }, None


def _validate_slot_grid(
    raw: Any, grid: dict[str, Any], *, kind: str, index: int, rejects: list[str]
) -> dict[str, Any] | None:
    """banner — a cols x rows grid of slots.

    Tables left this function when they stopped being a slot grid; see
    _validate_table. Every slot here carries its own label.
    """
    if not isinstance(raw, dict):
        return None
    what = f"{kind} #{index + 1}"

    try:
        cols = int(raw.get("cols") or 0)
        rows = int(raw.get("rows") or 0)
    except (TypeError, ValueError):
        rejects.append(f"{what}: o'lcham noto'g'ri")
        return None
    if not (1 <= cols <= MAX_GRID_COLS and 1 <= rows <= MAX_GRID_ROWS):
        rejects.append(
            f"{what}: o'lcham 1..{MAX_GRID_COLS} ustun va 1..{MAX_GRID_ROWS} "
            "qator bo'lishi kerak"
        )
        return None

    raw_slots = raw.get("slots")
    if not isinstance(raw_slots, list) or len(raw_slots) != cols * rows:
        rejects.append(f"{what}: {cols}x{rows} uchun {cols * rows} ta maydon kerak")
        return None

    slots: list[dict[str, Any]] = []
    for i, slot_raw in enumerate(raw_slots):
        slot, reject = validate_slot(slot_raw, grid, what=f"{what}, {i + 1}-maydon")
        if slot is None:
            # One unusable slot drops the whole element: a banner with a hole
            # in it reads as a number that happens to be missing, not as a
            # definition that was never finished.
            rejects.append(reject or f"{what}: {i + 1}-maydon to'ldirilmagan")
            return None
        slots.append(slot)

    out: dict[str, Any] = {
        "title": str(raw.get("title") or "").strip(),
        "cols": cols,
        "rows": rows,
        "slots": slots,
    }
    direction = raw.get("direction")
    if direction in ("best", "worst"):
        out["direction"] = direction
    return out


def _ref_height(ref: str) -> int:
    """How many VALUES a ref yields — every cell of every part.

    Not rows. A header row selected across D3:O3 is one row and twelve values,
    and counting it as one is what let a table pair twelve names against five
    figures without a word.
    """
    return ref_size(ref)


def _validate_table(
    raw: Any, grid: dict[str, Any], *, kind: str, index: int, rejects: list[str]
) -> dict[str, Any] | None:
    """Mini jadval — a list of COLUMNS, each with its own range and action.

    The shape Jamshid asked for: the user names the columns and nothing else.
    How many rows the table has is not a question anyone is asked, because the
    answer is already in the file — an average is one row, a top-N is N rows,
    a whole range is as many rows as were dragged.

    TWO RULES KEEP THE ROWS HONEST, and both exist because the alternative
    renders perfectly while being wrong:

    1. A ROW-SELECTING column — a ranking or a filter — decides which rows of
       the file survive, and every other column shows those same rows, so the
       name and the figure in one line always come from one line of the file.
       Two of them would each demand a different set, so a table holds at most
       one. (A ranking also reorders; a filter keeps the file's order.)

    2. When one is present, every whole-range column must span the same number
       of rows as it. The rows are paired by position inside the range, so
       ranges of different heights would pair row 1 of one with row 1 of the
       other while they sit on different lines of the sheet.
    """
    if not isinstance(raw, dict):
        return None
    what = f"{kind} #{index + 1}"

    raw_columns = raw.get("columns")
    if not isinstance(raw_columns, list) or not raw_columns:
        if raw.get("slots") is not None:
            # The cols x rows slot grid this element used to be. There is no
            # faithful conversion — each slot carried its own range, while a
            # column now carries one range for the whole column — so it is
            # dropped by name rather than reshaped into something the user
            # never drew.
            rejects.append(f"{what}: eski shakldagi jadval — qaytadan tuzing")
        else:
            rejects.append(f"{what}: ustun qo'shilmagan")
        return None
    if len(raw_columns) > MAX_TABLE_COLS:
        rejects.append(f"{what}: ustunlar soni {MAX_TABLE_COLS} tadan oshmasligi kerak")
        return None

    columns: list[dict[str, Any]] = []
    for i, raw_column in enumerate(raw_columns):
        col_what = f"{what}, {i + 1}-ustun"
        if not isinstance(raw_column, dict):
            rejects.append(f"{col_what}: to'ldirilmagan")
            return None
        # A heading is the user's words and a column has exactly one, so it is
        # typed here rather than read from a cell.
        label = str(raw_column.get("label") or "").strip()
        if not label:
            rejects.append(f"{col_what}: nom kiritilmagan")
            return None
        source, reject = validate_source(
            raw_column.get("source"), grid, allow=TABLE_ACTIONS, what=f"{col_what} («{label}»)"
        )
        if source is None:
            rejects.append(reject or f"{col_what}: oraliq tanlanmagan")
            return None
        columns.append({
            "label": label,
            "source": source,
            "color": str(raw_column.get("color") or ""),
            "unit": _unit(raw_column.get("unit")),
        })

    driver_at = [
        i for i, column in enumerate(columns)
        if column["source"]["action"] in ROW_SELECTING
    ]
    if len(driver_at) > 1:
        names = ", ".join(f"«{columns[i]['label']}»" for i in driver_at)
        rejects.append(
            f"{what}: bitta jadvalda faqat bitta qator tanlovchi ustun (reyting "
            f"yoki filtr) bo'lishi mumkin ({names}) — har biri o'z qatorlar "
            "to'plamini talab qiladi"
        )
        return None

    if driver_at:
        driver = columns[driver_at[0]]
        driver_height = _ref_height(driver["source"]["ref"])
        for column in columns:
            if column["source"]["action"] != LIST_ACTION:
                continue
            height = _ref_height(column["source"]["ref"])
            if height != driver_height:
                rejects.append(
                    f"{what}: «{column['label']}» ustunida {height} ta qiymat, "
                    f"qator tanlovchi ustun «{driver['label']}» esa "
                    f"{driver_height} tasidan tanlaydi. Qatorlar o'rni bo'yicha "
                    "juftlanadi, shuning uchun oraliqlar teng bo'lishi kerak"
                )
                return None

    out: dict[str, Any] = {
        "title": str(raw.get("title") or "").strip(),
        "columns": columns,
    }
    direction = raw.get("direction")
    out["direction"] = direction if direction in ("best", "worst") else "best"
    return out


def _validate_highlight(
    raw: Any, grid: dict[str, Any], *, index: int, rejects: list[str]
) -> dict[str, Any] | None:
    """Eng yaxshi/past — the only element that holds a list."""
    if not isinstance(raw, dict):
        return None
    what = f"Eng yaxshi/past #{index + 1}"

    # The names range is read as is — one label per row — which is neither an
    # aggregate nor a single cell, hence its own action.
    names, reject = validate_source(
        raw.get("names"), grid, allow=(LIST_ACTION,), what=f"{what} nomlari")
    if names is None:
        rejects.append(reject or f"{what}: nomlar oralig'i tanlanmagan")
        return None

    values, reject = validate_source(
        raw.get("values"), grid, allow=RANKING_ACTIONS, what=f"{what} qiymatlari")
    if values is None:
        rejects.append(reject or f"{what}: reyting amalini tanlang (eng past yoki eng yuqori)")
        return None

    # The two ranges are zipped value by value, so a mismatch would pair the
    # wrong district with the wrong figure — and the result reads perfectly.
    n_rows = ref_size(names["ref"])
    v_rows = ref_size(values["ref"])
    if n_rows != v_rows:
        rejects.append(
            f"{what}: nomlar ({n_rows} qator) va qiymatlar "
            f"({v_rows} qator) soni mos kelmaydi"
        )
        return None

    return {
        "title": str(raw.get("title") or "").strip(),
        "names": names,
        "values": values,
        "direction": "worst" if values["action"] == "bottom" else "best",
        "limit": values["limit"],
        "color": str(raw.get("color") or ""),
        # One unit for the whole element: a ranking is one range of figures,
        # unlike a banner where every slot is its own kind of number.
        "unit": _unit(raw.get("unit")),
    }


def validate_spec(raw: Any, grid: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """(spec, rejected reasons). Cleans the definition against this file.

    A block that no longer resolves is dropped and the reason returned, so the
    user can be told which element stopped working and why — rather than
    finding a dashboard that renders but is missing a figure.
    """
    rejects: list[str] = []
    spec = empty_spec()

    if not isinstance(raw, dict) or not (grid.get("sheets") or []):
        return spec, rejects

    for i, item in enumerate(raw.get("banners") or []):
        banner = _validate_slot_grid(item, grid, kind="Banner", index=i, rejects=rejects)
        if banner is None:
            continue
        mini_raw = (item or {}).get("mini_table")
        if mini_raw:
            # «Banner uchun jadval» IS a table, and it is drawn by the same
            # renderer, so it is built the same way.
            mini = _validate_table(
                mini_raw, grid, kind=f"Banner #{i + 1} jadvali", index=0, rejects=rejects
            )
            if mini is not None:
                banner["mini_table"] = mini
        spec["banners"].append(banner)

    for i, item in enumerate(raw.get("kpis") or []):
        if not isinstance(item, dict):
            continue
        what = f"Ko'rsatkich #{i + 1}"
        slot, reject = validate_slot(item.get("slot"), grid, what=what)
        if slot is None:
            rejects.append(reject or f"{what}: to'ldirilmagan")
            continue
        spec["kpis"].append({"title": str(item.get("title") or "").strip(), "slot": slot})

    for i, item in enumerate(raw.get("tables") or []):
        table = _validate_table(item, grid, kind="Mini jadval", index=i, rejects=rejects)
        if table is not None:
            spec["tables"].append(table)

    for i, item in enumerate(raw.get("highlights") or []):
        highlight = _validate_highlight(item, grid, index=i, rejects=rejects)
        if highlight is not None:
            spec["highlights"].append(highlight)

    return spec, rejects


def is_empty(spec: Any) -> bool:
    if not isinstance(spec, dict):
        return True
    return not any(spec.get(key) for key in ("banners", "kpis", "tables", "highlights"))
