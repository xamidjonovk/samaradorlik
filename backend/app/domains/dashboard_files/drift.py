"""Did the file change shape under a saved layout?

THE PROBLEM THIS EXISTS FOR, stated plainly because it is invisible in
production. The layout persists across periods and addresses cells by
COORDINATE, while upload validation deliberately tolerates a different number
of rows — districts get added, and that must not be rejected.

Put those two together. In March the user drags over B5:B12, twelve districts.
In April two more districts appear and the file is two rows longer. The
fingerprint still matches: same sheets, same headers. The saved layout still
says B5:B12. Two districts drop out of every figure that range feeds.

Nothing raises. No cell is missing. The dashboard renders completely and shows
a smaller number than the truth. There is no symptom to notice.

WHAT THIS DOES, per Jamshid's decision: warn and ask, never guess. A file of
the same shape recomputes silently — the common case, and the product's
auto-update property depends on it. A file of a different shape marks the
submission as needing review and names the ranges that are affected, and the
user confirms or adjusts before anything can be approved.

WHAT IT DELIBERATELY DOES NOT DO: auto-extend a range to cover the new rows.
That guesses intent. A range that stopped short of the last row on purpose —
excluding the «Jami» total, say — would be silently widened to include it, and
every figure it feeds would jump. Being helpful here would reintroduce exactly
the class of silent wrongness the whole check exists to prevent.
"""
from __future__ import annotations

from typing import Any

from app.domains.dashboard_files.fingerprint import row_counts
from app.domains.dashboard_files.grid import parse_parts


def _refs_of_source(source: Any) -> list[tuple[str, str]]:
    if not isinstance(source, dict):
        return []
    sheet, ref = source.get("sheet"), source.get("ref")
    return [(str(sheet), str(ref))] if sheet and ref else []


def _refs_of_slot(slot: Any) -> list[tuple[str, str]]:
    if not isinstance(slot, dict):
        return []
    out = _refs_of_source(slot.get("value"))
    label = slot.get("label")
    if isinstance(label, dict) and label.get("mode") == "ref":
        out += _refs_of_source(label.get("source"))
    return out


def _refs_of_table(table: Any) -> list[tuple[str, str]]:
    """A table's ranges live one per COLUMN, not one per slot.

    They are the ranges most exposed to drift: a column is usually the whole
    district list, which is precisely what grows when a district is added.
    """
    if not isinstance(table, dict):
        return []
    out: list[tuple[str, str]] = []
    for column in table.get("columns") or []:
        out += _refs_of_source((column or {}).get("source"))
    return out


def spec_refs(spec: Any) -> list[tuple[str, str]]:
    """Every (sheet, ref) the layout reads, in no particular order."""
    if not isinstance(spec, dict):
        return []
    out: list[tuple[str, str]] = []

    for banner in spec.get("banners") or []:
        for slot in (banner or {}).get("slots") or []:
            out += _refs_of_slot(slot)
        out += _refs_of_table((banner or {}).get("mini_table"))

    for kpi in spec.get("kpis") or []:
        out += _refs_of_slot((kpi or {}).get("slot"))

    for table in spec.get("tables") or []:
        out += _refs_of_table(table)

    for highlight in spec.get("highlights") or []:
        out += _refs_of_source((highlight or {}).get("names"))
        out += _refs_of_source((highlight or {}).get("values"))

    return out


def changed_sheets(template_fp: dict[str, Any], uploaded_fp: dict[str, Any]) -> dict[str, tuple[int, int]]:
    """{sheet: (was, now)} for sheets whose data-row count moved."""
    was, now = row_counts(template_fp), row_counts(uploaded_fp)
    return {
        name: (count, now[name])
        for name, count in was.items()
        if name in now and now[name] != count
    }


def check(
    spec: Any, template_fp: dict[str, Any], uploaded_fp: dict[str, Any]
) -> dict[str, Any]:
    """Whether this file can be recomputed under this layout unattended.

    Returns {drifted, sheets, affected, message}. `affected` lists the refs
    that read a sheet whose shape moved — the ones the user has to look at.
    Multi-row ranges only: a single cell is where it was, and flagging it
    would bury the ranges that actually matter in noise.
    """
    sheets = changed_sheets(template_fp, uploaded_fp)
    if not sheets:
        return {"drifted": False, "sheets": {}, "affected": [], "message": ""}

    affected: list[dict[str, Any]] = []
    for sheet, ref in spec_refs(spec):
        if sheet not in sheets:
            continue
        try:
            parts = parse_parts(ref)
        except Exception:  # noqa: BLE001 — a malformed ref is validate_spec's problem
            continue
        # A union counts every part: "B5,B7,B11" reads three rows and is just
        # as exposed to a file that grew as "B5:B11" is.
        rows = sum(r2 - r1 + 1 for r1, _, r2, _ in parts)
        if rows > 1:
            affected.append({"sheet": sheet, "ref": ref, "rows": rows})

    parts = [
        f'"{sheet}" varag\'ida {was} qator edi, endi {now}'
        for sheet, (was, now) in sorted(sheets.items())
    ]
    message = (
        "Fayl tuzilishi o'zgargan: " + "; ".join(parts) + ". "
        "Saqlangan dashboard eski kataklarga qarab turibdi — yangi qatorlar "
        "hisobga olinmasligi mumkin. Oraliqlarni tekshiring."
    )
    return {"drifted": True, "sheets": sheets, "affected": affected, "message": message}
