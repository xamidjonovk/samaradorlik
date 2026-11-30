"""What survived the removal of the LLM dashboard builder.

This file used to be 3827 lines, and most of it existed to talk to a model:
the prompt builders, the JSON extraction and repair, the prompt-fidelity
checks, fallback_spec, edit_block, merge_specs and generate_spec itself. The
dashboard is now built by hand — the user picks cells in a rendered copy of
their own sheet — so all of that is gone.

Three things were deliberately NOT thrown out with it.

`skipped_note` — one line saying a sheet could not be read. It matters MORE in
the new flow than it did in the old one: the admin confirms that the rendered
grid matches the file, and a sheet that silently came through empty is exactly
what that step exists to catch.

`as_workbook` and `_default_sheet` — the shape helpers the note depends on.

The Cyrillic matching markers below, with their warning intact. They are no
longer APPLIED automatically: the old code used them to exclude «Жами» rows
from sums it had chosen itself, and the user now drags the range by hand, so
quietly dropping part of a deliberate selection would be its own kind of lie
(see compute.py). They stay because the editor warns with them — a range that
swallows a total row doubles the user's own figures, and the knowledge of
which words mean "total" in these spreadsheets is expensive and easy to lose.
"""
from __future__ import annotations

from typing import Any


# ⚠ CYRILLIC LITERALS BELOW ARE DATA, NOT UI COPY — DO NOT TRANSLATE OR DELETE
# =============================================================================
# This product is Uzbek-only, and every string a user ever SEES is Uzbek Latin.
# The Cyrillic in this file is different in kind: жами, режа, амалда, фоиз,
# умумий, вилояти, «Ҳудуд номи», and the Russian итого/всего/общий are MATCHING
# PATTERNS for the headers and total rows of the spreadsheets employees upload.
# Most hokimiyat workbooks are still typed in Cyrillic, and some carry Russian
# summary rows.
#
# Deleting them does not "clean up the language" — it silently corrupts numbers:
# a workbook whose last row reads «Жами» stops being recognised as a total row,
# gets summed together with the districts, and every KPI on the dashboard comes
# out roughly double. Nothing errors. The dashboard just lies.
#
# Verified during the extraction: a test sheet with a «Жами» row produces
# Режа = 450 (the three districts) and not 900. If that ever flips, look here.
#
# Any future Uzbek-only / de-Cyrillisation pass MUST skip this file and
# components/reports/DashboardSpecEditor.tsx, which carries the same patterns
# for the client-side column inference. See CLAUDE.md, "Uzbek-only".
# =============================================================================

#: oxirgi qator deyarli har doim shulardan biri bo'ladi, va u tumanlar bilan
#: bir qatorda solishtirilsa diagramma ma'nosini yo'qotadi: «Toshkent
#: viloyati» bitta tumandan o'nlab marta katta chiqadi.
#: Lotin va KIRILL yozuvi birga: hokimlik jadvallarining ko'pi kirill.
#: Faqat lotincha ro'yxat «Жами» qatorini ushlamasdi va u KPI yig'indisini
#: ikki barobar oshirib yuborardi.
_TOTAL_MARKERS = (
    "jami", "jami:", "umumiy", "hammasi", "yakuni", "yakun",
    "viloyat bo'yicha", "viloyati bo'yicha", "respublika", "jami hisobda",
    "жами", "жами:", "умумий", "ҳаммаси", "хаммаси", "якуни", "якун",
    "жами ҳисобда", "вилоят бўйича", "вилояти бўйича", "республика",
    "итого", "всего", "общий", "total", "sum",
)

#: «... viloyati» / «... вилояти» — tumanlar orasidagi viloyat yig'indisi.
_REGION_SUFFIXES = ("viloyati", "viloyat", "вилояти", "вилоят")


def as_workbook(parsed: dict[str, Any]) -> dict[str, Any]:
    """Bitta varaqli `parse_excel` natijasini ham, `parse_workbook` ni ham
    bir xil ko'rinishga keltiradi: {"sheets": [...]}.

    Shu tufayli eski yozilgan chaqiruvlar (bitta varaq) ishlayveradi va
    modulning qolgan qismi faqat bitta shakl bilan ishlaydi.
    """
    if not parsed:
        return {"sheets": []}
    if parsed.get("sheets"):
        return parsed
    return {"sheets": [parsed]}


def _default_sheet(workbook: dict[str, Any]) -> dict[str, Any] | None:
    """Varaq ko'rsatilmaganda ishlatiladigan varaq — eng ko'p ma'lumotlisi.

    «Eng kattasi» qoidasi `excel._pick_sheet` bilan bir xil mantiqda: muqova
    yoki ko'rsatma varag'i odatda kichkina bo'ladi.
    """
    sheets = workbook.get("sheets") or []
    if not sheets:
        return None
    return max(sheets, key=lambda s: (s.get("row_count") or 0) * len(s.get("columns") or []))


def skipped_note(workbook: dict[str, Any]) -> str:
    """O'qib bo'lmagan varaqlar haqida bir qatorli ogohlantirish, yoki "".

    `parse_workbook` sarlavhasi topilmagan varaqni jimgina `skipped` ga
    qo'yardi va u hech qayerda ko'rinmasdi. Natijada «Hududlar varag'idan ol»
    degan ko'rsatma bajarilmay, dashboard boshqa varaqdan qurilardi va
    foydalanuvchi sababini bilmasdi. Endi bu matn ham promtga, ham
    foydalanuvchiga ko'rsatiladigan xatoga qo'shiladi.
    """
    skipped = workbook.get("skipped") or []
    if not skipped:
        return ""
    parts = "; ".join(
        f'"{s.get("sheet_name")}" ({s.get("reason")})' for s in skipped[:6]
    )
    return f"\nO'QIB BO'LMAGAN VARAQLAR (ulardan blok QURMA): {parts}"
