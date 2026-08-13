"""Excel → typed rows.

Deliberately forgiving: real hokimiyat spreadsheets have merged title banners,
blank spacer rows and stray notes under the table. The parser therefore hunts
for the header row instead of assuming row 1, and stops at the first fully
blank row after data starts.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook

#: Rows kept in the DB payload. Charts aggregate server-side, so this only
#: bounds what the AI sees and what a future drill-down could show.
MAX_ROWS = 5000
#: How far down we hunt for a header row before giving up.
HEADER_SCAN_LIMIT = 25


class ExcelParseError(Exception):
    """Sheet could not be understood — message is shown to the uploader."""


#: Share of non-empty cells that must parse as numbers for a column to count
#: as numeric. Real sheets sprinkle "-", "yo'q" and notes through number
#: columns; demanding 100% would demote them to text and kill every chart.
NUMERIC_RATIO = 0.7


def _cell_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


def normalize_header(text: str) -> str:
    """Collapse newlines/repeated spaces — Excel headers are full of both.

    "Reja\\n(mln so'm)" and "Reja  (mln so'm)" must land on one canonical name,
    otherwise the AI's column reference never matches.
    """
    return re.sub(r"\s+", " ", str(text)).strip()


def coerce_number(value: Any) -> float | None:
    """Parse a cell that *means* a number even when Excel stored it as text.

    Handles thin/non-breaking space thousand separators, comma decimals,
    percent signs and parenthesised negatives — all common in hokimiyat sheets.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = text.rstrip("%").strip()
    # Strip every flavour of thousands separator Excel emits.
    for space in (" ", " ", " ", " ", "'"):
        text = text.replace(space, "")
    # "1,5" is a decimal comma; "1,234.5" is a thousands comma.
    if "," in text and "." in text:
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    if not text or text in {"-", "."}:
        return None

    try:
        result = float(text)
    except ValueError:
        return None
    return -result if negative else result


def _is_blank(row: tuple) -> bool:
    return all(_cell_value(c) is None for c in row)


def _filled_width(row: tuple) -> int:
    """Index of the last non-empty cell — the row's right edge."""
    return max((i + 1 for i, c in enumerate(row) if _cell_value(c) is not None), default=0)


def _looks_like_header(row: tuple) -> bool:
    """A header row is mostly non-empty text and has ≥2 distinct labels.

    Two extra guards, both learned from real hokimiyat forms:

      • a date is NOT a label. Forms carry a lone «20.02.2026» banner over the
        table and its ISO string used to count as text — the banner won as the
        header row, the real header became data row 1 and the sheet came out
        with one row and «Ustun N» columns;
      • the row must be at least half filled between its first and last cell.
        A two-cell banner spread across ten columns is not a header; a merged
        header («Sanoat ko'rsatkichlari» over four columns) still is.
    """
    values = [_cell_value(c) for c in row]
    labels = [v for v in values if isinstance(v, str) and not _is_isoish(v)]
    if len(labels) < 2:
        return False
    # Reject rows that are mostly numbers — that is data, not a header.
    numeric = [v for v in values if isinstance(v, (int, float))]
    if len(labels) <= len(numeric):
        return False
    filled = sum(1 for v in values if v is not None)
    return filled * 2 >= _filled_width(row)


#: Placeholders that mean "no value" in Uzbek spreadsheets. Counting them as
#: text would demote an otherwise numeric column and kill its charts.
_BLANKS = {"-", "--", "—", "–", "n/a", "na", "yo'q", "yoq", "нет", "х", "x"}


def _infer_type(values: list[Any]) -> str:
    seen = [
        v for v in values
        if v is not None and not (isinstance(v, str) and v.strip().casefold() in _BLANKS)
    ]
    if not seen:
        return "text"
    # Dates first — ISO strings would also fail coerce_number, so order matters.
    dated = sum(1 for v in seen if isinstance(v, str) and _is_isoish(v))
    if dated / len(seen) >= NUMERIC_RATIO:
        return "date"
    numeric = sum(1 for v in seen if coerce_number(v) is not None)
    if numeric / len(seen) >= NUMERIC_RATIO:
        return "number"
    return "text"


def _is_isoish(value: str) -> bool:
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def _dedupe(names: list[str]) -> list[str]:
    out: list[str] = []
    seen: dict[str, int] = {}
    for name in names:
        if name in seen:
            seen[name] += 1
            out.append(f"{name} ({seen[name]})")
        else:
            seen[name] = 0
            out.append(name)
    return out


#: Sarlavha ikki qatorga bo'linganda, ikkinchi qator shuncha qator ichidan
#: qidiriladi. Orada bo'sh qatorlar turadi: birlashtirilgan sarlavha bir necha
#: qator balandlikda bo'lsa, `openpyxl` oradagilarni bo'sh qilib beradi.
_SUB_HEADER_SCAN = 6

#: Jadval ichidagi bo'sh qator uni tugatmaydi. Hokimlik formalarida «Жами»
#: qatoridan keyin bitta bo'sh qator qo'yiladi va undan keyin tumanlar
#: boshlanadi — ilgari birinchi bo'sh qatorda o'qish to'xtab, jadvalning
#: hammasi yo'qolardi. Ketma-ket shuncha bo'sh qatordan keyingina to'xtaydi.
_MAX_BLANK_GAP = 3


#: Sarlavha ko'pi bilan shuncha QO'SHIMCHA qatordan iborat bo'lishi mumkin
#: (ya'ni jami 1 + 3 = 4 pog'ona). Hokimlik formalarida uch pog'ona odatiy:
#: «Саноат» → «Режа / Факт» → «млрд сўм / %». Ilgari faqat bittasi olinardi va
#: uchinchi pog'ona birinchi MA'LUMOT qatori bo'lib qolardi — ustunlar esa
#: bir-biridan farq qilmay, LLM ularni ajrata olmasdi.
_MAX_SUB_HEADERS = 3


def _sub_headers(raw: list[tuple], header_idx: int) -> tuple[int | None, list[tuple]]:
    """Ko'p pog'onali sarlavhaning QOLGAN qatorlari.

    Har bir pog'ona uchun `_sub_header` bilan bir xil qat'iy shartlar
    qo'llanadi, shuning uchun oddiy jadvalning birinchi ma'lumot qatori
    sarlavhaga qo'shilib ketmaydi. Qaytadi: oxirgi sarlavha qatorining
    indeksi va topilgan qatorlar ro'yxati (yuqoridan pastga).
    """
    rows: list[tuple] = []
    last_idx: int | None = None
    cursor = header_idx
    for _ in range(_MAX_SUB_HEADERS):
        idx, row = _sub_header(raw, cursor)
        if idx is None or row is None:
            break
        rows.append(row)
        last_idx = idx
        cursor = idx
    return last_idx, rows


def _sub_header(raw: list[tuple], header_idx: int) -> tuple[int | None, tuple | None]:
    """Ikki qatorli (birlashtirilgan) sarlavhaning ikkinchi qatori.

    Hokimlik formalarida yuqori qator birlashtirilgan sarlavha
    («Саноат кўрсаткичлари»), pastki qator esa uning ustunlari
    («Ҳажми», «ўсиш, %»). `openpyxl` birlashtirilgan katakning faqat chap
    yuqori qiymatini beradi, qolgani `None` bo'lib keladi — shuning uchun
    ilgari ustunlar «Ustun 6», «Ustun 7» deb nomlanardi va LLM ularni
    tanimasdi, pastki sarlavha esa birinchi MA'LUMOT qatori bo'lib qolardi.

    Uch shart birga bajarilganda qo'llanadi, aks holda oddiy jadvalning
    birinchi MA'LUMOT qatori sarlavha deb yutib yuborilardi:
      • qator butunlay matn (raqam yo'q);
      • kamida ikkita katak to'lgan (bitta katak — o'lchov birligi yoki izoh);
      • to'lgan kataklarning kamida bittasi yuqori qator BO'SH qoldirgan
        ustunda, ya'ni birlashtirilgan sarlavhaning ostida.
    """
    header = raw[header_idx]
    for offset in range(1, _SUB_HEADER_SCAN + 1):
        idx = header_idx + offset
        if idx >= len(raw):
            return None, None
        row = raw[idx]
        width = max(_filled_width(header), _filled_width(row))
        values = [_cell_value(row[i]) if i < len(row) else None for i in range(width)]
        filled = [v for v in values if v is not None]
        if not filled:
            continue  # birlashtirilgan katak ostidagi bo'sh qator
        if not all(isinstance(v, str) and coerce_number(v) is None for v in filled):
            return None, None  # raqam bor — ma'lumot boshlandi
        under_gap = any(
            values[i] is not None and (i >= len(header) or _cell_value(header[i]) is None)
            for i in range(width)
        )
        if len(filled) >= 2 and under_gap:
            return idx, row
    return None, None


def _header_names(header: tuple, subs: tuple | list[tuple] | None, width: int) -> list[str]:
    """Ustun nomlari. Ko'p pog'onali sarlavhada «Yuqori · O'rta · Pastki».

    HAR BIR pog'onaning bo'sh kataklari o'sha pog'onadagi oldingi nom bilan
    to'ldiriladi: Excelda bu birlashtirilgan katakning davomi degani. Ilgari
    to'ldirish faqat yuqori qatorga qo'llanardi, shuning uchun uch pog'onali
    formada o'rta pog'ona («Режа»/«Факт») faqat birinchi ustunga tegib,
    qolganlari nomsiz qolardi.

    `subs` bitta qator ham, ro'yxat ham bo'lishi mumkin — eski chaqiruvlar
    (va testlar) o'zgarishsiz ishlayveradi.
    """
    if subs is None:
        levels: list[tuple] = []
    elif isinstance(subs, list):
        levels = subs
    else:
        levels = [subs]

    def _raw_level(row: tuple) -> list[str | None]:
        return [
            normalize_header(_cell_value(row[i]))
            if i < len(row) and _cell_value(row[i]) is not None
            else None
            for i in range(width)
        ]

    raw_levels = [_raw_level(header), *(_raw_level(row) for row in levels)]

    # Birlashtirilgan katakning davomini oldingi nom bilan to'ldiramiz, LEKIN
    # yuqoriroq pog'ona yangi guruh boshlagan joyda to'ldirish UZILADI.
    # Aks holda «Sanoat · Reja · %» dagi «%» qo'shni «Qishloq» guruhiga ham
    # o'tib ketardi: Excel birlashtirish chegarasini bermaydi, yangi ota-nom
    # esa aynan o'sha chegarani bildiradi.
    #
    # Bir qatorli sarlavhada to'ldirish umuman qilinmaydi: oddiy jadvalda
    # bo'sh ustun nomi haqiqatan bo'sh, oldingisining davomi emas.
    filled: list[list[str | None]] = []
    for depth, level in enumerate(raw_levels):
        if depth == 0 and len(raw_levels) == 1:
            filled.append(level)
            continue
        out: list[str | None] = []
        carry: str | None = None
        for i in range(width):
            if depth > 0 and any(raw_levels[up][i] is not None for up in range(depth)):
                carry = None  # yuqorida yangi guruh boshlandi
            if level[i] is not None:
                carry = level[i]
            out.append(carry)
        filled.append(out)

    top_level, sub_levels = filled[0], filled[1:]

    names: list[str] = []
    for i in range(width):
        parts: list[str] = []
        for level in (top_level, *sub_levels):
            value = level[i]
            # Takrorni qo'shmaymiz: «Режа · Режа» emas, «Режа».
            if value and (not parts or parts[-1] != value):
                parts.append(value)
        names.append(" · ".join(parts) if parts else f"Ustun {i + 1}")
    return names


def _parse_rows(
    sheet_name: str, raw: list[tuple], number_formats: list[tuple] | None = None
) -> dict[str, Any]:
    """Bitta varaqning xom qatorlaridan typed jadval yasaydi.

    `parse_excel` va `parse_workbook` ikkalasi ham shu funksiyani chaqiradi —
    sarlavhani topish, ustun turini aniqlash qoidalari bitta joyda qoladi.
    """
    if not raw:
        raise ExcelParseError("Varaq bo'sh")

    header_idx = next(
        (i for i, row in enumerate(raw[:HEADER_SCAN_LIMIT]) if _looks_like_header(row)),
        None,
    )
    if header_idx is None:
        raise ExcelParseError(
            "Jadval sarlavhasi topilmadi — birinchi qatorda ustun nomlari bo'lishi kerak"
        )

    header = raw[header_idx]
    sub_idx, subs = _sub_headers(raw, header_idx)
    # Trailing empty header cells mark the right edge of the table. Ko'p
    # pog'onali sarlavhada chekka ustun faqat pastki qatorlarda bo'lishi mumkin.
    width = max(_filled_width(header), *(_filled_width(s) for s in subs), 0)
    names = _dedupe(_header_names(header, subs, width))

    rows: list[dict[str, Any]] = []
    truncated = False
    blank_streak = 0
    data_start = (sub_idx if sub_idx is not None else header_idx) + 1
    for row in raw[data_start:]:
        if _is_blank(row):
            blank_streak += 1
            if rows and blank_streak >= _MAX_BLANK_GAP:
                break  # jadval tugadi (bitta bo'sh qator — faqat ajratgich)
            continue
        blank_streak = 0
        if len(rows) >= MAX_ROWS:
            truncated = True
            break
        rows.append({
            names[i]: _cell_value(row[i]) if i < len(row) else None
            for i in range(width)
        })

    if not rows:
        raise ExcelParseError("Jadvalda ma'lumot qatori topilmadi")

    columns = []
    for index, name in enumerate(names):
        formats = [
            row[index]
            for row in (number_formats or [])[data_start:data_start + len(rows)]
            if index < len(row) and row[index]
        ]
        columns.append({
            "name": name,
            "type": _infer_type([r.get(name) for r in rows]),
            # Excel foiz katagida 1.08 saqlanadi, ekranda esa 108% turadi.
            # Bu belgi keyin dashboard formatteriga uzatiladi.
            "percent_format": any("%" in str(fmt) for fmt in formats),
        })

    return {
        "sheet_name": sheet_name,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }


#: `openpyxl` diapazon (`ref`/`sqref`) uchun kutadigan shakl.
_REF_PATTERN = re.compile(
    r"^[$]?[A-Za-z]{1,3}[$]?\d+(:[$]?[A-Za-z]{1,3}[$]?\d*)?$"
    r"|^[A-Za-z]{1,3}:[A-Za-z]{1,3}$"
)

#: Ichida yaroqsiz diapazon uchraydigan teglar. Ular faqat filtr/tekshiruv
#: sozlamasi — katak QIYMATIGA aloqasi yo'q, shuning uchun butunlay olib
#: tashlanadi.
_REF_TAGS = (("autoFilter", "ref"), ("dataValidation", "sqref"), ("conditionalFormatting", "sqref"))

#: `.xls` (OLE2) fayl imzosi. `openpyxl` faqat `.xlsx` o'qiydi.
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def repair_xlsx(data: bytes) -> bytes | None:
    """Varaq XML'idan `openpyxl` rad etadigan diapazonlarni olib tashlaydi.

    Hokimlik fayllarida `<autoFilter ref="125:65536">` uchraydi — faqat qator
    ko'rsatilgan diapazon. `openpyxl` uni `ValueError` bilan rad etadi va bu
    xato `iter_rows()` ichida, ya'ni fayl ochilgandan KEYIN chiqadi, shuning
    uchun butun so'rov 500 bilan tugardi.

    Hech narsa tuzatilmasa `None` qaytadi — chaqiruvchi asl xatoni ko'rsatadi.
    """
    try:
        src = zipfile.ZipFile(io.BytesIO(data))
    except Exception:  # noqa: BLE001 — zip emas: tuzatadigan narsa yo'q
        return None

    changed = False
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            blob = src.read(info.filename)
            if info.filename.startswith("xl/worksheets/") and info.filename.endswith(".xml"):
                xml = blob.decode("utf-8", "replace")
                fixed = xml
                for tag, attr in _REF_TAGS:
                    drop = lambda m: "" if not _REF_PATTERN.match(m.group(1)) else m.group(0)  # noqa: E731
                    fixed = re.sub(rf'<{tag} {attr}="([^"]*)"\s*/>', drop, fixed)
                    fixed = re.sub(
                        rf'<{tag} {attr}="([^"]*)"\s*>.*?</{tag}>', drop, fixed, flags=re.S
                    )
                if fixed != xml:
                    changed = True
                    blob = fixed.encode("utf-8")
            dst.writestr(info, blob)
    src.close()
    return buffer.getvalue() if changed else None


def _open_workbook(data: bytes):
    if data[:8] == _OLE2_MAGIC:
        raise ExcelParseError(
            "Fayl eski .xls formatida — Excelda «Farqli saqlash → .xlsx» qiling"
        )
    try:
        return load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises a zoo of exceptions
        raise ExcelParseError(f"Excel faylni o'qib bo'lmadi: {exc}") from exc


def _sheet_rows(data: bytes, limit: int | None) -> list[tuple[str, Any, Any]]:
    """Visible varaqlar: [(nom, xom qatorlar YOKI xato)].

    Bitta varaqning nosozligi qolganini yiqitmaydi — ilgari `iter_rows()`
    ichidagi istalgan xato butun faylni (va so'rovni) yiqitardi.
    Hidden/veryHidden varaqlar yordamchi hisob-kitob uchun; foydalanuvchi
    ko'rmaydigan ma'lumot dashboardga ham, AI promtiga ham kirmaydi.
    """
    wb = _open_workbook(data)
    try:
        out: list[tuple[str, Any, Any]] = []
        visible = [ws for ws in wb.worksheets if ws.sheet_state == "visible"]
        for ws in visible[:limit] if limit else visible:
            try:
                values = list(ws.iter_rows(values_only=True))
                formats = [tuple(cell.number_format for cell in row) for row in ws.iter_rows()]
                out.append((ws.title, values, formats))
            except Exception as exc:  # noqa: BLE001 — buzuq varaq faqat o'zini yiqitadi
                out.append((ws.title, exc, None))
        return out
    finally:
        wb.close()


def _read_raw(data: bytes, limit: int | None = None) -> list[tuple[str, Any, Any]]:
    """Varaqlar, kerak bo'lsa fayl bir marta tuzatilib qayta o'qilgan holda."""
    sheets = _sheet_rows(data, limit)
    if any(isinstance(rows, Exception) for _, rows, _ in sheets):
        repaired = repair_xlsx(data)
        if repaired is not None:
            sheets = _sheet_rows(repaired, limit)
    return sheets


def parse_excel(data: bytes) -> dict[str, Any]:
    """Return {sheet_name, columns, rows, row_count, truncated}.

    `rows` are dicts keyed by column name so downstream code never depends on
    positional indexes.
    """
    readable = [
        (title, rows, formats)
        for title, rows, formats in _read_raw(data)
        if not isinstance(rows, Exception)
    ]
    if not readable:
        raise ExcelParseError("Excel faylni o'qib bo'lmadi: varaqlar buzuq")

    # Eng katta O'QILADIGAN jadval. Ba'zi real fayllarda eng katta varaq
    # hisob-kitob uchun yordamchi matritsa bo'ladi (masalan «ishlash
    # (report)»): unda yuzlab ustun bor, lekin normal jadval sarlavhasi yo'q.
    # Oldingi `max(...)` aynan o'shani tanlab, qolgan 20 ta to'g'ri varaq
    # turgan bo'lsa ham butun faylni yiqitardi. Endi kattadan kichikka sinab,
    # `_parse_rows` qabul qilgan birinchi varaqni olamiz.
    ordered = sorted(
        readable,
        key=lambda item: len(item[1]) * max((len(r) for r in item[1]), default=0),
        reverse=True,
    )
    errors: list[str] = []
    for title, raw, formats in ordered:
        if not raw:
            errors.append(f'"{title}": varaq bo\'sh')
            continue
        try:
            return _parse_rows(title, raw, formats)
        except ExcelParseError as exc:
            errors.append(f'"{title}": {exc}')

    detail = "; ".join(errors[:3])
    raise ExcelParseError(
        f"Excel faylda o'qiladigan jadval topilmadi{f': {detail}' if detail else ''}"
    )


#: Ko'pi bilan shuncha VISIBLE varaq o'qiladi. Hidden yordamchi varaqlar bu
#: limitga ham kirmaydi va dashboard/AI'ga uzatilmaydi.
MAX_SHEETS = 50


def parse_workbook(data: bytes) -> dict[str, Any]:
    """HAMMA visible varaq: {sheets: [...], sheet_names: [...], skipped: [...]}.

    NEGA KERAK: `parse_excel` faqat eng katta varaqni oladi. To'rt varaqli
    faylda «3-varaqdagi ma'lumotdan foydalan» degan ko'rsatma shuning uchun
    bajarilmasdi — o'sha varaq umuman o'qilmagan bo'lardi. Dashboard endi
    varaqni nomi bo'yicha tanlaydi, ya'ni visible varaqlar qo'lda bo'lishi shart.

    Sarlavhasi yoki ma'lumoti yo'q varaqlar (muqova, ko'rsatma varag'i) —
    va endi XML'i buzuq varaqlar ham — `skipped` ro'yxatiga tushadi va butun
    faylni yiqitmaydi.
    """
    sheets: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for title, raw, formats in _read_raw(data, MAX_SHEETS):
        if isinstance(raw, Exception):
            skipped.append({"sheet_name": title, "reason": f"varaq o'qilmadi: {raw}"})
            continue
        try:
            sheets.append(_parse_rows(title, raw, formats))
        except ExcelParseError as exc:
            skipped.append({"sheet_name": title, "reason": str(exc)})

    if not sheets:
        reason = skipped[0]["reason"] if skipped else "Excel faylda varaq yo'q"
        raise ExcelParseError(reason)

    return {
        "sheets": sheets,
        "sheet_names": [s["sheet_name"] for s in sheets],
        "skipped": skipped,
    }
