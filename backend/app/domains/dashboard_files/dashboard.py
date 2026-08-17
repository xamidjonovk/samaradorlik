"""Excel + promt → dashboard: ko'rsatkichlar, eng yaxshi/past ro'yxatlar, diagrammalar.

`analysis.py` shu faylning matnli xulosasini yozadi, bu modul esa uni RAQAMLAR
bilan ko'rsatadi.

ASOSIY QOIDA — `data_reports/analysis.py` bilan bir xil: LLM faqat NIMANI
ko'rsatishni tanlaydi (qaysi varaq, qaysi ustun, qanday jamlash, qanday
nomlash). Raqamning o'zi HAR DOIM shu yerda, jadval qatorlaridan hisoblanadi.
Shuning uchun modelning «o'ylab topgan» raqami dashboardga tusha olmaydi,
o'ylab topgan ustun yoki varaq nomi esa tekshiruvda tushib qoladi.

HAMMA VARAQ o'qiladi (`excel.parse_workbook`). Ilgari faqat eng katta varaq
o'qilardi va «3-varaqdagi ma'lumotni ol» degan ko'rsatma bajarilmasdi: o'sha
varaq umuman ko'rilmagan bo'lardi. Endi har bir blok o'z varag'ini nomi
bo'yicha ko'rsatadi, ko'rsatilmasa — asosiy varaq ishlatiladi.

Ikki bosqich ataylab ajratilgan:

  `generate_spec()` — LLM (yoki zaxira qoida) bilan SPEC tuziladi. Spec — bu
      dashboardning ta'rifi: qaysi varaqning qaysi ustunidan qanday blok chiqadi.
  `compute()`       — spec + jadval → ko'rsatiladigan raqamlar. LLM'siz, tez.

Nega ajratilgan: admin topshiriq yaratayotganda shablon fayl bo'yicha spec bir
marta tuziladi va u tahrirlanib saqlanadi (`DashboardItem.dashboard_spec`).
Keyin xodim har safar yangi fayl yuklaganda faqat `compute()` ishlaydi — ya'ni
dashboard avtomatik yangilanadi, ko'rinishi esa davrdan davrga o'zgarmaydi.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

from pydantic_core import from_json

from app.domains.data_reports.excel import coerce_number, normalize_header
from app.shared.openai_client import OpenAIAPIError, complete

logger = logging.getLogger(__name__)

#: Jamlash usullari. `count` — qatorlar soni, raqamli ustun talab qilmaydi.
#: `first`/`last` — jamlash emas, AYNAN bitta qatorning qiymatini olish.
#: Ular `row_column`/`row_value` bilan birga ishlatiladi: «Tuman = Chirchiq
#: qatoridagi Fakt» degan ko'rsatkich shunday quriladi. Ilgari faqat
#: yig'indi/o'rtacha/max/min bor edi va aniq katakni ko'rsatishning iloji
#: yo'q edi.
AGGREGATES = {"sum", "avg", "max", "min", "count", "first", "last"}

#: Blok ranglari. Front shu nomlarni o'z palitrasiga bog'laydi.
TONES = {"primary", "success", "warning", "danger", "info"}

#: Diagramma turlari. `bar` — vertikal ustunli, `hbar` — gorizontal
#: ustunli (hudud/tuman nomlari uzun bo'lganda o'qishga qulay).
CHART_TYPES = {"bar", "hbar", "line", "area", "pie"}

TABLE_DIRECTIONS = {"best", "worst", "ascending_green", "descending_red"}
TABLE_DESCENDING_DIRECTIONS = {"best", "descending_red"}
TABLE_DIFFERENCE_COLUMN = "__difference__"

#: Dashboard tartibli qolishi uchun 16 ta ko'rsatkich yetarli; oldingi 8 ta
#: limit KPI/ticket ko'rsatkichlarini kesib qo'yardi.
MAX_KPIS = 16

#: Davr bo'yicha yig'ma bannerlar. Odatda yil boshidan, oylik va kunlik — 3 ta.
MAX_BANNERS = 12
MAX_BANNER_SECTORS = 20
MAX_BANNER_REGIONS = 100

#: «Eng yaxshi / eng past» bloklari va har biridagi qatorlar soni.
MAX_HIGHLIGHTS = 4
MAX_HIGHLIGHT_ROWS = 5
#: Admin blokdagi qatorlar sonini shu oraliqda o'zgartira oladi.
MIN_HIGHLIGHT_ROWS = 2
HIGHLIGHT_ROWS_CEILING = 10

#: Erkin matnli izoh bloklari (admin yozadi, jadvaldan olinmaydi).
MAX_NOTES = 4

#: «Mini jadval» bloklari — tanlangan Excel ustunlaridan iborat oddiy jadval.
#: «Eng yaxshi/eng past» ro'yxatidan farqi: u BITTA raqamni ko'rsatadi, bu esa
#: bir qatorda bir nechta ustunni yonma-yon beradi.
# Bir dashboardda promptda so'ralgan bir nechta mini-jadvallarni saqlashga
# yetarli yuqori texnik chegara; oldingi 4 ta limit foydalanuvchi so'rovini
# kesib qo'yardi.
MAX_TABLES = 20
MAX_TABLE_ROWS = 5
MIN_TABLE_ROWS = 1
# Promptda so'ralgan qatorlar sonini amaliy ma'lumot hajmiga qadar chiqarish.
# Bu qiymat xavfsizlik uchun juda yuqori texnik chegara, odatiy dashboardni
# 4/5 qator bilan sun'iy ravishda kesmaydi.
TABLE_ROWS_CEILING = 1000
#: Bitta jadvaldagi ustunlar (nomlar ustuni bilan birga). Undan ortig'i
#: telefonda gorizontal siljitishsiz umuman o'qilmaydi.
MAX_TABLE_COLUMNS = 6

#: Diagrammalar soni va bittasidagi ustunlar (seriyalar).
MAX_CHARTS = 6
MAX_SERIES = 5
#: Bir diagrammadagi kategoriyalar. Undan ortig'i o'qilmaydi, shuning uchun
#: eng yiriklari qoladi, qolgani «Boshqalar» bo'lib yig'iladi.
MAX_CATEGORIES = 24

#: LLM'ga beriladigan namuna qatorlar (har varaq uchun).
SAMPLE_ROWS = 8

#: Ko'rsatmada diagramma so'ralganini bildiradigan so'zlar (lotin va kirill).
#: Shu so'zlar bo'lsa-yu, model `charts` ni bo'sh qaytarsa — qayta so'raladi.
_CHART_WORDS = re.compile(
    r"diagramm|grafik|chart|dinamik|ustunli|doiraviy|chiziqli|maydonli|"
    r"gistogramma|диаграмм|график|динамик",
    re.IGNORECASE,
)

#: Ko'rsatmada MINI JADVAL so'ralganini bildiradigan so'zlar. `charts` bilan
#: bir xil sabab: so'ralgan-u berilmagan blok jimgina yo'qolib ketmasin, model
#: aynan shuni so'rab qayta chaqirilsin.
#: ATAYLAB tor: yolg'iz «jadval» so'zi deyarli har bir promtda uchraydi
#: («jadvaldan ol», «jadvalning 2-varag'i») va uni ushlash har safar keraksiz
#: ikkinchi LLM chaqiruviga olib kelardi.
_TABLE_WORDS = re.compile(
    r"mini jadval|jadval ko'rinish|jadval korinish|jadval shakl|"
    r"reja.{0,20}amalda|amalda.{0,20}reja|bajarilish foiz|foiz bo'yicha|"
    r"мини жадвал|жадвал кўриниш|режа.{0,20}амалда|прогноз.{0,20}факт",
    re.IGNORECASE,
)

_BANNER_WORDS = re.compile(
    r"banner|expandable|ochiladigan|ёйиладиган|соҳалар кесими|sohalar kesimi|"
    r"davr ko.?rsatkich|давр кўрсаткич",
    re.IGNORECASE,
)


def _mentioned_sheet_names(text: str, sheets: list[dict[str, Any]]) -> list[str]:
    """Promptda ALOHIDA tilga olingan visible varaq nomlari.

    `июль` boshqa nomlarning ichida ham bor (`январь-июль`, `бир кунда июль`).
    Oddiy substring uchalasini birdan belgilardi. Uzun nomlar avval topilib,
    ularning oralig'i maskalanadi; keyin qisqa nom faqat promptdagi o'zining
    alohida uchrashuvidan olinadi. Excel nomidagi bir/necha bo'sh joy teng.
    """
    remaining = text.casefold()
    found: set[str] = set()
    ordered = sorted(
        (str(sheet.get("sheet_name") or "") for sheet in sheets),
        key=lambda name: len(name.strip()),
        reverse=True,
    )
    for original in ordered:
        clean = original.strip()
        if not clean:
            continue
        parts = [re.escape(part) for part in re.split(r"\s+", clean.casefold()) if part]
        pattern = re.compile(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)")
        matches = list(pattern.finditer(remaining))
        if not matches:
            continue
        found.add(original)
        chars = list(remaining)
        for match in matches:
            chars[match.start():match.end()] = " " * (match.end() - match.start())
        remaining = "".join(chars)
    return [sheet["sheet_name"] for sheet in sheets if sheet.get("sheet_name") in found]


def _match_text(value: Any) -> str:
    """Excel nomlarini prompt bilan katta-kichik harf va bo'shliqsiz solishtirish."""
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _prompt_has_name(prompt: str, value: Any) -> bool:
    """Promptdagi alohida Excel nomini topadi; qisman so'z mosligini olmaydi."""
    candidate = _match_text(value)
    if len(candidate) < 3:
        return False
    parts = [re.escape(part) for part in candidate.split()]
    return bool(re.search(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)", prompt.casefold()))


def _prompt_evidence(text: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Promptda AYNAN aytilgan, Excelda bor dalillar.

    Bu faqat real nomlar uchun ishlaydi: umumiy tabiiy til ko'rsatmasi avvalgi
    AI tanlov oqimida qoladi, lekin "Chirchiq", "E ustun" kabi aniq talab
    modelning xohishiga tashlab qo'yilmaydi.
    """
    workbook = as_workbook(parsed)
    sheets = workbook.get("sheets") or []
    mentioned_sheets = _mentioned_sheet_names(text, sheets)
    sheet_scope = set(mentioned_sheets)
    evidence: dict[str, Any] = {"sheets": mentioned_sheets, "columns": {}, "rows": {}}

    # «E, F va G ustunlar» ni ham haqiqiy ustun nomlariga aylantiramiz.
    letters: set[str] = set()
    for match in re.finditer(
        r"\b([A-Z](?:\s*,\s*[A-Z])*(?:\s+(?:va|and)\s+[A-Z])?)\s+ustun(?:lari|larni|ni)?\b",
        text,
        re.IGNORECASE,
    ):
        letters.update(re.findall(r"[A-Z]", match.group(1).upper()))

    for sheet in sheets:
        sheet_name = str(sheet.get("sheet_name") or "")
        columns = sheet.get("columns") or []
        in_scope = not sheet_scope or sheet_name in sheet_scope
        # Varaq aytilgan bo'lsa, ustun va qator dalillari faqat o'sha
        # varaq(lar)dan olinadi. Aks holda barcha varaqlarda uchraydigan
        # ``JAMI``/``Reja`` bitta so'rovdan soxta majburiy talablar yasardi.
        selected_columns = [
            str(column.get("name") or "")
            for index, column in enumerate(columns)
            if str(column.get("name") or "")
            and in_scope
            and (
                _prompt_has_name(text, column.get("name"))
                or (bool(sheet_scope) and _column_letter(index) in letters)
            )
        ]
        if selected_columns:
            evidence["columns"][sheet_name] = selected_columns

        if not in_scope:
            continue
        label_column = _first_text_column(sheet)
        if not label_column:
            continue
        values: list[str] = []
        seen: set[str] = set()
        for row in sheet.get("rows") or []:
            value = str(row.get(label_column) or "").strip()
            key = _match_text(value)
            if key and key not in seen and _prompt_has_name(text, value):
                seen.add(key)
                values.append(value)
        if values:
            evidence["rows"][sheet_name] = {"column": label_column, "values": values}
    return evidence


def _prompt_evidence_block(evidence: dict[str, Any]) -> str:
    """Model uchun kichik, lekin tekshiriladigan majburiy kontekst."""
    lines: list[str] = []
    if evidence.get("sheets"):
        lines.append("Varaqlar: " + ", ".join(f'\"{name}\"' for name in evidence["sheets"]))
    for sheet, columns in (evidence.get("columns") or {}).items():
        lines.append(f'\"{sheet}\" ustunlari: ' + ", ".join(f'\"{name}\"' for name in columns))
    for sheet, row_data in (evidence.get("rows") or {}).items():
        values = ", ".join(f'\"{name}\"' for name in row_data["values"])
        lines.append(f'\"{sheet}\".\"{row_data["column"]}\" qatorlari: {values}')
    if not lines:
        return ""
    return (
        "PROMPTDAGI MAJBURIY MA'LUMOTLAR (Excelda topilgan):\n- "
        + "\n- ".join(lines)
        + "\nBu nomlarning har birini so'ralgan blokda AYNAN ishlat. Aniq qatorni "
        "o'sha blokning qator tanlovida saqla: bannerda `total_row_value`/"
        "`row_value`, KPI'da `row_value`, mini jadvalda `include_rows`. Uni "
        "boshqa qator bilan almashtirma va faqat qator aytilgani uchun yangi "
        "mini jadval qo'shma.\n\n"
    )


_SYSTEM = """Sen hokimlik uchun ishlaydigan ma'lumot tahlilchisisan. Foydalanuvchi
Excel faylining VARAQLARI, ustunlari va namuna qatorlarini beradi. Vazifang —
FOYDALANUVCHI KO'RSATMASIDA aytilgan dashboardni tuzish.

FAQAT JSON qaytar, boshqa hech narsa yozma. Format:
{
  "banners": [
    {"title": "Davr ko'rsatkichi: Yanvar–iyul",
     "sheet": "varaq nomi",
     "sheets": ["varaq nomi", "qo'shimcha varaq nomi"],
     "total_row_column": "jami qatorini topadigan ustun",
     "total_row_value": "jami qatoridagi aniq qiymat",
     "plan_column": "umumiy reja ustuni",
     "fact_column": "umumiy amalda ustuni",
     "percent_column": "umumiy foiz ustuni",
     "columns": [
       {"key": "foiz", "label": "Foizda", "source": "excel",
        "sheet": "varaq nomi", "row_column": "jami qatori ustuni",
        "row_value": "JAMI", "column": "foiz ustuni",
        "calculation": "source", "unit": "%", "decimal_places": 1,
        "value_format": "auto"},
       {"key": "reja", "label": "Reja", "source": "excel",
        "sheet": "qo'shimcha varaq nomi", "row_column": "nom ustuni",
        "row_value": "Toshkent viloyati", "column": "reja ustuni",
        "calculation": "source", "unit": "ta", "decimal_places": 0,
        "value_format": "auto"},
       {"key": "farq", "label": "Farq", "calculation": "difference",
        "plan_column": "reja ustuni", "fact_column": "amalda ustuni",
        "unit": "ta", "decimal_places": 0, "value_format": "auto"}],
     "row_count": 1,
     "value_font_size": 26,
     "value_font_weight": "black",
     "label_position": "bottom",
     "label_font_size": 10,
     "sectors_title": "Sohalar kesimida",
     "sector_columns": ["foiz", "reja", "amalda"],
     "sectors": [
       {"label": "soha nomi", "sheet": "manba varaq nomi",
        "row_column": "jami qatori ustuni", "row_value": "jami qatori qiymati",
        "plan_column": "soha reja ustuni",
        "fact_column": "soha amalda ustuni", "percent_column": "soha foiz ustuni"}],
     "mini_table": {
       "title": "Foizi eng past hududlar", "sheet": "varaq nomi",
       "columns": [
         {"column": "hudud nomi", "label": "Hududlar nomi", "unit": ""},
         {"column": "jami foiz", "label": "Foizda", "unit": "%"},
         {"column": "jami reja", "label": "Reja", "unit": "ta"},
         {"column": "jami amalda", "label": "Amalda", "unit": "ta"},
         {"column": "__difference__", "calculation": "difference",
          "plan_column": "jami reja", "fact_column": "jami amalda",
          "label": "Farq", "unit": "ta"}],
       "sort_by": "__difference__", "direction": "worst", "aggregate": "sum",
       "limit": 10, "filters": [], "include_rows": [], "row_from": null, "row_to": null,
       "skip_totals": true},
     "unit": "ta"}
  ],
  "kpis": [
    {"label": "blok nomi (o'zbekcha, qisqa)",
     "sheet": "varaq nomi",
     "column": "ustun nomi",
     "aggregate": "sum|avg|max|min|count|first",
     "row_column": "(ixtiyoriy) qator tanlanadigan ustun",
     "row_value": "(ixtiyoriy) o'sha ustundagi qiymat",
     "unit": "so'm|ta|%|(bo'sh)",
     "decimal_places": null,
     "tone": "primary|success|warning|danger|info"}
  ],
  "highlights": [
    {"title": "blok sarlavhasi (masalan: Eng yaxshi hududlar)",
     "sheet": "varaq nomi",
     "category_column": "nom/hudud/toifa ustuni",
     "value_column": "o'lchanadigan ustun",
     "aggregate": "sum|avg|max|min|count",
     "direction": "best|worst",
     "row_from": null, "row_to": null, "skip_totals": true,
     "unit": "so'm|ta|%|(bo'sh)",
     "decimal_places": null}
  ],
  "charts": [
    {"title": "diagramma sarlavhasi",
     "sheet": "varaq nomi",
     "type": "bar|hbar|line|area|pie",
     "x_column": "kategoriya yoki sana ustuni",
     "y_columns": ["o'lchanadigan ustun", "..."],
     "aggregate": "sum|avg|max|min|count",
     "row_from": null, "row_to": null, "skip_totals": true,
     "unit": "so'm|ta|%|(bo'sh)",
     "decimal_places": null}
  ],
  "tables": [
    {"title": "jadval sarlavhasi (masalan: Eng yuqori 5 ta hudud)",
     "sheet": "varaq nomi",
     "columns": [
       {"column": "1-ustun — NOMLAR ustuni", "unit": "(bo'sh)", "decimal_places": null},
       {"column": "2-ustun", "unit": "so'm|ta|%|(bo'sh)", "decimal_places": null},
       {"column": "3-ustun", "unit": "so'm|ta|%|(bo'sh)", "decimal_places": null},
       {"column": "__difference__", "calculation": "difference",
        "plan_column": "reja ustuni", "fact_column": "amalda ustuni",
        "label": "Farq", "unit": "ta", "decimal_places": null}],
     "sort_by": "qaysi ustun bo'yicha tartiblanadi (yoki \"\" — jadvaldagi tartib)",
     "filters": [{"column": "filtr ustuni", "operator": "gt|gte|lt|lte|eq|ne|contains", "value": 100}],
     "include_rows": ["Exceldagi qator nomi", "..."],
     "direction": "best|worst|ascending_green|descending_red",
     "limit": 5,
     "drilldown": null yoki {
       "title": "ochiladigan bo'lim nomi",
       "mode": "rows|column_groups",
       "sheet": "ichki qatorlar varag'i",
       "parent_column": "asosiy qator nomi bilan bog'lovchi ustun",
       "columns": [
         {"column": "ichki qator NOMI ustuni", "unit": "(bo'sh)", "decimal_places": null},
         {"column": "ichki qiymat ustuni", "unit": "ta|%|so'm|(bo'sh)", "decimal_places": null}],
       "groups": [{"label": "soha/guruh nomi", "columns": [
         {"column": "shu guruhning reja ustuni", "label": "Reja"},
         {"column": "shu guruhning amalda ustuni", "label": "Amalda"},
         {"column": "shu guruhning foiz ustuni", "label": "Foizda"}]}],
       "sort_by": "yoki bo'sh satr", "aggregate": "sum|avg|max|min|count|first|last",
       "direction": "best|worst|ascending_green|descending_red", "limit": 20,
       "row_from": null, "row_to": null, "skip_totals": true},
     "row_from": null, "row_to": null, "skip_totals": true}
  ]
}

MAJBURIY qoidalar:
1. KO'RSATMAGA AYNAN AMAL QIL. Unda nima so'ralgan bo'lsa — o'sha bo'lsin:
   qaysi varaq, qaysi ustun, qanday taqqoslash, qanday diagramma. Ko'rsatmada
   aytilgan har bir talab uchun alohida blok ber.
2. Ko'rsatmada varaq nomi aytilgan bo'lsa (masalan "2-varaqdan ol",
   "Hududlar varag'i bo'yicha"), o'sha blokning `sheet` maydoniga AYNAN
   o'sha varaq nomini yoz. Aytilmagan bo'lsa ham `sheet` ni har doim to'ldir.
2a. `sheet` ga FAQAT «### VARAQ:» ro'yxatidagi nomni yoz — so'zma-so'z, xuddi
   shu yozilishda. Ko'rsatmadagi nom ro'yxatda BO'LMASA, unga eng yaqin
   varaqni tanla va boshqa nom TO'QIB CHIQARMA: mavjud bo'lmagan varaq nomi
   butun blokni yo'q qiladi. «O'QIB BO'LMAGAN VARAQLAR» ro'yxatidagi
   varaqdan blok qurma — ular umuman o'qilmagan.
3. Varaq va ustun nomlarini FAQAT quyidagi ro'yxatdan, AYNAN xuddi shu
   yozilishda ol. Nom to'qib chiqarma, qisqartirma, tarjima qilma.
3a. Ko'rsatmada ustun HARFI aytilsa («E, F, G, H ustunlarni ol»), ro'yxatdagi
   o'sha harfli ustunni top va uning TO'LIQ NOMINI yoz — javobda harf emas,
   nom bo'lishi kerak.
4. RAQAM YOZMA. Sen faqat qaysi ustundan qanday ko'rsatkich chiqishini
   aytasan; hisoblashni tizim o'zi bajaradi.
4a. QATOR HAM TO'QIMA. Javobingda `manual_value`, `source: "manual"`,
   `extra_rows` kabi RAQAM YOZILADIGAN maydonlar BO'LMASIN va yuqoridagi
   formatda ko'rsatilmagan maydon qo'shma. Mini jadval qatorlari faqat
   nomlar ustunidagi haqiqiy qiymatlardan chiqadi: jadvalda bo'lmagan
   hudud/tashkilotni qo'shma, yetishmayotgan raqamni taxmin qilma. Jadvalda
   3 ta qator bo'lsa jadval 3 qatorli bo'ladi — `limit` shunchaki yuqori
   chegara.
4aa. `PROMPTDAGI MAJBURIY MA'LUMOTLAR` qismi berilsa, undagi har bir varaq,
   ustun va qatorni SAQLA. Aniq qatorlar uchun mini jadvalning `include_rows`
   maydoniga qator nomlarini so'zma-so'z yoz; ular o'rniga top/bottom reyting
   yoki o'xshash qatorni qo'yma.
4b. BANNER (`banners`) — foydalanuvchi bitta davr uchun umumiy reja/amalda/
   foiz, ochiladigan sohalar kesimi va eng past hududlarni BIRGA so'rasa,
   aynan shu blokni ishlat. Har bir aytilgan varaq/davr uchun alohida banner
   ber. `total_row_column` + `total_row_value` viloyat/JAMI qatorini aniq
   topadi. `sectors` da har bir sohaning haqiqiy ustunlarini ber. Soha boshqa
   varaqdan olinsa `sheet`, `row_column`, `row_value` ni o'sha varaq bo'yicha
   to'ldir; shu varaqdan olinsa ham aniq yoz. Farq uchun
   Excel manba ustuni yozilmaydi: `columns` da `difference` ko'rsatiladi,
   tizim qiymatni `amalda - reja` qilib hisoblaydi. Banner so'ralgan
   ma'lumotni `kpis` yoki `tables` da takrorlama.
   `sectors_title` bilan ochiladigan bo'lim nomini berish mumkin; `sector_columns`
   bo'lsa unda faqat banner `columns[].key` dagi shu kalitlar ko'rinadi.
   `columns` bannerda ko'rinadigan 1..10 ta qiymatning AYNAN tartibidir.
   `row_count` ularni nechta gorizontal qatorga bo'lishini bildiradi: 1..4,
   default 1. Foydalanuvchi promtda qator sonini aytsa aynan o'shani ber.
   Har bir obyekt mustaqil: noyob `key`, foydalanuvchiga ko'rinadigan
   `label`, haqiqiy Excel `sheet`, `row_column`, `row_value`, `column`, `unit`,
   `decimal_places` va `value_format`. Bitta bannerda bir necha varaq aytilsa,
   ularni `sheets`ga jamla va har bir `columns[].sheet`da tegishli varaqni ber;
   har bir varaq uchun alohida banner yaratma.
   Oddiy qiymatda `calculation="source"`; farqda `calculation="difference"`,
   `plan_column` va `fact_column`ni ber. Nom yoki qiymatni o'ylab topma.
   `source="manual"` va `manual_value`ni AI HECH QACHON bermaydi — ular faqat
   foydalanuvchi tahrirlagichda qo'lda kiritishi uchun.
   `value_font_size` 14..64, `label_font_size` 8..24; `value_font_weight`
   `medium|semibold|bold|extrabold|black`, `label_position` `top|bottom`.
   `sectors` ixtiyoriy: foydalanuvchi sohalar kesimini so'ramasa bo'sh ro'yxat
   ber va bannerning o'zini baribir yarat. So'rasa har sectorning `values`
   obyektida banner `columns[].key` kalitlariga mos haqiqiy Excel ustunlarini
   ber. Banner ostidagi mini jadval so'ralgan bo'lsa `mini_table` ga oddiy
   `tables` blokining BARCHA maydonlarini aynan yoz; so'ralmagan bo'lsa null.
   `mini_table.filters` qiymat bo'yicha filtrlash: masalan foizi 100 dan
   balandlar uchun `[{"column":"foiz ustuni","operator":"gt","value":100}]`.
   Operatorlar: `gt|gte|lt|lte|eq|ne|contains`; bir nechta filtr AND bo'ladi.
   Banner, sohalar va mini jadval turli visible varaqlardan olinishi mumkin.
   Agar aytilgan ko'rsatkich ustuni varaqda HAQIQATAN bo'lmasa, o'sha `*_column`
   maydonini bo'sh satr qoldir; boshqa ustunni uning o'rniga yozma. Foiz ustuni
   bo'lmagan kunlik varaqda hududlar `region_fact_column` bo'yicha saralanadi.
5. `charts` — ko'rsatmada diagramma so'ralgan bo'lsa MAJBURIY. O'zbekcha
   atamalar: "chiziqli"/"dinamika"/"o'sish" → line; "ustunli"/"vertikal
   ustunli"/"gistogramma"/"taqqoslash" → bar; "gorizontal ustunli"/"yotiq
   ustunli"/"reyting" → hbar; "doiraviy"/"aylana"/"ulush"/"foiz taqsimoti"
   → pie; "maydonli"/"to'ldirilgan" → area.
5b. Nomlari uzun (hudud, tuman, tashkilot) 8 tadan ko'p qatorni taqqoslash
   so'ralsa — `bar` emas, `hbar` ol: vertikal ustunda bunday nomlar bir-biriga
   kirib ketadi.
5a. FAQAT SO'RALGAN DIAGRAMMANI BER. Ko'rsatmada diagramma so'ralmagan bo'lsa
   `charts` ni BO'SH massiv qoldir. So'ralgan bo'lsa ham — nechta so'ralgan
   bo'lsa shuncha, ortiqchasini «foydali bo'lar» deb qo'shma. Bir necha
   ustunni bitta diagrammada solishtirish so'ralsa, ularni AYNAN bitta
   diagrammaning `y_columns` iga jamla — har biriga alohida diagramma
   yasama.
6. `pie` uchun `y_columns` da faqat BITTA ustun bo'lsin.
7. `x_column` — odatda matn yoki sana ustuni; vaqt bo'yicha diagrammada
   albatta sana/oy ustuni.
8. `aggregate="count"` dan tashqari holatda o'lchanadigan ustunlar faqat
   RAQAMLI bo'lsin.
9. STANDART DASHBOARD = `kpis` + `tables`. Boshqacha aytilmagan bo'lsa AYNAN
   shu ikkisini ber: 3 tadan 6 tagacha `kpis`, va jadvalda reja/fakt juftligi
   bo'lsa 2 ta `tables` (biri "best", biri "worst"). Eng ko'p ishlatiladigani
   shu — «ko'rsatkich kartochkasi + mini jadval».
9d. JAVOBNI IXCHAM QIL: faqat so'ralgan bloklarni ber, Excel qatorlari yoki
   katak qiymatlarini JSONga hech qachon ko'chirma. Odatdagi so'rovda 6 tadan
   ko'p KPI, 2 tadan ko'p jadval, 2 tadan ko'p banner yoki diagramma yozma.
9c. `highlights` — FAQAT so'ralganda. U mini jadval ko'rsatadigan narsani
   kambag'alroq ko'rinishda takrorlaydi: bitta ustunli ro'yxat. Jadvalda
   ko'rsatiladigan bitta ustundan boshqa narsa bo'lmasagina `tables` o'rniga
   1-2 ta `highlights` ber.
9a. AYNAN BITTA QATOR so'ralsa (masalan «Chirchiq tumani bo'yicha fakt»,
   «Yanvar oyidagi tushum»), jamlama BERMA: `aggregate="first"` qil va
   `row_column` ga o'sha nom turgan ustunni («Tuman», «Oy»), `row_value` ga
   esa qiymatni («Chirchiq», «Yanvar») yoz. `row_value` ni jadvaldagi namuna
   qatorlardan AYNAN ko'chir.
9b. QATORLAR ORALIG'I. Jadvalda taqqoslanadigan qatorlar bilan bir qatorda
   YIG'INDI qatori ham bo'ladi («Жами», «Toshkent viloyati», «Умумий») yoki
   o'rtada sarlavha takrorlanadi («Ҳудуд номи»). Ularni taqqoslashga
   QO'SHMA: `skip_totals` ni `true` qoldir. Agar namuna qatorlardan aniq
   ko'rinsa (masalan ma'lumot 3-qatordan boshlanadi yoki oxirgi qator
   yig'indi), `row_from`/`row_to` bilan aniq oraliqni ko'rsat — ular 1 dan
   boshlanadi va ikki tomoni ham kiradi. Bilmasang null qoldir.
10. `tone` — ma'noga qarab: umumiy hajm "primary", yaxshi natija "success",
   ogohlantirish "warning", muammo "danger".
10a. `decimal_places` — verguldan keyingi xonalar soni (0 dan 6 gacha).
   Ko'rsatmada aniqlik aytilmagan bo'lsa `null` qoldir — tizim avtomatik
   formatlaydi. Mini jadvalda bu qiymat har bir `columns` obyektida alohida.
11. MINI JADVAL (`tables`) — dashboardning ASOSIY bloki, diagramma emas.
   Bu ODDIY jadval: `columns` da qaysi Excel ustunlari sanalgan bo'lsa,
   jadval AYNAN o'shalardan iborat bo'ladi. «Reja», «amalda», «foiz» kabi
   ajratilgan maydonlar YO'Q — ularning hammasi oddiy ustun.
11a. `columns` — ustun obyektlari ro'yxati, jadvalda ko'rinadigan TARTIBDA.
   Har bir obyektning `column` maydoniga ustun nomini, `unit` maydoniga FAQAT
   SHU USTUNNING o'lchov birligini yoz. BIRINCHISI — nomlar ustuni
   (hudud/tuman/tashkilot), uning `unit` qiymati odatda `(bo'sh)`. Qolganlari
   — o'sha nom bo'yicha ko'rsatiladigan ustunlar (2 tadan 5 tagacha). Nomlarni
   yuqoridagi ro'yxatdan AYNAN ko'chir. Birlik noma'lum bo'lsa `(bo'sh)` yoz.
11b. KO'RSATMADA QAYSI USTUNLAR AYTILGAN BO'LSA — O'SHALAR. «E, F, G
   ustunlarni ol» deyilsa o'sha harfli ustunlarning to'liq nomini yoz;
   «reja va amalda» deyilsa o'sha ikki ustun; hech narsa aytilmasa varaqning
   nomlar ustuni + eng muhim 2-4 raqamli ustuni.
11c. HECH NARSA HISOBLAMA va ustun TO'QIMA. Foiz kerak bo'lsa jadvalda foiz
   ustuni bo'lishi shart — u ham oddiy ustun sifatida `columns` ga yoziladi.
   Jadvalda bo'lmagan ustunni («bajarilish %») o'zingdan qo'shma.
11d. `sort_by` — `columns` dagi RAQAMLI ustunlardan biri, `direction` esa
   tartib va rangning AYNAN kombinatsiyasi: `best` — kattadan kichikka,
   yashil; `worst` — kichikdan kattaga, qizil; `ascending_green` — kichikdan
   kattaga, yashil; `descending_red` — kattadan kichikka, qizil. Foydalanuvchi
   tartib va rangni birga aytsa, aynan shu kombinatsiyaga mos qiymatni tanla.
   Tartib kerak bo'lmasa `sort_by` ni "" qoldir — jadvaldagi tartib qoladi.
   «Eng yaxshi va eng yomon N ta» so'ralsa IKKITA blok ber (best + worst),
   `limit` esa so'ralgan son (aytilmasa 5).
11e. `filters` — FAQAT ko'rsatmada filtr so'ralganda. Masalan «foizi 100% dan
   baland» → foiz ustuni, `operator="gt"`, `value=100`; «100% dan past yoki
   teng» → `lte`. Bir nechta shart bir vaqtda (AND) ishlaydi.
11f. Farq so'ralsa hisoblangan ustun qo'sh: `column="__difference__"`,
   `calculation="difference"`, `plan_column` va `fact_column` ga Exceldagi
   haqiqiy reja/amalda ustunlarini yoz. Qiymat `fact - plan` bo'ladi. Farq
   bo'yicha filter yoki tartiblash so'ralsa `filters[].column`/`sort_by` ga
   aynan `__difference__` yoz.
11g. MINI JADVAL QATORI OCHILADIGAN BO'LSA — FAQAT foydalanuvchi ichki
   qatorlar/sub-itemlar/tafsilotlar ochilishini so'raganda `drilldown` yoz,
   aks holda `null`. `parent_column` ichki qatorlar varag'idagi bog'lovchi
   ustun: uning qiymati asosiy jadvalning birinchi ustunidagi qator nomiga
   (masalan tuman nomiga) teng bo'ladi. `columns`ning BIRINCHISI ichki qator
   nomi (masalan soha), qolganlari ko'rsatiladigan haqiqiy Excel ustunlari.
   Ichki qatorlar boshqa visible varaqda bo'lishi mumkin. Ota yoki bola
   nomlarini va raqamlarni yozma — tizim shu mappinglar orqali fayldan oladi.
11h. Ichki elementlar ASOSIY QATORNING USTUN GURUHLARIDA bo'lsa (masalan
   bitta Nurafshon qatorida `I. Investitsiya · reja/amalda/foizda`,
   `II. Xizmat · reja/amalda/foizda`), `drilldown.mode="column_groups"` qil.
   `parent_column` asosiy hudud nomi ustuni bo'lsin. `groups`da har bir haqiqiy
   yuqori sarlavha uchun bitta obyekt ber; `label`ga soha sarlavhasini,
   `columns`ga FAQAT o'sha guruhning to'liq semantik reja/amalda/foiz ustun
   nomlarini yoz. Bu rejimda `columns` bo'sh bo'ladi. Ichki elementlar alohida
   qatorlarda bo'lsa esa `mode="rows"`, `groups=[]` ishlat.
   MUHIM: `mode="rows"`da `parent_column` bilan `columns[0].column` HECH
   QACHON bir xil bo'lmasin — aks holda hudud o'ziga child bo'lib qoladi.
   Bitta hudud qatorida sohalar ustun guruhlari bo'lsa, doim
   `mode="column_groups"`, `columns=[]` va to'ldirilgan `groups` yoz.
"""

_USER_TEMPLATE = """Fayl: {title}

VARAQLAR VA USTUNLAR (faqat shu nomlardan foydalan):
{sheets}
{skipped}

{summary}FOYDALANUVCHI KO'RSATMASI (eng muhim qism — shunga amal qil):
{admin_prompt}{user_prompt}{feedback}"""


# ── workbook normalizatsiyasi ───────────────────────────────────────────────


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


def _default_sheet(workbook: dict[str, Any]) -> dict[str, Any] | None:
    """Varaq ko'rsatilmaganda ishlatiladigan varaq — eng ko'p ma'lumotlisi.

    «Eng kattasi» qoidasi `excel._pick_sheet` bilan bir xil mantiqda: muqova
    yoki ko'rsatma varag'i odatda kichkina bo'ladi.
    """
    sheets = workbook.get("sheets") or []
    if not sheets:
        return None
    return max(sheets, key=lambda s: (s.get("row_count") or 0) * len(s.get("columns") or []))


def _sheet_resolver(workbook: dict[str, Any], *, strict: bool = False):
    """Varaq nomini haqiqiy varaqqa moslashtiradi.

    Model varaq nomini «2-varaq», «Hududlar » kabi yozishi mumkin, shuning
    uchun aynan moslik → normallashtirilgan moslik → ichki moslik → so'zlar
    kesishmasi → tartib raqami («2-varaq») bo'yicha qidiriladi.

    `strict=True` — nom BERILGAN-u topilmasa `None` qaytadi. Tekshiruv
    bosqichida aynan shu kerak: nomi aytilgan varaq topilmaganda jimgina
    boshqa varaqdan raqam olish — «falon varaqdan ol» degan ko'rsatmani
    bajarmaslikning eng yomon ko'rinishi, chunki dashboard to'ladi va xato
    ko'rinmaydi. `strict=False` (hisoblash bosqichi) — eski xatti-harakat:
    ta'rif allaqachon tekshirilgan, blokni yo'qotishning ma'nosi yo'q.
    """
    sheets = workbook.get("sheets") or []
    by_name = {s["sheet_name"]: s for s in sheets}
    folded = {normalize_header(s["sheet_name"]).casefold(): s for s in sheets}
    fallback = _default_sheet(workbook)

    def resolve(label: Any) -> dict[str, Any] | None:
        if not sheets:
            return None
        if not isinstance(label, str) or not label.strip():
            return fallback
        if label in by_name:
            return by_name[label]
        key = normalize_header(label).casefold()
        if key in folded:
            return folded[key]
        hits = [s for f, s in folded.items() if key and (key in f or f in key)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            # Bir nechta varaq mos keldi — eng uzun mos keluvchisi aniqrog'i
            # («Hududlar» so'rovi «Hududlar 2024» va «Hududlar» ga tushsa,
            # ikkinchisi tanlanadi). Ilgari bunday holat jimgina asosiy
            # varaqqa tushib ketardi.
            return min(
                hits,
                key=lambda s: abs(len(normalize_header(s["sheet_name"])) - len(key)),
            )
        # So'zlar kesishmasi — «Tumanlar kesimida» ↔ «Tumanlar bo'yicha».
        words = {w for w in re.split(r"\W+", key) if len(w) > 2}
        if words:
            scored = [
                (len(words & {w for w in re.split(r"\W+", f) if len(w) > 2}), s)
                for f, s in folded.items()
            ]
            best_score, best_sheet = max(scored, key=lambda p: p[0])
            if best_score:
                return best_sheet
        # «2-varaq» / «varaq 2» / «sheet 3» — tartib raqami bo'yicha.
        match = re.search(r"(\d+)", key)
        if match:
            idx = int(match.group(1)) - 1
            if 0 <= idx < len(sheets):
                return sheets[idx]
        return None if strict else fallback

    return resolve


def _column_resolver(sheet: dict[str, Any]):
    """LLM aytgan ustun nomini shu varaqning haqiqiy ustuniga moslashtiradi.

    Excel sarlavhalari o'lchov birligi va qator uzilishi bilan keladi
    ("Reja\\n(mln so'm)"), model esa uni tekislab qaytaradi — qat'iy
    solishtirish butun blokni yo'q qilardi.
    """
    names = [c["name"] for c in sheet.get("columns") or []]
    folded = {normalize_header(n).casefold(): n for n in names}

    def resolve(label: Any) -> str | None:
        if not isinstance(label, str):
            return None
        if label in names:
            return label
        key = normalize_header(label).casefold()
        if key in folded:
            return folded[key]
        hits = [orig for f, orig in folded.items() if key and (key in f or f in key)]
        return hits[0] if len(hits) == 1 else None

    return resolve


def _row_scope(item: dict[str, Any]) -> dict[str, Any]:
    """Blokning qator oralig'i — uch blok turida ham bir xil o'qiladi.

    `row_from`/`row_to` — 1 dan boshlanadigan, ikki tomoni kiradigan oraliq
    (bo'sh = chegara yo'q). `skip_totals` — «Jami»/«... viloyati» qatorlarini
    tashlab ketish, standart holatda YOQILGAN.
    """
    def _num(value: Any) -> int | None:
        try:
            n = int(value)
        except (TypeError, ValueError):
            return None
        return n if n > 0 else None

    return {
        "row_from": _num(item.get("row_from")),
        "row_to": _num(item.get("row_to")),
        "skip_totals": bool(item.get("skip_totals", True)),
    }


def _first_text_column(sheet: dict[str, Any]) -> str | None:
    """Varaqning birinchi matn ustuni — odatda hudud/tashkilot nomi turadi."""
    for col in sheet.get("columns") or []:
        if col.get("type") != "number":
            return col["name"]
    return None


def _numeric_names(sheet: dict[str, Any]) -> set[str]:
    return {c["name"] for c in sheet.get("columns") or [] if c["type"] == "number"}


def _label(raw: Any, fallback: str) -> str:
    """Ko'rinadigan ustun sarlavhasi.

    Bo'sh yoki namunadagi ko'rsatma matni («jadval sarlavhasidagi 1-ustun
    nomi») qaytsa — jadvalning o'z ustun nomiga tushadi. Model ba'zan JSON
    namunasidagi tavsifni aynan ko'chirib qo'yadi, va u jadval sarlavhasiga
    tushib qolsa ko'rinish buzilardi.
    """
    text = str(raw or "").strip()
    if not text or "ustun nomi" in text.casefold() or "sarlavhasidagi" in text.casefold():
        return fallback[:60]
    return text[:60]


def _clean_unit(raw: Any) -> str:
    unit = str(raw or "").strip()
    return "" if unit.lower() in {"(bo'sh)", "(bosh)", "none", "null"} else unit[:24]


def _decimal_places(raw: Any) -> int | None:
    """Kasr xonalari: bo'sh — avtomatik, aks holda xavfsiz 0..6 oralig'i."""
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return max(0, min(6, value))


def _value_format(raw: Any) -> str:
    """`raw` sonni Exceldagi saqlangan ko'rinishida qoldiradi."""
    return "raw" if raw == "raw" else "auto"


def _percent_mode(sheet: dict[str, Any], column: str) -> str:
    """Foiz ustuni 0.95 ko'rinishidami yoki 95 ko'rinishidami aniqlaydi.

    Excelning `%` formatini ustun qo'ymasdan ham ishonchli belgi deb olamiz.
    Aks holda faqat barcha qiymatlar [-1, 1] oralig'ida bo'lsa ulush deb
    hisoblaymiz; 108 kabi qiymat mavjud bo'lsa u foiz punktidir.
    """
    meta = next((c for c in sheet.get("columns") or [] if c.get("name") == column), {})
    if meta.get("percent_format"):
        return "fraction"
    values = [abs(n) for n in (coerce_number(row.get(column)) for row in sheet.get("rows") or []) if n is not None]
    return "fraction" if values and max(values) <= 1 else "points"


# ── spec tekshiruvi ─────────────────────────────────────────────────────────


def validate_spec(
    raw: Any, parsed: dict[str, Any], *, trusted: bool = True
) -> tuple[dict[str, Any], list[str]]:
    """(spec, rad etilganlar). Specni jadvalga nisbatan tozalaydi.

    Mavjud bo'lmagan ustunga tayangan blok tushib qoladi: to'liqmas dashboard —
    noto'g'ri raqam ko'rsatadigan dashboarddan yaxshiroq. Rad etish sabablari
    qaytariladi — ular LLM'ga ikkinchi urinishda ko'rsatiladi.

    `trusted=False` — ta'rifni LLM yozgan. Bunda RAQAM O'ZI YOZILADIGAN
    maydon (qo'lda kiritilgan KPI) tashlab yuboriladi: u faylda umuman yo'q
    raqamni dashboardga olib chiqadi va model «hisoblab» topgani haqiqiy
    ma'lumotdek ko'rinadi. Bu maydon ODAM uchun — tahrirlagichdan kelgan
    ta'rif `trusted=True` bilan o'tadi va qiymat joyida qoladi.
    """
    workbook = as_workbook(parsed)
    rejects: list[str] = []
    if not isinstance(raw, dict) or not (workbook.get("sheets") or []):
        return {"banners": [], "kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []}, rejects

    # strict: nomi aytilgan varaq topilmasa blok TUSHADI va sabab modelga
    # qaytariladi. Ilgari u jimgina asosiy varaqqa tushib ketardi — «3-varaqdan
    # ol» degan ko'rsatma bajarilmagani shundan edi, va natija to'g'ridek
    # ko'rinardi, chunki bloklar to'lgan bo'lardi.
    pick_sheet = _sheet_resolver(workbook, strict=True)
    known = ", ".join(s["sheet_name"] for s in workbook.get("sheets") or [])

    def _sheet_reject(item: dict[str, Any]) -> None:
        label = str(item.get("sheet") or "").strip()
        rejects.append(
            f'varaq "{label}" topilmadi — fayldagi varaqlar: {known}'
            if label
            else "varaq topilmadi"
        )

    banners: list[dict[str, Any]] = []
    for item in raw.get("banners") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            _sheet_reject(item)
            continue
        selected_sheet_names: list[str] = []
        for raw_sheet_name in item.get("sheets") or [sheet["sheet_name"]]:
            selected_sheet = pick_sheet(raw_sheet_name)
            if selected_sheet is None:
                _sheet_reject({"sheet": raw_sheet_name})
                continue
            if selected_sheet["sheet_name"] not in selected_sheet_names:
                selected_sheet_names.append(selected_sheet["sheet_name"])
        if sheet["sheet_name"] not in selected_sheet_names:
            selected_sheet_names.insert(0, sheet["sheet_name"])
        resolve = _column_resolver(sheet)
        numeric = _numeric_names(sheet)

        total_row_column = resolve(item.get("total_row_column"))
        raw_region_column = str(item.get("region_column") or "").strip()
        region_column = resolve(raw_region_column) if raw_region_column else ""
        def optional_column(name: str) -> str | None:
            raw_name = str(item.get(name) or "").strip()
            return resolve(raw_name) if raw_name else ""

        numeric_columns = {
            "plan_column": optional_column("plan_column"),
            "fact_column": optional_column("fact_column"),
            "percent_column": optional_column("percent_column"),
            "region_plan_column": optional_column("region_plan_column"),
            "region_fact_column": optional_column("region_fact_column"),
            "region_percent_column": optional_column("region_percent_column"),
        }
        default_banner_columns = [
            {"key": "percent", "label": "Foizda"},
            {"key": "plan", "label": "Reja"},
            {"key": "fact", "label": "Amalda"},
            {"key": "difference", "label": "Farq"},
        ]
        raw_banner_columns = item.get("columns")
        # Maydon eski saqlangan ta'riflarda yo'q. Faqat shunda avvalgi to'rtta
        # ustundan faylda haqiqatan manbasi borlarini tiklaymiz. Kunlik
        # hisobotda faqat `fact` bo'lishi odatiy; yo'q reja/foizni majburan
        # tekshirish butun bannerni tushirib yuborardi.
        if raw_banner_columns is None:
            raw_banner_columns = [
                column
                for column in default_banner_columns
                if (
                    column["key"] == "plan" and numeric_columns["plan_column"]
                    or column["key"] == "fact" and numeric_columns["fact_column"]
                    or column["key"] == "percent" and numeric_columns["percent_column"]
                    or column["key"] == "difference"
                    and numeric_columns["plan_column"]
                    and numeric_columns["fact_column"]
                )
            ]
        banner_columns: list[dict[str, Any]] = []
        seen_banner_keys: set[str] = set()
        banner_labels = {column["key"]: column["label"] for column in default_banner_columns}
        if isinstance(raw_banner_columns, list):
            for column_index, raw_column in enumerate(raw_banner_columns):
                if not isinstance(raw_column, dict):
                    continue
                key = str(raw_column.get("key") or f"value_{column_index + 1}").strip()[:80]
                if not key or key in seen_banner_keys:
                    continue
                label = str(raw_column.get("label") or banner_labels.get(key) or raw_column.get("column") or key).strip()
                if not label:
                    label = banner_labels.get(key) or f"Ustun {column_index + 1}"
                source = "manual" if raw_column.get("source") == "manual" else "excel"
                if source == "manual":
                    # AI jadvalda yo'q raqamni fakt sifatida yozolmaydi. Qo'lda
                    # kiritish faqat tahrirlagichdan kelgan trusted ta'rifda.
                    manual_value = coerce_number(raw_column.get("manual_value"))
                    if not trusted or manual_value is None:
                        rejects.append(f'"{label}" banner qo\'lda qiymati yaroqsiz')
                        continue
                    banner_columns.append({
                        "key": key,
                        "label": label[:60],
                        "source": "manual",
                        "manual_value": manual_value,
                        "unit": _clean_unit(raw_column.get("unit")),
                        "decimal_places": _decimal_places(raw_column.get("decimal_places")),
                        "value_format": _value_format(raw_column.get("value_format")),
                    })
                    seen_banner_keys.add(key)
                    if len(banner_columns) >= 10:
                        break
                    continue
                column_sheet = pick_sheet(raw_column.get("sheet") or sheet["sheet_name"])
                if column_sheet is None:
                    _sheet_reject(raw_column)
                    continue
                column_resolve = _column_resolver(column_sheet)
                column_numeric = _numeric_names(column_sheet)
                calculation = (
                    "difference"
                    if raw_column.get("calculation") == "difference" or key == "difference"
                    else "source"
                )
                legacy_source = {
                    "percent": numeric_columns["percent_column"],
                    "plan": numeric_columns["plan_column"],
                    "fact": numeric_columns["fact_column"],
                }.get(key, "")
                raw_source = str(raw_column.get("column") or legacy_source or "").strip()
                source_column = column_resolve(raw_source) if raw_source else ""
                raw_plan = str(raw_column.get("plan_column") or numeric_columns["plan_column"] or "").strip()
                raw_fact = str(raw_column.get("fact_column") or numeric_columns["fact_column"] or "").strip()
                plan_column = column_resolve(raw_plan) if raw_plan else ""
                fact_column = column_resolve(raw_fact) if raw_fact else ""
                mapped = [plan_column, fact_column] if calculation == "difference" else [source_column]
                raw_column_row = str(raw_column.get("row_column") or item.get("total_row_column") or "").strip()
                column_row = column_resolve(raw_column_row) if raw_column_row else ""
                column_row_value = str(raw_column.get("row_value") or item.get("total_row_value") or "").strip()
                if (
                    any(column is None or column not in column_numeric for column in mapped)
                    or column_row is None
                    or not column_row_value
                    or not _match_rows(column_sheet.get("rows") or [], column_row, column_row_value)
                ):
                    rejects.append(f'"{label}" banner qiymati uchun raqamli ustun topilmadi')
                    continue
                normalized_column = {
                    "key": key,
                    "label": label[:60],
                    "source": "excel",
                    "sheet": column_sheet["sheet_name"],
                    "row_column": column_row,
                    "row_value": column_row_value,
                    "column": source_column,
                    "calculation": calculation,
                    "plan_column": plan_column,
                    "fact_column": fact_column,
                    "unit": (
                        _clean_unit(raw_column.get("unit"))
                        if "unit" in raw_column
                        else "%" if key == "percent"
                        else _clean_unit(item.get("unit")) or "ta"
                    ),
                    "decimal_places": _decimal_places(raw_column.get("decimal_places")),
                    "value_format": _value_format(raw_column.get("value_format")),
                }
                if not any(
                    field in raw_column for field in (
                        "source", "sheet", "row_column", "row_value", "column",
                        "calculation", "plan_column", "fact_column",
                        "unit", "decimal_places", "value_format",
                    )
                ):
                    # Oldingi saqlangan to'rtta key/label formatini aynan
                    # saqlaymiz; compute baribir legacy manbani taniydi.
                    normalized_column = {"key": key, "label": label[:60]}
                banner_columns.append(normalized_column)
                seen_banner_keys.add(key)
                if len(banner_columns) >= 10:
                    break
        if not banner_columns:
            rejects.append(
                f'"{item.get("title") or "banner"}" uchun ko\'rinadigan ustunlar bo\'sh'
            )
            continue
        not_numeric = [
            value for value in numeric_columns.values()
            if value and value not in numeric
        ]
        total_row_value = str(item.get("total_row_value") or "").strip()
        total_metrics = [
            True if column.get("source") == "manual" else
            column.get("column") or column.get("plan_column") or column.get("fact_column") or {
                "percent": numeric_columns["percent_column"],
                "plan": numeric_columns["plan_column"],
                "fact": numeric_columns["fact_column"],
                "difference": numeric_columns["plan_column"] or numeric_columns["fact_column"],
            }.get(column.get("key"))
            for column in banner_columns
        ]
        region_metrics = [numeric_columns[name] for name in ("region_plan_column", "region_fact_column", "region_percent_column")]
        has_legacy_regions = bool(raw_region_column or any(region_metrics))
        requested_rank_by = str(item.get("rank_by") or "").strip().lower()
        if requested_rank_by not in {"percent", "plan", "fact", "difference"}:
            requested_rank_by = ""
        if (
            total_row_column is None or not total_row_value
            or not any(total_metrics)
            or (has_legacy_regions and (not region_column or not any(region_metrics)))
        ):
            rejects.append(
                f'"{item.get("title") or "banner"}" uchun qator/ustunlar to\'liq topilmadi'
            )
            continue
        if not _match_rows(sheet.get("rows") or [], total_row_column, total_row_value):
            rejects.append(
                f'banner jami qatori "{total_row_value}" topilmadi'
            )
            continue
        if not_numeric:
            rejects.append(f"bannerda raqamli emas: {', '.join(not_numeric)}")
            continue

        sectors: list[dict[str, str]] = []
        banner_column_keys = {str(column["key"]) for column in banner_columns}
        raw_sector_columns = item.get("sector_columns")
        sector_columns: list[str] | None = None
        if isinstance(raw_sector_columns, list):
            sector_columns = []
            for raw_key in raw_sector_columns:
                key = str(raw_key or "").strip()
                if key in banner_column_keys and key not in sector_columns:
                    sector_columns.append(key)
                if len(sector_columns) >= len(banner_columns):
                    break
        sector_failed = False
        raw_sectors = item.get("sectors") or []
        for sector in raw_sectors:
            if not isinstance(sector, dict):
                continue
            sector_sheet = pick_sheet(sector.get("sheet") or sheet["sheet_name"])
            if sector_sheet is None:
                _sheet_reject(sector)
                sector_failed = True
                continue
            sector_resolve = _column_resolver(sector_sheet)
            sector_numeric = _numeric_names(sector_sheet)
            raw_row_column = str(sector.get("row_column") or total_row_column).strip()
            row_column = sector_resolve(raw_row_column)
            row_value = str(sector.get("row_value") or total_row_value).strip()
            raw_sector_columns = [
                str(sector.get("plan_column") or "").strip(),
                str(sector.get("fact_column") or "").strip(),
                str(sector.get("percent_column") or "").strip(),
            ]
            plan, fact, percent = [sector_resolve(name) if name else "" for name in raw_sector_columns]
            raw_sector_values = sector.get("values") if isinstance(sector.get("values"), dict) else {}
            sector_values: dict[str, str] = {}
            for banner_column in banner_columns:
                key = banner_column["key"]
                if banner_column.get("calculation") == "difference":
                    continue
                fallback = {"plan": plan, "fact": fact, "percent": percent}.get(key, "")
                raw_value_column = str(raw_sector_values.get(key) or fallback or "").strip()
                value_column = sector_resolve(raw_value_column) if raw_value_column else ""
                if value_column is None or (value_column and value_column not in sector_numeric):
                    sector_failed = True
                    value_column = ""
                sector_values[key] = value_column
            has_sector_value = any(sector_values.values()) or any(
                column.get("calculation") == "difference" and plan and fact
                for column in banner_columns
            )
            if (
                not has_sector_value
                or row_column is None or not row_value
                or any(column is None for column in (plan, fact, percent))
                or any(column and column not in sector_numeric for column in (plan, fact, percent))
                or not _match_rows(sector_sheet.get("rows") or [], row_column, row_value)
            ):
                rejects.append(
                    f'"{sector.get("label") or "soha"}" banner ustunlari topilmadi'
                )
                sector_failed = True
                continue
            sectors.append({
                "label": str(sector.get("label") or plan)[:160],
                "sheet": sector_sheet["sheet_name"],
                "row_column": row_column,
                "row_value": row_value,
                "plan_column": plan,
                "fact_column": fact,
                "percent_column": percent,
                "values": sector_values,
            })
            if len(sectors) >= MAX_BANNER_SECTORS:
                break
        # Soha kesimi so'ralgan banner yarim ko'rinishda chiqmasin. Bitta
        # noto'g'ri soha butun blokni qayta so'rash uchun aniq signal beradi.
        if sector_failed:
            continue
        try:
            region_limit = int(item.get("region_limit") or 10)
        except (TypeError, ValueError):
            region_limit = 10
        mini_table = None
        if isinstance(item.get("mini_table"), dict):
            nested, nested_rejects = validate_spec(
                {"tables": [item["mini_table"]]}, parsed, trusted=trusted
            )
            rejects.extend(nested_rejects)
            mini_table = next(iter(nested.get("tables") or []), None)
            if mini_table is None:
                rejects.append(
                    f'"{item.get("title") or "banner"}" mini jadvali yaroqsiz'
                )
                continue

        def bounded_int(name: str, default: int, low: int, high: int) -> int:
            try:
                return max(low, min(high, int(item.get(name) or default)))
            except (TypeError, ValueError):
                return default

        banners.append({
            "title": str(item.get("title") or sheet["sheet_name"])[:160],
            "sheet": sheet["sheet_name"],
            "sheets": list(dict.fromkeys([
                *selected_sheet_names,
                *(column.get("sheet") for column in banner_columns if column.get("sheet")),
            ])),
            "total_row_column": total_row_column,
            "total_row_value": total_row_value,
            **numeric_columns,
            "columns": banner_columns,
            "row_count": bounded_int("row_count", 1, 1, 4),
            "value_font_size": bounded_int("value_font_size", 26, 14, 64),
            "value_font_weight": (
                item.get("value_font_weight")
                if item.get("value_font_weight") in {"medium", "semibold", "bold", "extrabold", "black"}
                else "black"
            ),
            "label_position": item.get("label_position") if item.get("label_position") in {"top", "bottom"} else "bottom",
            "label_font_size": bounded_int("label_font_size", 10, 8, 24),
            "sectors_title": str(item.get("sectors_title") or "Sohalar kesimida").strip()[:120] or "Sohalar kesimida",
            "sector_columns": sector_columns,
            "sectors": sectors,
            "mini_table": mini_table,
            "rank_by": requested_rank_by or None,
            "region_column": region_column,
            "region_limit": max(1, min(MAX_BANNER_REGIONS, region_limit)),
            "unit": _clean_unit(item.get("unit")) or "ta",
        })
        if len(banners) >= MAX_BANNERS:
            break

    kpis: list[dict[str, Any]] = []
    for item in raw.get("kpis") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            _sheet_reject(item)
            continue

        # Qo'lda kiritilgan ko'rsatkich: jadvalda yo'q, lekin dashboardda
        # kerak bo'ladigan raqam (masalan yillik reja). AI bunday blok bera
        # olmaydi — uni faqat admin qo'shadi, shuning uchun «raqam har doim
        # jadvaldan» qoidasi buzilmaydi: bu raqam odam kiritgan, o'ylab
        # topilgan emas.
        if item.get("source") == "manual":
            if not trusted:
                # Model o'ylab topgan raqam. Jadvalda tayanchi yo'q, shuning
                # uchun blok tushadi va sabab modelga qaytariladi.
                label = item.get("label") or "ko'rsatkich"
                rejects.append(
                    f'"{label}" uchun raqam o\'zingdan '
                    "yozilgan — KPI faqat jadval ustunidan olinadi"
                )
                continue
            value = coerce_number(item.get("manual_value"))
            if value is None:
                rejects.append(f'"{item.get("label")}" uchun qiymat kiritilmagan')
                continue
            kpis.append({
                "label": str(item.get("label") or "Ko'rsatkich")[:120],
                "sheet": "",
                "column": "",
                "aggregate": "sum",
                "source": "manual",
                "manual_value": value,
                "unit": _clean_unit(item.get("unit")),
                "decimal_places": _decimal_places(item.get("decimal_places")),
                "value_format": _value_format(item.get("value_format")),
                "tone": item.get("tone") if item.get("tone") in TONES else "primary",
            })
            if len(kpis) >= MAX_KPIS:
                break
            continue

        resolve_col = _column_resolver(sheet)
        column = resolve_col(item.get("column"))
        if column is None:
            rejects.append(f'ustun "{item.get("column")}" topilmadi')
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        if aggregate != "count" and column not in _numeric_names(sheet):
            rejects.append(f'"{column}" raqamli ustun emas')
            continue

        # Aniq qator tanlash: «Tuman = Chirchiq qatoridagi Fakt». `row_column`
        # topilmasa filtr jimgina tashlanadi — butun blokni yo'qotgandan ko'ra
        # jamlangan qiymatni ko'rsatgan ma'qul.
        row_column = resolve_col(item.get("row_column"))
        row_value = str(item.get("row_value") or "").strip()
        if item.get("row_column") and row_column is None:
            rejects.append(f'qator ustuni "{item.get("row_column")}" topilmadi')

        kpis.append({
            "label": str(item.get("label") or column)[:120],
            "sheet": sheet["sheet_name"],
            "column": column,
            "aggregate": aggregate,
            "source": "column",
            "manual_value": None,
            "row_column": row_column if (row_column and row_value) else "",
            "row_value": row_value if (row_column and row_value) else "",
            **_row_scope(item),
            "unit": _clean_unit(item.get("unit")),
            "decimal_places": _decimal_places(item.get("decimal_places")),
            "value_format": _value_format(item.get("value_format")),
            "tone": item.get("tone") if item.get("tone") in TONES else "primary",
        })
        if len(kpis) >= MAX_KPIS:
            break

    highlights: list[dict[str, Any]] = []
    for item in raw.get("highlights") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            _sheet_reject(item)
            continue
        resolve = _column_resolver(sheet)
        category = resolve(item.get("category_column"))
        value = resolve(item.get("value_column"))
        if category is None or value is None or category == value:
            rejects.append(
                f'"{item.get("category_column")}"/"{item.get("value_column")}" juftligi topilmadi'
            )
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        if aggregate != "count" and value not in _numeric_names(sheet):
            rejects.append(f'"{value}" raqamli ustun emas')
            continue
        direction = "worst" if item.get("direction") == "worst" else "best"
        try:
            limit = int(item.get("limit") or MAX_HIGHLIGHT_ROWS)
        except (TypeError, ValueError):
            limit = MAX_HIGHLIGHT_ROWS
        highlights.append({
            "title": str(
                item.get("title") or ("Eng yuqori" if direction == "best" else "Eng past")
            )[:120],
            "sheet": sheet["sheet_name"],
            "category_column": category,
            "value_column": value,
            "aggregate": aggregate,
            "direction": direction,
            "limit": max(MIN_HIGHLIGHT_ROWS, min(HIGHLIGHT_ROWS_CEILING, limit)),
            **_row_scope(item),
            "unit": _clean_unit(item.get("unit")),
            "decimal_places": _decimal_places(item.get("decimal_places")),
            "value_format": _value_format(item.get("value_format")),
        })
        if len(highlights) >= MAX_HIGHLIGHTS:
            break

    charts: list[dict[str, Any]] = []
    for item in raw.get("charts") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            _sheet_reject(item)
            continue
        resolve = _column_resolver(sheet)
        x_col = resolve(item.get("x_column"))
        if x_col is None:
            rejects.append(f'diagramma uchun "{item.get("x_column")}" topilmadi')
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        numeric = _numeric_names(sheet)
        y_cols: list[str] = []
        for raw_y in item.get("y_columns") or []:
            y = resolve(raw_y)
            if y is None:
                rejects.append(f'diagramma ustuni "{raw_y}" topilmadi')
            elif y != x_col and y not in y_cols:
                y_cols.append(y)
        if aggregate != "count":
            dropped = [y for y in y_cols if y not in numeric]
            if dropped:
                rejects.append(f"diagrammada raqamli emas: {', '.join(dropped)}")
            y_cols = [y for y in y_cols if y in numeric]
        if not y_cols:
            # Sababsiz tushib qolgan blok ikkinchi urinishda ham xuddi shunday
            # qaytardi — modelga nima bo'lganini aytib qo'yamiz.
            rejects.append(
                f'"{item.get("title") or x_col}" diagrammasi uchun o\'lchov ustuni qolmadi'
            )
            continue
        chart_type = item.get("type") if item.get("type") in CHART_TYPES else "bar"
        if chart_type == "pie":
            y_cols = y_cols[:1]  # doiraviy diagramma bitta o'lchovni ko'rsatadi
        charts.append({
            "title": str(item.get("title") or x_col)[:160],
            "sheet": sheet["sheet_name"],
            "type": chart_type,
            "x_column": x_col,
            "y_columns": y_cols[:MAX_SERIES],
            "aggregate": aggregate,
            **_row_scope(item),
            "unit": _clean_unit(item.get("unit")),
            "decimal_places": _decimal_places(item.get("decimal_places")),
            "value_format": _value_format(item.get("value_format")),
        })
        if len(charts) >= MAX_CHARTS:
            break

    # Mini jadvallar — tanlangan Excel ustunlaridan iborat ODDIY jadval.
    # Ajratib qo'yilgan «reja/amalda/foiz» ustunlari yo'q: qaysi ustun
    # so'ralgan bo'lsa, jadval o'shalardan iborat bo'ladi va hech bir qiymat
    # hisoblab chiqarilmaydi.
    tables: list[dict[str, Any]] = []
    for item in raw.get("tables") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            _sheet_reject(item)
            continue
        resolve = _column_resolver(sheet)
        table_numeric = _numeric_names(sheet)

        # Ustunlar ikki shaklda kelishi mumkin: yangi `columns` ro'yxati yoki
        # eski ta'rifdagi category/plan/fact/percent + extra_columns. Ikkinchisi
        # SAQLANGAN dashboardlar uchun — ular shu yerda yangi shaklga o'tadi va
        # keyin ta'rifda yangi shaklda saqlanadi (DB'da JSON, migratsiya shu).
        raw_columns = item.get("columns")
        # Eski ta'rifda birlik butun jadvalga tegishli edi. Yangi ta'rifda u
        # har bir ustunda turadi; eski qiymat faqat qiymat ustunlariga meros.
        legacy_unit = _clean_unit(item.get("unit"))
        if not raw_columns:
            legacy = [
                (item.get("category_column"), item.get("category_label"), "", None),
                (item.get("plan_column"), item.get("plan_label"), legacy_unit, None),
                (item.get("fact_column"), item.get("fact_label"), legacy_unit, None),
                (item.get("percent_column"), item.get("percent_label"), legacy_unit, None),
                *[
                    (
                        (c or {}).get("column"),
                        (c or {}).get("label"),
                        _clean_unit((c or {}).get("unit")) or legacy_unit,
                        _decimal_places((c or {}).get("decimal_places")),
                    )
                    for c in (item.get("extra_columns") or [])
                    if isinstance(c, dict)
                ],
            ]
            hidden = set(item.get("hidden_columns") or [])
            skip = {"plan": 1, "fact": 2, "percent": 3}
            raw_columns = [
                {
                    "column": col,
                    "label": lab or "",
                    "unit": unit,
                    "decimal_places": decimal_places,
                }
                for i, (col, lab, unit, decimal_places) in enumerate(legacy)
                if col and i not in {skip[h] for h in hidden if h in skip}
            ]

        columns: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, entry in enumerate(raw_columns or []):
            # Eski AI javobi ustunni oddiy satr bilan ham bergan — yangi
            # {column,label,unit,decimal_places} shakliga o'tishda uni rad etmaymiz.
            if isinstance(entry, str):
                name = entry
                label = ""
                unit = legacy_unit if index > 0 else ""
                decimal_places = None
                value_format = "auto"
                calculation = "source"
                plan_column = ""
                fact_column = ""
            elif isinstance(entry, dict):
                calculation = (
                    "difference" if entry.get("calculation") == "difference" else "source"
                )
                name = entry.get("column")
                label = entry.get("label") or ""
                unit = _clean_unit(entry.get("unit"))
                decimal_places = _decimal_places(entry.get("decimal_places"))
                value_format = _value_format(entry.get("value_format"))
                plan_column = resolve(entry.get("plan_column")) if calculation == "difference" else ""
                fact_column = resolve(entry.get("fact_column")) if calculation == "difference" else ""
                if index > 0 and not unit and "unit" not in entry:
                    unit = legacy_unit
            else:
                continue
            if calculation == "difference":
                resolved = TABLE_DIFFERENCE_COLUMN
                if index == 0 or not plan_column or not fact_column:
                    rejects.append("farq ustuni uchun reja va amalda ustunlari topilmadi")
                    continue
                if plan_column not in table_numeric or fact_column not in table_numeric:
                    rejects.append("farq ustunining reja/amalda manbasi raqamli emas")
                    continue
                label = label or "Farq"
            else:
                resolved = resolve(name)
            if resolved is None:
                rejects.append(f'mini jadval ustuni "{name}" topilmadi')
                continue
            if resolved in seen:
                continue
            seen.add(resolved)
            columns.append({
                "column": resolved,
                "calculation": calculation,
                "plan_column": plan_column,
                "fact_column": fact_column,
                "label": _label(label, resolved),
                "unit": unit,
                "decimal_places": decimal_places,
                "value_format": value_format,
            })
            if len(columns) >= MAX_TABLE_COLUMNS:
                break

        # Bitta ustunli «jadval» jadval emas: nom + kamida bitta ko'rsatkich.
        if len(columns) < 2:
            rejects.append(
                f'"{item.get("title") or "mini jadval"}" uchun ustun yetarli emas — '
                "nomlar ustuni va kamida bitta ko'rsatkich ustuni kerak"
            )
            continue

        if not trusted and item.get("extra_rows"):
            # Qo'lda qator — ODAM uchun. Model bunday qator bersa, u faylda
            # yo'q raqamni haqiqiy ma'lumot orasiga qo'shib qo'yardi.
            rejects.append(
                "mini jadvalga o'zingdan qator qo'shilgan — jadval qatorlari "
                "faqat fayldagi qiymatlardan chiqadi"
            )
        names = [c["column"] for c in columns]
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        # `count` ikkala manbani ham bir xil qatorlar soniga aylantiradi va
        # `fact - plan`ni doim 0 qilardi. Farq hajmlar ayirmasi bo'lib qolishi
        # uchun bunday specni xavfsiz `sum`ga normallashtiramiz.
        if TABLE_DIFFERENCE_COLUMN in names and aggregate == "count":
            aggregate = "sum"
        direction = (
            item.get("direction")
            if item.get("direction") in TABLE_DIRECTIONS
            else "best"
        )
        # Tartiblash ustuni ro'yxatdagilardan biri bo'lishi kerak; boshqasi
        # (yoki eski "percent"/"fact" kabi nom) — jadvaldagi tartib.
        raw_sort_by = str(item.get("sort_by") or "").strip()
        sort_by = (
            TABLE_DIFFERENCE_COLUMN
            if raw_sort_by == TABLE_DIFFERENCE_COLUMN and TABLE_DIFFERENCE_COLUMN in names
            else resolve(raw_sort_by) or ""
        )
        if sort_by not in names[1:]:
            sort_by = ""
        filters: list[dict[str, Any]] = []
        numeric_names = _numeric_names(sheet)
        if TABLE_DIFFERENCE_COLUMN in names:
            numeric_names.add(TABLE_DIFFERENCE_COLUMN)
        allowed_filter_operators = {"gt", "gte", "lt", "lte", "eq", "ne", "contains"}
        for raw_filter in item.get("filters") or []:
            if not isinstance(raw_filter, dict):
                continue
            raw_filter_column = str(raw_filter.get("column") or "").strip()
            filter_column = (
                TABLE_DIFFERENCE_COLUMN
                if raw_filter_column == TABLE_DIFFERENCE_COLUMN and TABLE_DIFFERENCE_COLUMN in names
                else resolve(raw_filter_column)
            )
            operator = str(raw_filter.get("operator") or "gte").lower()
            if filter_column not in names or operator not in allowed_filter_operators:
                rejects.append("mini jadval filtri ustuni yoki operatori topilmadi")
                continue
            raw_value = raw_filter.get("value")
            if operator in {"gt", "gte", "lt", "lte"} or filter_column in numeric_names:
                filter_value = coerce_number(raw_value)
                if filter_value is None:
                    rejects.append(f'mini jadval filtri "{filter_column}" uchun raqam emas')
                    continue
            else:
                filter_value = str(raw_value or "").strip()[:160]
            filters.append({
                "column": filter_column,
                "operator": operator,
                "value": filter_value,
            })
            if len(filters) >= 8:
                break
        available_rows: dict[str, str] = {}
        for source_row in sheet.get("rows") or []:
            value = str(source_row.get(names[0]) or "").strip()
            if value:
                available_rows.setdefault(_match_text(value), value)
        include_rows: list[str] = []
        for raw_name in item.get("include_rows") or []:
            requested = str(raw_name or "").strip()
            matched = available_rows.get(_match_text(requested))
            if not matched:
                # Saqlangan eski spec boshqa fayl/varaq bilan qayta
                # ishlatilganda qator nomi tabiiy ravishda topilmasligi
                # mumkin. Bitta eskirgan filtr butun dashboardni AI xatosi
                # deb to'xtatmasin; prompt-moslik tekshiruvi kerak bo'lsa
                # modeldan qayta so'raydi, tahrirlovchi esa yangi varaqda
                # qatorlarni tozalab beradi.
                logger.info('dashboard_files: ignored missing include_rows value "%s"', requested)
                continue
            if matched not in include_rows:
                include_rows.append(matched)
            if len(include_rows) >= TABLE_ROWS_CEILING:
                break
        try:
            limit = int(item.get("limit") or MAX_TABLE_ROWS)
        except (TypeError, ValueError):
            limit = MAX_TABLE_ROWS

        drilldown: dict[str, Any] | None = None
        raw_drilldown = item.get("drilldown")
        if isinstance(raw_drilldown, dict):
            drill_sheet = pick_sheet(raw_drilldown.get("sheet") or sheet["sheet_name"])
            if drill_sheet is None:
                _sheet_reject(raw_drilldown)
            else:
                drill_resolve = _column_resolver(drill_sheet)
                parent_column = drill_resolve(raw_drilldown.get("parent_column"))
                requested_mode = raw_drilldown.get("mode")
                raw_child_columns = raw_drilldown.get("columns") or []
                raw_child_name = (
                    raw_child_columns[0].get("column")
                    if raw_child_columns and isinstance(raw_child_columns[0], dict)
                    else ""
                )
                child_name_column = drill_resolve(raw_child_name)

                # LLM ba'zan grouped-header faylga rows rejimini qaytarib,
                # ota va bola nomiga aynan bitta «Hududlar nomi» ustunini
                # tanlaydi. Bu semantik jihatdan mumkin emas: natijada hudud
                # o'zining yagona bolasi bo'lib qoladi. Bunday qarama-qarshi
                # mappingda `JAMI`dan boshqa ko'p-pog'onali guruhlarni topib,
                # xavfsiz column_groups rejimiga o'tamiz.
                inferred_groups: list[dict[str, Any]] = []
                inferred_by_label: dict[str, dict[str, Any]] = {}
                for meta in drill_sheet.get("columns") or []:
                    if meta.get("type") != "number":
                        continue
                    column_name = str(meta.get("name") or "")
                    parts = [part.strip() for part in column_name.split(" · ") if part.strip()]
                    if len(parts) < 2:
                        continue
                    group_label = " · ".join(parts[:-1])
                    if normalize_header(group_label).casefold() in {
                        "jami", "жами", "umumiy", "умумий", "total",
                    }:
                        continue
                    group = inferred_by_label.setdefault(
                        group_label, {"label": group_label, "columns": []}
                    )
                    leaf = parts[-1]
                    group["columns"].append({
                        "column": column_name,
                        "label": leaf,
                        "unit": "%" if meta.get("percent_format") or re.search(r"foiz|фоиз|percent|%", leaf, re.I) else "",
                        "decimal_places": None,
                    })
                inferred_groups = [
                    group for group in inferred_by_label.values()
                    if group.get("columns")
                ]
                if (
                    requested_mode != "column_groups"
                    and parent_column
                    and child_name_column == parent_column
                    and inferred_groups
                ):
                    raw_drilldown = {
                        **raw_drilldown,
                        "mode": "column_groups",
                        "columns": [],
                        "groups": inferred_groups,
                        "aggregate": "first",
                        "sort_by": "",
                    }
                    requested_mode = "column_groups"
                if not parent_column:
                    rejects.append(
                        f'"{item.get("title") or names[0]}" tafsilotining '
                        "bog'lovchi ustuni topilmadi"
                    )
                elif requested_mode == "column_groups":
                    groups: list[dict[str, Any]] = []
                    for raw_group in raw_drilldown.get("groups") or []:
                        if not isinstance(raw_group, dict):
                            continue
                        group_label = str(raw_group.get("label") or "").strip()[:160]
                        if not group_label:
                            rejects.append("ustunlar guruhining nomi bo'sh")
                            continue
                        # Oddiy mini jadval tekshiruvchisi barcha ustun
                        # qoidalarini (shu jumladan Farqni) bir xil saqlaydi.
                        # Bog'lovchi ustun vaqtincha nomlar ustuni vazifasida.
                        nested_raw = {
                            "title": group_label,
                            "sheet": drill_sheet["sheet_name"],
                            "columns": [
                                {"column": parent_column},
                                *(raw_group.get("columns") or []),
                            ],
                            "aggregate": raw_drilldown.get("aggregate") or "sum",
                            "direction": raw_drilldown.get("direction") or "best",
                            "limit": raw_drilldown.get("limit") or 20,
                            **_row_scope(raw_drilldown),
                        }
                        nested_spec, nested_rejects = validate_spec(
                            {"tables": [nested_raw]}, parsed, trusted=trusted
                        )
                        rejects.extend(nested_rejects)
                        nested_table = next(iter(nested_spec.get("tables") or []), None)
                        if nested_table and len(nested_table.get("columns") or []) >= 2:
                            groups.append({
                                "label": group_label,
                                "columns": nested_table["columns"][1:],
                            })
                    if groups:
                        group_aggregate = (
                            raw_drilldown.get("aggregate")
                            if raw_drilldown.get("aggregate") in AGGREGATES
                            else "sum"
                        )
                        if group_aggregate == "count" and any(
                            column.get("calculation") == "difference"
                            for group in groups
                            for column in group.get("columns") or []
                        ):
                            group_aggregate = "sum"
                        try:
                            group_limit = int(raw_drilldown.get("limit") or 20)
                        except (TypeError, ValueError):
                            group_limit = 20
                        drilldown = {
                            "title": str(raw_drilldown.get("title") or "Tafsilotlar")[:120],
                            "mode": "column_groups",
                            "sheet": drill_sheet["sheet_name"],
                            "parent_column": parent_column,
                            "columns": [],
                            "groups": groups[:100],
                            "sort_by": "",
                            "aggregate": group_aggregate,
                            "direction": (
                                raw_drilldown.get("direction")
                                if raw_drilldown.get("direction") in TABLE_DIRECTIONS
                                else "best"
                            ),
                            "limit": max(1, min(TABLE_ROWS_CEILING, group_limit)),
                            **_row_scope(raw_drilldown),
                        }
                    else:
                        rejects.append(
                            f'"{item.get("title") or names[0]}" tafsilotida '
                            "yaroqli ustunlar guruhi topilmadi"
                        )
                else:
                    # Bola jadvali ham oddiy mini jadval qoidalari bilan
                    # tekshiriladi. `drilldown` olib tashlangani uchun rekursiya
                    # chuqurlashmaydi; shu bilan farq, birlik va qator oralig'i
                    # kabi qoidalar ikki joyda turlicha bo'lib ketmaydi.
                    nested_raw = {
                        **raw_drilldown,
                        "title": str(raw_drilldown.get("title") or "Tafsilotlar"),
                        "sheet": drill_sheet["sheet_name"],
                        "drilldown": None,
                    }
                    nested_spec, nested_rejects = validate_spec(
                        {"tables": [nested_raw]}, parsed, trusted=trusted
                    )
                    rejects.extend(nested_rejects)
                    if nested_spec.get("tables"):
                        drilldown = {
                            **nested_spec["tables"][0],
                            "mode": "rows",
                            "groups": [],
                            "parent_column": parent_column,
                        }
        tables.append({
            "title": str(item.get("title") or names[0])[:120],
            "sheet": sheet["sheet_name"],
            "columns": columns,
            "sort_by": sort_by,
            "filters": filters,
            "include_rows": include_rows,
            "exclude_rows": [
                str(name).strip()
                for name in (item.get("exclude_rows") or [])
                if str(name or "").strip()
            ][:TABLE_ROWS_CEILING * 4],
            # Qatorning ko'rinadigan nomi. Qiymatlar o'zgarmaydi — faqat
            # yozuv: «Chirchiq» → «Chirchiq shahri».
            "row_labels": {
                str(key).strip(): str(value).strip()[:160]
                for key, value in (item.get("row_labels") or {}).items()
                if str(key or "").strip() and str(value or "").strip()
            },
            # Qo'lda qator — faqat odam kiritgan ta'rifda saqlanadi.
            "extra_rows": [
                {
                    "name": str((row or {}).get("name") or "").strip()[:160],
                    "values": {
                        col: (
                            coerce_number(val)
                            if coerce_number(val) is not None
                            else str(val).strip()[:160]
                        )
                        for col, val in ((row or {}).get("values") or {}).items()
                        # Jadvalda bo'lmagan ustunning qiymati keraksiz.
                        if col in names[1:] and str(val or "").strip() != ""
                    },
                }
                for row in (item.get("extra_rows") or [] if trusted else [])
                if isinstance(row, dict) and str((row or {}).get("name") or "").strip()
            ][:TABLE_ROWS_CEILING],
            "aggregate": aggregate,
            "direction": direction,
            "limit": max(MIN_TABLE_ROWS, min(TABLE_ROWS_CEILING, limit)),
            "drilldown": drilldown,
            **_row_scope(item),
        })
        if len(tables) >= MAX_TABLES:
            break

    # Izohlar — admin yozadigan erkin matn. Jadvalga bog'liq emas, shuning
    # uchun tekshiradigan narsa faqat uzunlik.
    notes: list[dict[str, Any]] = []
    for item in raw.get("notes") or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        notes.append({
            "title": str(item.get("title") or "").strip()[:120],
            "text": text[:2000],
            "tone": item.get("tone") if item.get("tone") in TONES else "info",
        })
        if len(notes) >= MAX_NOTES:
            break

    return {
        "banners": banners,
        "kpis": kpis,
        "highlights": highlights,
        "charts": charts,
        "notes": notes,
        "tables": tables,
    }, rejects


#: Blokning «o'zligi» — birlashtirishda takrorni shu bo'yicha topamiz.
#: Nomi va tayanch ustunlari bir xil blok — o'sha blokning o'zi.
def _block_key(kind: str, block: dict[str, Any]) -> tuple:
    if kind == "banners":
        return (
            str(block.get("title") or "").casefold(),
            block.get("sheet"),
            block.get("total_row_column"),
            block.get("total_row_value"),
        )
    if kind == "kpis":
        return (
            str(block.get("label") or "").casefold(),
            block.get("column"),
            block.get("source"),
            block.get("manual_value"),
        )
    if kind == "highlights":
        return (
            str(block.get("title") or "").casefold(),
            block.get("category_column"),
            block.get("value_column"),
            block.get("direction"),
        )
    if kind == "charts":
        return (
            str(block.get("title") or "").casefold(),
            block.get("type"),
            block.get("x_column"),
            tuple(block.get("y_columns") or []),
        )
    if kind == "tables":
        return (
            str(block.get("title") or "").casefold(),
            tuple(c.get("column") for c in (block.get("columns") or [])),
            block.get("direction"),
        )
    return (str(block.get("title") or "").casefold(), str(block.get("text") or "")[:200])


_LIMITS = {
    "banners": MAX_BANNERS,
    "kpis": MAX_KPIS,
    "highlights": MAX_HIGHLIGHTS,
    "charts": MAX_CHARTS,
    "notes": MAX_NOTES,
    "tables": MAX_TABLES,
}


def merge_specs(base: dict[str, Any] | None, added: dict[str, Any] | None) -> dict[str, Any]:
    """Mavjud ta'rif + AI qo'shgani. Mavjud bloklar HECH QACHON yo'qolmaydi.

    Modelga «bloklarni o'chirma» deb aytish yetarli emas edi: u ba'zan
    ta'rifning bir qismini qaytarib, qolganini tashlab ketardi va foydalanuvchi
    bitta blok qo'shdirgani uchun ikkitasini yo'qotardi. Shuning uchun qaror
    modelga qoldirilmaydi — natija shu yerda birlashtiriladi: avval BAZA
    bloklari o'z tartibida, keyin modelning YANGI bloklari.

    Blokni o'chirish tahrirlagichdagi «×» tugmasi orqali bo'ladi, promt orqali
    emas — «qo'sh» degan so'rov hech qachon o'chirishga aylanib ketmasin.
    """
    base = base if isinstance(base, dict) else {}
    added = added if isinstance(added, dict) else {}
    out: dict[str, Any] = {}
    for kind, cap in _LIMITS.items():
        merged = list(base.get(kind) or [])
        seen = {_block_key(kind, b) for b in merged if isinstance(b, dict)}
        for block in added.get(kind) or []:
            if not isinstance(block, dict):
                continue
            key = _block_key(kind, block)
            if key in seen:
                continue
            seen.add(key)
            merged.append(block)
        out[kind] = merged[:cap]
    return out


def is_empty(spec: Any) -> bool:
    if not isinstance(spec, dict):
        return True
    return not any(
        spec.get(key) for key in ("banners", "kpis", "highlights", "charts", "notes", "tables")
    )


def append_prompt_instruction(prompt_text: str, instruction: str) -> str:
    """Dashboard tahririda berilgan AI ko'rsatmasini asosiy promptga saqlaydi.

    Shu bilan keyingi generatsiya yoki yangi Excel yuklanganda AI faqat eski
    admin promptidan emas, foydalanuvchi tasdiqlagan oxirgi tahrirlardan ham
    xabardor bo'ladi. Bir xil so'rov qayta yuborilsa, promptni ko'paytirmaydi.
    """
    instruction = instruction.strip()
    base = prompt_text.strip()
    if not instruction:
        return base
    entry = f"QO'SHIMCHA DASHBOARD KO'RSATMASI:\n{instruction}"
    if entry in base:
        return base
    return f"{base}\n\n{entry}" if base else entry


# ── hisoblash (LLM'siz) ─────────────────────────────────────────────────────


def _aggregate(values: list[float], aggregate: str) -> float:
    if aggregate == "count":
        return float(len(values))
    if not values:
        return 0.0
    if aggregate == "avg":
        return sum(values) / len(values)
    if aggregate == "max":
        return max(values)
    if aggregate == "min":
        return min(values)
    if aggregate == "first":
        return values[0]
    if aggregate == "last":
        return values[-1]
    return sum(values)


def _match_rows(
    rows: list[dict[str, Any]], column: str | None, value: str | None
) -> list[dict[str, Any]]:
    """`column` ustunida `value` turgan qatorlar.

    Solishtirish bo'sh joy va katta-kichik harfga bardoshli: Excelda
    «Chirchiq » va «chirchiq» bir xil qatorni bildiradi. Hech narsa
    topilmasa bo'sh ro'yxat qaytadi — bunda ko'rsatkich 0 bo'lib qoladi,
    lekin blok yo'qolmaydi va admin xatoni ko'radi.
    """
    if not column or value is None or str(value).strip() == "":
        return rows
    needle = str(value).strip().casefold()
    return [r for r in rows if str(r.get(column) or "").strip().casefold() == needle]


def _column_values(rows: list[dict[str, Any]], column: str, aggregate: str) -> list[float]:
    if aggregate == "count":
        return [1.0 for r in rows if r.get(column) not in (None, "")]
    out: list[float] = []
    for row in rows:
        num = coerce_number(row.get(column))
        if num is not None:
            out.append(num)
    return out


#: «Bu qator ma'lumot emas, yig'indi» degan belgilar. Hokimlik jadvallarida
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

#: Yig'indi qatorlari shu ulushdan ko'p bo'lsa — demak jadval ATAYLAB shunday
#: tuzilgan (masalan viloyatlar solishtirilmoqda), va hech narsa tashlanmaydi.
#: Filtr faqat kamchilikni olib tashlaydi.
_TOTAL_ROW_MAX_SHARE = 0.4


def _looks_like_total(label: str) -> bool:
    text = label.strip().casefold()
    if not text:
        return False
    if any(text == m or text.startswith(m + " ") or text.endswith(" " + m) for m in _TOTAL_MARKERS):
        return True
    # «Toshkent viloyati» — tumanlar orasidagi viloyat qatori.
    return text.endswith(_REGION_SUFFIXES)


def data_rows(
    rows: list[dict[str, Any]],
    *,
    row_from: Any = None,
    row_to: Any = None,
    skip_totals: bool = True,
    label_column: str | None = None,
    value_columns: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Blok hisoblaydigan qatorlar: kerakli oraliq, keraksizlari tashlangan.

    Uch bosqich:
      1. `row_from`..`row_to` — 1 dan boshlanadigan, ikki tomoni ham kiradigan
         oraliq (admin «5-qatordan 40-qatorgacha» deb ko'rsatishi mumkin);
      2. o'lchov ustunlarining HAMMASI raqam bo'lmagan qatorlar tashlanadi —
         jadval o'rtasida takrorlangan sarlavha («Ҳудуд номи») aynan shunday
         bo'ladi va u hudud bo'lib diagrammaga tushib qolardi;
      3. `skip_totals` bo'lsa yig'indi qatorlari («Jami», «Toshkent viloyati»)
         tashlanadi — lekin ular kamchilik bo'lsagina (`_TOTAL_ROW_MAX_SHARE`),
         aks holda viloyatlar solishtirilayotgan jadval bo'shab qolardi.
    """
    out = rows
    try:
        start = max(1, int(row_from)) if row_from else 1
    except (TypeError, ValueError):
        start = 1
    try:
        end = int(row_to) if row_to else None
    except (TypeError, ValueError):
        end = None
    if start > 1 or end:
        out = out[start - 1 : end]

    if value_columns:
        out = [
            r for r in out
            if any(coerce_number(r.get(c)) is not None for c in value_columns)
        ]

    if skip_totals and label_column:
        flagged = [r for r in out if _looks_like_total(str(r.get(label_column) or ""))]
        if flagged and len(flagged) <= max(1, int(len(out) * _TOTAL_ROW_MAX_SHARE)):
            dropped = {id(r) for r in flagged}
            out = [r for r in out if id(r) not in dropped]

    return out


def _group(
    rows: list[dict[str, Any]],
    key_column: str,
    value_columns: list[str],
    aggregate: str,
) -> tuple[list[str], dict[str, dict[str, float]]]:
    """Kategoriya bo'yicha guruhlash. Tartib jadvaldagidek saqlanadi —
    oy/sana ustunida bu muhim, aks holda chiziqli diagramma sakrab ketardi."""
    order: list[str] = []
    buckets: dict[str, dict[str, list[float]]] = {}
    for row in rows:
        raw_key = row.get(key_column)
        if raw_key is None or str(raw_key).strip() == "":
            continue
        key = str(raw_key).strip()
        if key not in buckets:
            buckets[key] = {c: [] for c in value_columns}
            order.append(key)
        for col in value_columns:
            if aggregate == "count":
                buckets[key][col].append(1.0)
                continue
            num = coerce_number(row.get(col))
            if num is not None:
                buckets[key][col].append(num)

    # Ko'rsatish aniqligi specdagi `decimal_places` bilan belgilanadi. Bu
    # yerda 2 xonaga kesish foydalanuvchi 3..6 xona tanlaganda ma'lumotni
    # qaytarib bo'lmaydigan tarzda yo'qotardi.
    folded = {
        key: {col: _aggregate(vals, aggregate) for col, vals in cols.items()}
        for key, cols in buckets.items()
    }
    return order, folded


def compute(spec: dict[str, Any], parsed: dict[str, Any]) -> dict[str, Any]:
    """Spec + jadval → ko'rsatiladigan dashboard. LLM chaqirilmaydi.

    Har safar yangi fayl yuklanganda aynan shu funksiya qayta ishlaydi —
    dashboardning «avtomatik yangilanishi» shu.
    """
    workbook = as_workbook(parsed)
    pick_sheet = _sheet_resolver(workbook)
    default = _default_sheet(workbook)

    def rows_of(block: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
        sheet = pick_sheet(block.get("sheet")) or default or {}
        return sheet.get("rows") or [], sheet.get("sheet_name") or ""

    def metric_set(
        row: dict[str, Any], plan_column: str, fact_column: str, percent_column: str
    ) -> dict[str, float | None]:
        plan = coerce_number(row.get(plan_column)) if plan_column else None
        fact = coerce_number(row.get(fact_column)) if fact_column else None
        percent = coerce_number(row.get(percent_column)) if percent_column else None
        return {
            "plan": plan,
            "fact": fact,
            "percent": percent,
            "difference": fact - plan if fact is not None and plan is not None else None,
        }

    banners: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("banners") or []):
        try:
            banner_row_count = max(1, min(4, int(item.get("row_count") or 1)))
        except (TypeError, ValueError):
            banner_row_count = 1
        rows, sheet_name = rows_of(item)
        sheet = pick_sheet(item.get("sheet")) or default or {}
        total_rows = _match_rows(
            rows, item.get("total_row_column"), item.get("total_row_value")
        )
        if not total_rows:
            continue
        total_row = total_rows[0]
        def banner_values(
            row: dict[str, Any],
            columns: list[dict[str, Any]],
            overrides: dict[str, str] | None = None,
        ) -> dict[str, float | None]:
            values: dict[str, float | None] = {}
            overrides = overrides or {}
            for column in columns:
                key = column["key"]
                if column.get("source") == "manual":
                    values[key] = coerce_number(column.get("manual_value"))
                    continue
                source_row = row
                if not overrides and column.get("sheet"):
                    source_sheet = pick_sheet(column.get("sheet")) or sheet
                    matched_rows = _match_rows(
                        source_sheet.get("rows") or [],
                        column.get("row_column") or item.get("total_row_column"),
                        column.get("row_value") or item.get("total_row_value"),
                    )
                    if not matched_rows:
                        values[key] = None
                        continue
                    source_row = matched_rows[0]
                calculation = column.get("calculation") or ("difference" if key == "difference" else "source")
                if calculation == "difference":
                    plan_source = column.get("plan_column") or item.get("plan_column")
                    fact_source = column.get("fact_column") or item.get("fact_column")
                    plan = coerce_number(source_row.get(plan_source)) if plan_source else None
                    fact = coerce_number(source_row.get(fact_source)) if fact_source else None
                    values[key] = fact - plan if fact is not None and plan is not None else None
                else:
                    source = overrides.get(key) or column.get("column") or {
                        "percent": item.get("percent_column"),
                        "plan": item.get("plan_column"),
                        "fact": item.get("fact_column"),
                    }.get(key)
                    values[key] = coerce_number(source_row.get(source)) if source else None
            return values
        totals = metric_set(
            total_row,
            item["plan_column"],
            item["fact_column"],
            item["percent_column"],
        )
        sectors: list[dict[str, Any]] = []
        for sector in item.get("sectors") or []:
            sector_rows, sector_sheet_name = rows_of(sector)
            sector_sheet = pick_sheet(sector.get("sheet")) or default or {}
            matched_sector_rows = _match_rows(
                sector_rows,
                sector.get("row_column") or item.get("total_row_column"),
                sector.get("row_value") or item.get("total_row_value"),
            )
            if not matched_sector_rows:
                continue
            sector_banner_columns = [
                {
                    **column,
                    "plan_column": sector.get("plan_column") or column.get("plan_column"),
                    "fact_column": sector.get("fact_column") or column.get("fact_column"),
                }
                if column.get("calculation") == "difference" or column.get("key") == "difference"
                else column
                for column in (item.get("columns") or [])
            ]
            sectors.append({
                "label": sector["label"],
                "sheet": sector_sheet_name,
                "percent_mode": (
                    _percent_mode(sector_sheet, sector["percent_column"])
                    if sector.get("percent_column") else "points"
                ),
                **metric_set(
                    matched_sector_rows[0],
                    sector["plan_column"],
                    sector["fact_column"],
                    sector["percent_column"],
                ),
                "values": banner_values(
                    matched_sector_rows[0], sector_banner_columns, sector.get("values")
                ),
            })

        visible_keys = {
            column.get("key") for column in (item.get("columns") or [])
            if isinstance(column, dict)
        }
        available_rank_by = {
            "percent": bool(item.get("region_percent_column")),
            "plan": bool(item.get("region_plan_column")),
            "fact": bool(item.get("region_fact_column")),
            "difference": bool(
                item.get("region_plan_column") and item.get("region_fact_column")
            ),
        }
        requested_rank_by = item.get("rank_by")
        rank_by = (
            requested_rank_by
            if requested_rank_by in available_rank_by and available_rank_by[requested_rank_by]
            else "percent" if "percent" in visible_keys and available_rank_by["percent"]
            else "fact" if "fact" in visible_keys and available_rank_by["fact"]
            else "plan" if "plan" in visible_keys and available_rank_by["plan"]
            else "difference" if "difference" in visible_keys and available_rank_by["difference"]
            else "percent" if available_rank_by["percent"]
            else "fact" if available_rank_by["fact"]
            else "plan" if available_rank_by["plan"]
            else "difference"
        )
        rank_column = {
            "percent": item.get("region_percent_column"),
            "fact": item.get("region_fact_column"),
            "plan": item.get("region_plan_column"),
        }.get(rank_by)
        region_value_columns = [
            column for column in [
                item.get("region_plan_column"),
                item.get("region_fact_column"),
                item.get("region_percent_column"),
            ] if column
        ]
        region_rows = data_rows(
            rows,
            skip_totals=True,
            label_column=item["region_column"],
            value_columns=region_value_columns,
        )
        regions: list[dict[str, Any]] = []
        for row in region_rows:
            name = str(row.get(item["region_column"]) or "").strip()
            metrics = metric_set(
                row,
                item["region_plan_column"],
                item["region_fact_column"],
                item["region_percent_column"],
            )
            rank_value = (
                metrics["difference"]
                if rank_by == "difference"
                else coerce_number(row.get(rank_column)) if rank_column else None
            )
            if not name or rank_value is None:
                continue
            regions.append({
                "name": name,
                "_rank": rank_value,
                **metrics,
            })
        regions.sort(key=lambda row: row["_rank"])
        for region in regions:
            region.pop("_rank", None)
        computed_mini_table = None
        if isinstance(item.get("mini_table"), dict):
            nested_tables = compute({"tables": [item["mini_table"]]}, parsed).get("tables") or []
            computed_mini_table = nested_tables[0] if nested_tables else None
        banners.append({
            "title": item["title"],
            "sheet": sheet_name,
            "sheets": item.get("sheets") or [sheet_name],
            "unit": item.get("unit") or "ta",
            "percent_mode": (
                _percent_mode(sheet, item["percent_column"])
                if item.get("percent_column")
                else "points"
            ),
            "rank_by": rank_by,
            "row_count": banner_row_count,
            "value_font_size": item.get("value_font_size") or 26,
            "value_font_weight": item.get("value_font_weight") or "black",
            "label_position": item.get("label_position") or "bottom",
            "label_font_size": item.get("label_font_size") or 10,
            "sectors_title": item.get("sectors_title") or "Sohalar kesimida",
            "sector_columns": item.get("sector_columns"),
            "columns": [
                ({
                    **column,
                    "percent_mode": "points",
                } if column.get("source") == "manual" else {
                    **column,
                    "percent_mode": _percent_mode(
                        pick_sheet(column.get("sheet")) or sheet,
                        column.get("column"),
                    ),
                } if column.get("column") else column)
                for column in (item.get("columns") or [
                {"key": "percent", "label": "Foizda"},
                {"key": "plan", "label": "Reja"},
                {"key": "fact", "label": "Amalda"},
                {"key": "difference", "label": "Farq"},
                ])
            ],
            "totals": totals,
            "values": banner_values(total_row, item.get("columns") or []),
            "sectors": sectors,
            "regions": regions[: int(item.get("region_limit") or 10)],
            "mini_table": computed_mini_table,
            "index": position,
        })

    kpis: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("kpis") or []):
        if item.get("source") == "manual":
            # Admin qo'lda kiritgan raqam — jadvaldan qidirilmaydi.
            kpis.append({
                "label": item["label"],
                "value": float(item.get("manual_value") or 0),
                "unit": item.get("unit") or "",
                "decimal_places": item.get("decimal_places"),
                "value_format": item.get("value_format") or "auto",
                "percent_mode": "points",
                "tone": item.get("tone") or "primary",
                "column": "",
                "aggregate": "sum",
                "source": "manual",
                "sheet": "",
                "index": position,
            })
            continue
        rows, sheet_name = rows_of(item)
        sheet = pick_sheet(item.get("sheet")) or default or {}
        # Yig'indi qatori KPI'ni ikki barobar oshirib yuborardi, shuning uchun
        # bu yerda ham filtr. Belgi ustuni ko'rsatilmagan bo'lsa varaqning
        # birinchi matn ustuni olinadi — hokimlik jadvallarida u deyarli
        # doim hudud/tashkilot nomi.
        label_column = item.get("row_column") or _first_text_column(sheet)
        # AYNAN qator so'ralgan bo'lsa yig'indi filtri o'chadi: «Жами:» qatori
        # ko'pincha aynan kerak bo'lgan qator bo'ladi, filtr esa uni tashlab
        # yuborib butun ko'rsatkichni 0 qilib qo'yardi.
        explicit_row = bool(item.get("row_column") and item.get("row_value"))
        scoped = data_rows(
            rows,
            row_from=item.get("row_from"),
            row_to=item.get("row_to"),
            skip_totals=False if explicit_row else item.get("skip_totals", True),
            label_column=label_column,
            value_columns=[item["column"]] if item["aggregate"] != "count" else None,
        )
        # Aniq qator tanlangan bo'lsa avval filtr, keyin jamlash. `first` bilan
        # birga bu «shu qatordagi shu katak» degani bo'ladi.
        matched = _match_rows(scoped, item.get("row_column"), item.get("row_value"))
        values = _column_values(matched, item["column"], item["aggregate"])
        kpis.append({
            "label": item["label"],
            "value": _aggregate(values, item["aggregate"]),
            "unit": item.get("unit") or "",
            "decimal_places": item.get("decimal_places"),
            "value_format": item.get("value_format") or "auto",
            "percent_mode": _percent_mode(sheet, item["column"]),
            "tone": item.get("tone") or "primary",
            "column": item["column"],
            "aggregate": item["aggregate"],
            "source": "column",
            "row_column": item.get("row_column") or "",
            "row_value": item.get("row_value") or "",
            "sheet": sheet_name,
            "index": position,
        })

    highlights: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("highlights") or []):
        rows, sheet_name = rows_of(item)
        scoped = data_rows(
            rows,
            row_from=item.get("row_from"),
            row_to=item.get("row_to"),
            skip_totals=item.get("skip_totals", True),
            label_column=item["category_column"],
            value_columns=[item["value_column"]] if item["aggregate"] != "count" else None,
        )
        order, folded = _group(
            scoped, item["category_column"], [item["value_column"]], item["aggregate"]
        )
        ranked = [{"name": key, "value": folded[key][item["value_column"]]} for key in order]
        # Bitta toifadan iborat ro'yxat «eng yaxshi/eng past» degani emas —
        # taqqoslanadigan narsa yo'q, shuning uchun blok chiqarilmaydi.
        if len(ranked) < 2:
            continue
        ranked.sort(key=lambda r: r["value"], reverse=item["direction"] == "best")
        limit = int(item.get("limit") or MAX_HIGHLIGHT_ROWS)
        highlights.append({
            "title": item["title"],
            "direction": item["direction"],
            "unit": item.get("unit") or "",
            "decimal_places": item.get("decimal_places"),
            "value_format": item.get("value_format") or "auto",
            "percent_mode": _percent_mode(
                pick_sheet(item.get("sheet")) or default or {}, item["value_column"]
            ),
            "value_column": item["value_column"],
            "category_column": item["category_column"],
            "sheet": sheet_name,
            "index": position,
            "items": ranked[:max(MIN_HIGHLIGHT_ROWS, min(HIGHLIGHT_ROWS_CEILING, limit))],
        })

    # Mini jadval — tanlangan Excel ustunlari, qatorlar BIRINCHI ustun
    # bo'yicha guruhlangan holda. Raqamli ustun `aggregate` bilan jamlanadi,
    # matnli ustundan guruhning birinchi qiymati olinadi. Hech qanday
    # ko'rsatkich hisoblab chiqarilmaydi — hammasi fayldagi kataklardan.
    tables: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("tables") or []):
        rows, sheet_name = rows_of(item)
        columns = [c for c in (item.get("columns") or []) if c.get("column")]
        if len(columns) < 2:
            continue
        names = [c["column"] for c in columns]
        label_col, value_cols = names[0], names[1:]
        sheet = pick_sheet(item.get("sheet")) or default or {}
        numeric_names = _numeric_names(sheet)
        difference_columns = [
            c for c in columns if c.get("calculation") == "difference"
        ]
        difference_names = {c["column"] for c in difference_columns}
        numeric_names.update(difference_names)
        num_cols = [c for c in value_cols if c in numeric_names and c not in difference_names]
        sortable_numeric_cols = [
            c for c in value_cols if c in numeric_names
        ]
        text_cols = [c for c in value_cols if c not in numeric_names]
        dependency_cols = list(dict.fromkeys(
            source
            for column in difference_columns
            for source in (column.get("plan_column"), column.get("fact_column"))
            if source
        ))
        aggregate_cols = list(dict.fromkeys([*num_cols, *dependency_cols]))

        scoped = data_rows(
            rows,
            row_from=item.get("row_from"),
            row_to=item.get("row_to"),
            # Foydalanuvchi aniq qator (masalan JAMI) tanlagan bo'lsa uni
            # umumiy yig'indi filtri yashirib yubormaydi.
            skip_totals=False if item.get("include_rows") else item.get("skip_totals", True),
            label_column=label_col,
            # Filtr faqat raqamli ustunlar bo'yicha: matnli ustuni bo'sh qator
            # ham jadvalda qolishi kerak.
            value_columns=aggregate_cols or None,
        )
        order, folded = _group(
            scoped, label_col, aggregate_cols, item.get("aggregate") or "sum"
        )
        # Matnli ustunlar jamlanmaydi — guruhning birinchi bo'sh bo'lmagan
        # qiymati olinadi («Izoh», «Mas'ul» kabi ustunlar aynan shunday).
        first_text: dict[str, dict[str, str]] = {}
        for row in scoped:
            key = str(row.get(label_col) or "").strip()
            if not key:
                continue
            bucket = first_text.setdefault(key, {})
            for col in text_cols:
                if col not in bucket and str(row.get(col) or "").strip():
                    bucket[col] = str(row.get(col)).strip()

        excluded = {str(n).strip().casefold() for n in (item.get("exclude_rows") or [])}
        # Qayta nomlangan qatorlar: Exceldagi nom → ko'rinadigan nom. Faqat
        # yozuv almashadi, qiymatlar o'sha qatorning kataklaridan qolaveradi.
        renamed = {
            str(k).strip().casefold(): v
            for k, v in (item.get("row_labels") or {}).items()
            if str(k or "").strip() and str(v or "").strip()
        }
        ranked = [
            {
                "name": renamed.get(key.strip().casefold(), key),
                # Tafsilotlar ko'rinadigan (qayta nomlangan) yozuv bilan emas,
                # Excelning asl ota qiymati bilan bog'lanadi.
                "_source_name": key,
                "values": {
                    **{c: folded[key][c] for c in num_cols},
                    **{
                        column["column"]: (
                            folded[key][column["fact_column"]]
                            - folded[key][column["plan_column"]]
                        )
                        for column in difference_columns
                    },
                    **{c: first_text.get(key, {}).get(c, "") for c in text_cols},
                },
            }
            for key in order
            if key.strip().casefold() not in excluded
        ]
        # Qo'lda qo'shilgan qatorlar fayldagilar bilan BIRGA tartiblanadi —
        # aks holda ular har doim oxirida turib, ro'yxatdan tashqarida
        # qolgandek ko'rinardi.
        ranked += [
            {
                "name": str(row.get("name") or ""),
                "values": {c: (row.get("values") or {}).get(c, "") for c in value_cols},
                "manual": True,
            }
            for row in (item.get("extra_rows") or [])
            if str(row.get("name") or "").strip()
            and str(row.get("name") or "").strip().casefold() not in excluded
        ]
        included = {_match_text(name) for name in (item.get("include_rows") or [])}
        if included:
            ranked = [
                row for row in ranked
                if _match_text(row.get("_source_name") or row.get("name")) in included
            ]
        def matches_filters(row: dict[str, Any]) -> bool:
            for table_filter in item.get("filters") or []:
                column = table_filter.get("column")
                operator = table_filter.get("operator") or "gte"
                expected = table_filter.get("value")
                actual = row.get("name") if column == label_col else row["values"].get(column)
                if operator == "contains":
                    if str(expected).casefold() not in str(actual or "").casefold():
                        return False
                    continue
                actual_number = coerce_number(actual)
                expected_number = coerce_number(expected)
                if actual_number is not None and expected_number is not None:
                    # Specda odam kiritgan 100 saqlanadi; faqat taqqoslashda
                    # percent-format Excel katagining 1.0 ichki qiymatiga o'tadi.
                    if (
                        _percent_mode(sheet, column) == "fraction"
                    ):
                        expected_number /= 100
                    left, right = actual_number, expected_number
                else:
                    left, right = str(actual or "").casefold(), str(expected or "").casefold()
                passed = {
                    "gt": left > right,
                    "gte": left >= right,
                    "lt": left < right,
                    "lte": left <= right,
                    "eq": left == right,
                    "ne": left != right,
                }.get(operator, True)
                if not passed:
                    return False
            return True

        ranked = [row for row in ranked if matches_filters(row)]
        # Filtr tabiiy ravishda bitta yoki umuman mos qator qoldirmasligi
        # mumkin; aniq shart natijasini yashirib, jadvalni butunlay yo'qotma.
        if not item.get("filters") and not item.get("include_rows") and len(ranked) < MIN_TABLE_ROWS:
            continue

        # Tartiblash: ko'rsatilgan ustun bo'yicha (raqamli bo'lsa), aks holda
        # jadvaldagi tartib saqlanadi — reytingsiz oddiy jadval ham kerak.
        sort_by = item.get("sort_by") or ""
        if sort_by in sortable_numeric_cols:
            # Qiymati yo'q qator (masalan qo'lda kiritilgani, o'sha ustuni
            # to'ldirilmagan) HAR IKKI yo'nalishda ham oxirida qoladi.
            def _num(row: dict[str, Any]) -> float | None:
                value = row["values"].get(sort_by)
                return value if isinstance(value, (int, float)) else None

            known = [r for r in ranked if _num(r) is not None]
            unknown = [r for r in ranked if _num(r) is None]
            known.sort(
                key=_num,
                reverse=item.get("direction") in TABLE_DESCENDING_DIRECTIONS,
            )
            ranked = known + unknown
        limit = int(item.get("limit") or MAX_TABLE_ROWS)
        if item.get("include_rows"):
            limit = max(limit, len(item["include_rows"]))
        visible_rows = ranked[: max(MIN_TABLE_ROWS, min(TABLE_ROWS_CEILING, limit))]

        computed_drilldown: dict[str, Any] | None = None
        drill = item.get("drilldown")
        if (
            isinstance(drill, dict)
            and drill.get("mode") == "column_groups"
            and drill.get("parent_column")
        ):
            drill_rows, _ = rows_of(drill)
            drill_sheet = pick_sheet(drill.get("sheet")) or default or {}
            groups = [group for group in (drill.get("groups") or []) if group.get("columns")]

            def group_relation_key(value: Any) -> str:
                return normalize_header(str(value or "")).strip().casefold()

            rows_by_parent: dict[str, list[dict[str, Any]]] = {}
            scoped_group_rows = data_rows(
                drill_rows,
                row_from=drill.get("row_from"),
                row_to=drill.get("row_to"),
                skip_totals=drill.get("skip_totals", True),
                label_column=drill.get("parent_column"),
                value_columns=None,
            )
            for source_row in scoped_group_rows:
                key = group_relation_key(source_row.get(drill["parent_column"]))
                if key:
                    rows_by_parent.setdefault(key, []).append(source_row)

            max_values = max((len(group.get("columns") or []) for group in groups), default=0)
            output_columns = [{
                "column": "__child_name__",
                "label": "Nomi",
                "numeric": False,
                "calculation": "source",
                "unit": "",
                "decimal_places": None,
                "value_format": "auto",
                "percent_mode": "points",
            }]
            for column_index in range(max_values):
                example = next(
                    (
                        group["columns"][column_index]
                        for group in groups
                        if len(group.get("columns") or []) > column_index
                    ),
                    {},
                )
                source_for_percent = (
                    example.get("fact_column")
                    if example.get("calculation") == "difference"
                    else example.get("column")
                ) or ""
                output_columns.append({
                    "column": f"__group_value_{column_index}",
                    "label": example.get("label") or example.get("column") or f"{column_index + 1}-ustun",
                    "numeric": True,
                    "calculation": example.get("calculation") or "source",
                    "unit": example.get("unit") or "",
                    "decimal_places": example.get("decimal_places"),
                    "value_format": example.get("value_format") or "auto",
                    "percent_mode": _percent_mode(drill_sheet, source_for_percent),
                })

            for parent in visible_rows:
                if parent.get("manual"):
                    continue
                related = rows_by_parent.get(
                    group_relation_key(parent.get("_source_name")), []
                )
                children: list[dict[str, Any]] = []
                for group in groups:
                    values: dict[str, float | str] = {}
                    formats: dict[str, dict[str, Any]] = {}
                    for column_index, column in enumerate(group.get("columns") or []):
                        if column.get("calculation") == "difference":
                            plan_values = [
                                value
                                for value in (
                                    coerce_number(row.get(column.get("plan_column")))
                                    for row in related
                                )
                                if value is not None
                            ]
                            fact_values = [
                                value
                                for value in (
                                    coerce_number(row.get(column.get("fact_column")))
                                    for row in related
                                )
                                if value is not None
                            ]
                            value = _aggregate(fact_values, drill.get("aggregate") or "sum") - _aggregate(plan_values, drill.get("aggregate") or "sum")
                        else:
                            raw_values = [
                                value
                                for value in (
                                    coerce_number(row.get(column.get("column")))
                                    for row in related
                                )
                                if value is not None
                            ]
                            value = _aggregate(raw_values, drill.get("aggregate") or "sum")
                        values[f"__group_value_{column_index}"] = value
                        source_for_percent = (
                            column.get("fact_column")
                            if column.get("calculation") == "difference"
                            else column.get("column")
                        ) or ""
                        formats[f"__group_value_{column_index}"] = {
                            "unit": column.get("unit") or "",
                            "decimal_places": column.get("decimal_places"),
                            "value_format": column.get("value_format") or "auto",
                            "percent_mode": _percent_mode(drill_sheet, source_for_percent),
                            "calculation": column.get("calculation") or "source",
                        }
                    if related:
                        children.append({
                            "name": group["label"],
                            "values": values,
                            "formats": formats,
                        })
                if children:
                    parent["children"] = children[: max(1, int(drill.get("limit") or 20))]

            if output_columns and len(output_columns) > 1:
                computed_drilldown = {
                    "title": drill.get("title") or "Tafsilotlar",
                    "columns": output_columns,
                }
        elif isinstance(drill, dict) and drill.get("parent_column"):
            drill_rows, _ = rows_of(drill)
            drill_sheet = pick_sheet(drill.get("sheet")) or default or {}
            drill_columns = [
                c for c in (drill.get("columns") or []) if c.get("column")
            ]
            if len(drill_columns) >= 2:
                drill_names = [c["column"] for c in drill_columns]
                child_label, child_values = drill_names[0], drill_names[1:]
                drill_numeric = _numeric_names(drill_sheet)
                drill_differences = [
                    c for c in drill_columns if c.get("calculation") == "difference"
                ]
                drill_difference_names = {c["column"] for c in drill_differences}
                drill_numeric.update(drill_difference_names)
                drill_num_cols = [
                    c for c in child_values
                    if c in drill_numeric and c not in drill_difference_names
                ]
                drill_text_cols = [c for c in child_values if c not in drill_numeric]
                drill_dependencies = list(dict.fromkeys(
                    source
                    for column in drill_differences
                    for source in (column.get("plan_column"), column.get("fact_column"))
                    if source
                ))
                drill_aggregate_cols = list(dict.fromkeys(
                    [*drill_num_cols, *drill_dependencies]
                ))
                drill_scoped = data_rows(
                    drill_rows,
                    row_from=drill.get("row_from"),
                    row_to=drill.get("row_to"),
                    skip_totals=drill.get("skip_totals", True),
                    label_column=child_label,
                    value_columns=drill_aggregate_cols or None,
                )

                def relation_key(value: Any) -> str:
                    return normalize_header(str(value or "")).strip().casefold()

                by_parent: dict[str, list[dict[str, Any]]] = {}
                for child_row in drill_scoped:
                    key = relation_key(child_row.get(drill["parent_column"]))
                    if key:
                        by_parent.setdefault(key, []).append(child_row)

                child_limit = max(
                    1, min(TABLE_ROWS_CEILING, int(drill.get("limit") or 20))
                )
                child_sort = drill.get("sort_by") or ""
                for parent in visible_rows:
                    if parent.get("manual"):
                        continue
                    related = by_parent.get(relation_key(parent.get("_source_name")), [])
                    child_order, child_folded = _group(
                        related,
                        child_label,
                        drill_aggregate_cols,
                        drill.get("aggregate") or "sum",
                    )
                    child_text: dict[str, dict[str, str]] = {}
                    for child_row in related:
                        child_key = str(child_row.get(child_label) or "").strip()
                        if not child_key:
                            continue
                        bucket = child_text.setdefault(child_key, {})
                        for column in drill_text_cols:
                            value = str(child_row.get(column) or "").strip()
                            if column not in bucket and value:
                                bucket[column] = value
                    children = [
                        {
                            "name": child_key,
                            "values": {
                                **{
                                    column: child_folded[child_key][column]
                                    for column in drill_num_cols
                                },
                                **{
                                    column["column"]: (
                                        child_folded[child_key][column["fact_column"]]
                                        - child_folded[child_key][column["plan_column"]]
                                    )
                                    for column in drill_differences
                                },
                                **{
                                    column: child_text.get(child_key, {}).get(column, "")
                                    for column in drill_text_cols
                                },
                            },
                        }
                        for child_key in child_order
                    ]
                    if child_sort in drill_numeric:
                        children.sort(
                            key=lambda child: (
                                not isinstance(child["values"].get(child_sort), (int, float)),
                                -float(child["values"].get(child_sort) or 0)
                                if drill.get("direction") in TABLE_DESCENDING_DIRECTIONS
                                else float(child["values"].get(child_sort) or 0),
                            )
                        )
                    if children:
                        parent["children"] = children[:child_limit]

                computed_drilldown = {
                    "title": drill.get("title") or "Tafsilotlar",
                    "columns": [
                        {
                            "column": c["column"],
                            "label": c.get("label") or c["column"],
                            "numeric": c["column"] in drill_numeric,
                            "calculation": c.get("calculation") or "source",
                            "unit": c.get("unit") or "",
                            "decimal_places": c.get("decimal_places"),
                            "value_format": c.get("value_format") or "auto",
                            "percent_mode": _percent_mode(drill_sheet, c["column"]),
                        }
                        for c in drill_columns
                    ],
                }

        for row in visible_rows:
            row.pop("_source_name", None)
        tables.append({
            "title": item["title"],
            "direction": item.get("direction") or "best",
            "columns": [
                {
                    "column": c["column"],
                    "label": c.get("label") or c["column"],
                    "numeric": c["column"] in numeric_names,
                    "calculation": c.get("calculation") or "source",
                    # Hisoblangan dashboard ham birlikni ustun bilan birga
                    # olib yuradi — renderer boshqa ustunning birligini
                    # tasodifan ishlata olmaydi.
                    "unit": (
                        c.get("unit") or ""
                        if "unit" in c
                        else item.get("unit") or ""
                    ),
                    "decimal_places": c.get("decimal_places"),
                    "value_format": c.get("value_format") or "auto",
                    "percent_mode": _percent_mode(sheet, c["column"]),
                }
                for c in columns
            ],
            "sort_by": sort_by,
            "filters": item.get("filters") or [],
            "sheet": sheet_name,
            "drilldown": computed_drilldown,
            "index": position,
            "rows": visible_rows,
        })

    charts: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("charts") or []):
        rows, sheet_name = rows_of(item)
        y_cols = item["y_columns"]
        scoped = data_rows(
            rows,
            row_from=item.get("row_from"),
            row_to=item.get("row_to"),
            skip_totals=item.get("skip_totals", True),
            label_column=item["x_column"],
            value_columns=y_cols if item["aggregate"] != "count" else None,
        )
        order, folded = _group(scoped, item["x_column"], y_cols, item["aggregate"])
        points = [{"x": key, **folded[key]} for key in order]
        if not points:
            continue
        if len(points) > MAX_CATEGORIES:
            # Eng yiriklari qoladi, qolgani bitta ustunga yig'iladi — aks holda
            # 200 ta kategoriya diagrammani o'qib bo'lmas holga keltiradi.
            points.sort(key=lambda p: sum(abs(float(p.get(y) or 0)) for y in y_cols), reverse=True)
            head, tail = points[:MAX_CATEGORIES], points[MAX_CATEGORIES:]
            rest: dict[str, Any] = {"x": "Boshqalar"}
            for y in y_cols:
                rest[y] = sum(float(p.get(y) or 0) for p in tail)
            points = head + [rest]
        charts.append({
            "type": item["type"],
            "title": item["title"],
            "x_key": "x",
            "x_label": item["x_column"],
            "series": y_cols,
            "aggregate": item["aggregate"],
            "unit": item.get("unit") or "",
            "decimal_places": item.get("decimal_places"),
            "value_format": item.get("value_format") or "auto",
            "percent_mode": _percent_mode(
                pick_sheet(item.get("sheet")) or default or {}, y_cols[0]
            ),
            "sheet": sheet_name,
            "index": position,
            "data": points,
        })

    return {
        "banners": banners,
        "kpis": kpis,
        "highlights": highlights,
        "charts": charts,
        "tables": tables,
        # Izohlar hisoblanmaydi — ular admin matni, o'zgarishsiz o'tadi.
        "notes": [
            {**n, "index": i} for i, n in enumerate(spec.get("notes") or [])
        ],
        "row_count": sum(s.get("row_count") or 0 for s in workbook.get("sheets") or []),
        "sheet_name": (default or {}).get("sheet_name"),
        "sheet_names": [s["sheet_name"] for s in workbook.get("sheets") or []],
    }


# ── spec tuzish ─────────────────────────────────────────────────────────────


def _fallback_banner(sheet: dict[str, Any]) -> dict[str, Any] | None:
    """AI javob bermaganda ham mavjud Excel qatoridan banner yasaydi."""
    columns = sheet.get("columns") or []
    rows = sheet.get("rows") or []
    numeric = [c["name"] for c in columns if c.get("type") == "number"]
    row_column = _first_text_column(sheet) or (columns[0]["name"] if columns else "")
    if not numeric or not row_column or not rows:
        return None

    # Odatdagi faylda «Jami» qatori bo'ladi. U yo'q bo'lsa, hech narsani
    # yig'indi deb ko'rsatmaymiz: birinchi haqiqiy qator o'z nomi bilan chiqadi.
    row = next(
        (
            candidate
            for candidate in rows
            if _looks_like_total(str(candidate.get(row_column) or ""))
        ),
        rows[0],
    )
    row_value = str(row.get(row_column) or "").strip()
    if not row_value:
        return None
    name = sheet["sheet_name"]
    return {
        "title": name if _looks_like_total(row_value) else f"{name}: {row_value}",
        "sheet": name,
        "sheets": [name],
        "total_row_column": row_column,
        "total_row_value": row_value,
        "plan_column": "",
        "fact_column": "",
        "percent_column": "",
        "columns": [
            {
                "key": f"value_{index + 1}",
                "label": column,
                "source": "excel",
                "sheet": name,
                "row_column": row_column,
                "row_value": row_value,
                "column": column,
                "calculation": "source",
                "plan_column": "",
                "fact_column": "",
                "unit": "",
                "decimal_places": None,
                "value_format": "auto",
            }
            for index, column in enumerate(numeric[:10])
        ],
        "row_count": 1,
        "value_font_size": 26,
        "value_font_weight": "black",
        "label_position": "bottom",
        "label_font_size": 10,
        "sectors_title": "Sohalar kesimida",
        "sector_columns": None,
        "sectors": [],
        "mini_table": None,
        "rank_by": None,
        "region_column": "",
        "region_plan_column": "",
        "region_fact_column": "",
        "region_percent_column": "",
        "region_limit": 10,
        "unit": "ta",
    }


def fallback_spec(
    parsed: dict[str, Any],
    *,
    include_banner: bool = False,
    banner_sheets: list[str] | None = None,
) -> dict[str, Any]:
    """LLM ishlamasa ham dashboard bo'sh qolmasin.

    Asosiy varaqning tuzilishidan: birinchi raqamli ustunlar — ko'rsatkich
    bloklari, birinchi matn ustuni bo'yicha eng yuqori/eng past ro'yxatlari va
    bitta ustunli diagramma.
    """
    workbook = as_workbook(parsed)
    sheet = _default_sheet(workbook)
    if sheet is None:
        return {"banners": [], "kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []}

    name = sheet["sheet_name"]
    columns = sheet.get("columns") or []
    numeric = [c["name"] for c in columns if c["type"] == "number"]
    categorical = [c["name"] for c in columns if c["type"] != "number"]

    tones = ["primary", "info", "success", "warning"]
    kpis = [
        {
            "label": col,
            "sheet": name,
            "column": col,
            "aggregate": "sum",
            "unit": "",
            "tone": tones[i % len(tones)],
        }
        for i, col in enumerate(numeric[:4])
    ]
    if not kpis and columns:
        kpis = [{
            "label": "Qatorlar soni",
            "sheet": name,
            "column": columns[0]["name"],
            "aggregate": "count",
            "unit": "ta",
            "tone": "primary",
        }]

    highlights: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    if categorical and numeric:
        # Standart dashboard = ko'rsatkich kartochkalari + mini jadval.
        # Jadval = birinchi matn ustuni + birinchi raqamli ustunlar, ya'ni
        # fayl qanday bo'lsa shunday. Hech narsa taxmin qilinmaydi.
        base = {
            "sheet": name,
            "columns": [{"column": categorical[0], "label": "", "unit": ""}] + [
                {"column": c, "label": "", "unit": ""}
                for c in numeric[: MAX_TABLE_COLUMNS - 1]
            ],
            "sort_by": numeric[0],
            "aggregate": "sum",
            "limit": MAX_TABLE_ROWS,
        }
        tables = [
            {**base, "title": f"Eng yuqori {MAX_TABLE_ROWS} ta — {categorical[0]}",
             "direction": "best"},
            {**base, "title": f"Eng past {MAX_TABLE_ROWS} ta — {categorical[0]}",
             "direction": "worst"},
        ]
    if categorical and numeric and not tables:
        # Jadval qurib bo'lmadi — oddiy reyting ro'yxati.
        base = {
            "sheet": name,
            "category_column": categorical[0],
            "value_column": numeric[0],
            "aggregate": "sum",
            "unit": "",
        }
        highlights = [
            {**base, "title": f"Eng yuqori — {categorical[0]}", "direction": "best",
             "limit": MAX_HIGHLIGHT_ROWS},
            {**base, "title": f"Eng past — {categorical[0]}", "direction": "worst",
             "limit": MAX_HIGHLIGHT_ROWS},
        ]
    # Diagramma ATAYLAB qo'shilmaydi: so'ralmagan diagramma dashboardni
    # to'ldirib tashlaydi. Kerak bo'lsa promtda so'raladi yoki tahrirlagichdan
    # qo'lda qo'shiladi.
    wanted_sheets = set(banner_sheets or [])
    banner_candidates = (
        [
            candidate
            for candidate in workbook.get("sheets") or []
            if candidate["sheet_name"] in wanted_sheets
        ]
        if wanted_sheets
        else [sheet]
    )
    fallback_banners = [
        banner
        for candidate in banner_candidates
        if include_banner
        for banner in [_fallback_banner(candidate)]
        if banner is not None
    ][:MAX_BANNERS]
    return {
        "banners": fallback_banners,
        "kpis": kpis,
        "highlights": highlights,
        "charts": [],
        "notes": [],
        "tables": tables,
    }


def _extract_json_response(text: str) -> tuple[dict[str, Any], bool]:
    """AI javobini o'qiydi; kesilgan javobdagi tugallangan bloklarni saqlaydi.

    `complete=True` — butun JSON qat'iy parse bo'ldi. `False` bo'lsa model
    output limitida javobni kesgan, lekin boshlanishidagi tugallangan bloklar
    tiklangan. Natija baribir `validate_spec()` orqali tekshiriladi, shuning
    uchun yarim qolgan yoki o'ylab topilgan blok dashboardga o'tmaydi.
    """
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start = text.find("{")
    if start == -1:
        raise ValueError("javobda JSON topilmadi")

    candidate = text[start:]
    end = candidate.rfind("}")
    if end > 0:
        try:
            parsed = json.loads(candidate[:end + 1])
            if not isinstance(parsed, dict):
                raise ValueError("AI javobi JSON obyekt emas")
            return parsed, True
        except json.JSONDecodeError:
            pass

    try:
        partial = from_json(candidate, allow_partial=True)
    except ValueError as exc:
        raise ValueError("AI JSON javobini o'qib bo'lmadi") from exc
    if not isinstance(partial, dict) or is_empty(partial):
        raise ValueError("kesilgan AI javobida tugallangan dashboard bloki yo'q")
    return partial, False


def _extract_json(text: str) -> dict[str, Any]:
    parsed, _complete = _extract_json_response(text)
    return parsed


def _call_openai(system: str, user_msg: str) -> dict[str, Any]:
    last_error: Exception | None = None
    recovered: dict[str, Any] | None = None
    call_deadline = time.monotonic() + _OPENAI_CALL_BUDGET_SECONDS
    # Reasoning model 200 qaytarib, output budgetni ichki reasoningga sarflab
    # `content=""` yoki yarim JSON berishi mumkin. Bir marta kattaroq limit
    # bilan qayta urinamiz. Ikkinchi javob ham kesilsa, allaqachon tugallangan
    # bloklar saqlanadi va keyingi qat'iy validatsiyadan o'tadi.
    for output_limit in (12000, 16000):
        remaining = call_deadline - time.monotonic()
        if remaining <= 0:
            last_error = TimeoutError("AI javobi vaqt chegarasidan oshdi")
            break
        text = complete(
            system=system,
            user=user_msg,
            max_output_tokens=output_limit,
            json_mode=True,
            timeout_seconds=remaining,
        )
        try:
            parsed, is_complete = _extract_json_response(text)
            if is_complete:
                return parsed
            recovered = merge_specs(recovered, parsed)
            logger.info(
                "dashboard_files: recovered dashboard blocks from truncated "
                "JSON at output limit %s",
                output_limit,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            last_error = exc
        if output_limit == 12000:
            logger.warning(
                "dashboard_files: incomplete JSON response at output limit "
                "%s; retrying with a larger limit",
                output_limit,
            )
    if recovered is not None:
        logger.warning(
            "dashboard_files: using validated blocks recovered from truncated JSON"
        )
        return recovered
    raise ValueError(
        "AI JSON javobini yakunlamadi; qayta urinib ko'ring"
    ) from last_error


def _column_letter(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA. Excel ustun harfi."""
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


#: Ustuni shundan ko'p bo'lgan varaqda namuna qatorlar JSON emas, jadval
#: ko'rinishida beriladi. JSON har qatorda HAMMA ustun nomini takrorlaydi:
#: 60 ustunli faylda 8 ta namuna qator promtning yarmini yeb, ustunlar
#: ro'yxati modelning e'tiboridan tushib qolardi — «aytgan ustunimni
#: olmayapti» degan holat aynan shundan.
_WIDE_SHEET_COLUMNS = 12
#: Keng varaqda har bir ustun uchun shuncha namuna qiymat ko'rsatiladi.
_WIDE_SAMPLE_VALUES = 3
#: `dashboard-preview` interaktiv ekran: reverse-proxy yoki brauzer uzishidan
#: oldin albatta foydali preview qaytishi kerak. AI bundan uzoqroq o'ylasa,
#: zaxira dashboard (so'ralgan banner bilan) ko'rsatiladi.
_SPEC_GENERATION_BUDGET_SECONDS = 90.0
#: `wait_for()` thread ichidagi sinxron HTTP so'rovni to'xtata olmaydi. Shu
#: sabab OpenAI transporti ham qisqaroq deadline oladi; aks holda foydalanuvchi
#: javob olgach worker threadlar 120 soniyagacha band qolardi.
_OPENAI_CALL_BUDGET_SECONDS = 80.0


def _sheet_block(sheet: dict[str, Any]) -> str:
    columns = sheet.get("columns") or []
    rows = sheet.get("rows") or []
    numeric = [c["name"] for c in columns if c["type"] == "number"]
    categorical = [c["name"] for c in columns if c["type"] != "number"]

    if len(columns) > _WIDE_SHEET_COLUMNS:
        # Keng varaq: namunani ustun BO'YICHA beramiz. Ustun nomi bir marta
        # yoziladi va yonida uning haqiqiy qiymatlari turadi — model uchun
        # aynan shu kerak, chunki u nomni tanlaydi, qatorni emas.
        sample_lines = [
            "  {}: \"{}\" — {} | namuna: {}".format(
                _column_letter(i),
                c["name"],
                c["type"],
                ", ".join(
                    str(r.get(c["name"]))
                    for r in rows[:_WIDE_SAMPLE_VALUES]
                    if r.get(c["name"]) is not None
                ) or "(bo'sh)",
            )
            for i, c in enumerate(columns)
        ]
        body = ["Ustunlar va namuna qiymatlari:", *sample_lines]
    else:
        body = [
            "Ustunlar:",
            # Harf ham beriladi: ko'rsatmalarda ustun ko'pincha «E, F, G
            # ustunlarni ol» deb harf bilan aytiladi, nom bilan emas.
            *[
                f'  - {_column_letter(i)}: "{c["name"]}" — {c["type"]}'
                for i, c in enumerate(columns)
            ],
            "Namuna qatorlar:",
            json.dumps(rows[:SAMPLE_ROWS], ensure_ascii=False, indent=1),
        ]

    numeric_names = ", ".join(chr(34) + n + chr(34) for n in numeric) or "(yo'q)"
    categorical_names = ", ".join(chr(34) + n + chr(34) for n in categorical) or "(yo'q)"
    return "\n".join([
        f'### VARAQ: "{sheet["sheet_name"]}" '
        f'({sheet.get("row_count") or 0} qator, {len(columns)} ustun)',
        *body,
        f"  RAQAMLI: {numeric_names}",
        f"  MATN/SANA: {categorical_names}",
    ])


def _base_spec_block(base_spec: dict[str, Any] | None) -> str:
    """Mavjud ta'rifni promtga qo'shish.

    Xodim qo'shimcha ko'rsatma yozganda dashboard noldan tuzilmaydi: admin
    sozlab qo'ygan bloklar saqlanib, ustiga xodim so'ragani qo'shiladi.
    Aks holda bitta qo'shimcha jumla adminning butun ko'rinishini o'chirib
    yuborardi.
    """
    if not base_spec or is_empty(base_spec):
        return ""
    return (
        "MAVJUD DASHBOARD TA'RIFI (admin sozlagan). Uni SAQLAB QOL: bloklarni "
        "o'chirma va nomlarini o'zgartirma, faqat quyidagi ko'rsatmaga mos "
        "yangi bloklar qo'sh yoki so'ralgan blokni to'g'rila.\n"
        f"{json.dumps(base_spec, ensure_ascii=False)}\n\n"
    )


def _payload(
    *,
    title: str,
    admin_prompt: str,
    user_prompt: str | None,
    summary_text: str | None,
    parsed: dict[str, Any],
    feedback: str | None = None,
    base_spec: dict[str, Any] | None = None,
    prompt_evidence: dict[str, Any] | None = None,
) -> str:
    workbook = as_workbook(parsed)
    return _USER_TEMPLATE.format(
        title=title or "(nomsiz)",
        sheets="\n\n".join(_sheet_block(s) for s in workbook.get("sheets") or []),
        # O'qilmagan varaqlar ham aytiladi: aks holda model ko'rsatmada
        # aytilgan varaqni ro'yxatdan topolmay, jimgina boshqasini tanlardi.
        skipped=skipped_note(workbook),
        summary=(
            _base_spec_block(base_spec)
            + _prompt_evidence_block(prompt_evidence or {})
            + (
                f"SHU FAYL BO'YICHA MATNLI XULOSA:\n{summary_text[:1500]}\n\n"
                if summary_text
                else ""
            )
        ),
        admin_prompt=admin_prompt or "(ko'rsatma yo'q — jadvalning o'zidan eng muhimini tanla)",
        user_prompt=f"\n\nXODIM QO'SHIMCHA KO'RSATMASI:\n{user_prompt}" if user_prompt else "",
        feedback=(
            f"\n\nOLDINGI URINISH RAD ETILDI: {feedback}\n"
            "Varaq va ustun nomlarini yuqoridagi ro'yxatdan AYNAN ko'chir."
            if feedback
            else ""
        ),
    )


def _spec_tables(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Oddiy va banner ichidagi mini jadvallarni bir joyda ko'radi."""
    tables = [table for table in spec.get("tables") or [] if isinstance(table, dict)]
    tables.extend(
        banner["mini_table"]
        for banner in spec.get("banners") or []
        if isinstance(banner, dict) and isinstance(banner.get("mini_table"), dict)
    )
    return tables


def _prompt_row_references(spec: dict[str, Any]) -> dict[tuple[str, str], set[str]]:
    """Ta'rifda aniq tanlangan Excel qatorlari.

    Promptdagi qator faqat mini jadvalga tegishli emas: masalan ``JAMI``
    bannerning total qatori, ``Chirchiq`` esa KPI ``row_value`` bo'lishi
    mumkin. Ilgari faqat ``tables[].include_rows`` ko'rilgani uchun to'g'ri
    banner ham ``prompt`` va ``tables`` xatosiga tushardi.
    """
    references: dict[tuple[str, str], set[str]] = {}

    def add(sheet: Any, column: Any, value: Any) -> None:
        sheet_name = str(sheet or "").strip()
        column_name = str(column or "").strip()
        matched = _match_text(value)
        if sheet_name and column_name and matched:
            references.setdefault((sheet_name, column_name), set()).add(matched)

    for kpi in spec.get("kpis") or []:
        if isinstance(kpi, dict):
            add(kpi.get("sheet"), kpi.get("row_column"), kpi.get("row_value"))

    for banner in spec.get("banners") or []:
        if not isinstance(banner, dict):
            continue
        banner_sheet = banner.get("sheet")
        total_column = banner.get("total_row_column")
        total_value = banner.get("total_row_value")
        add(banner_sheet, total_column, total_value)
        for column in banner.get("columns") or []:
            if isinstance(column, dict):
                add(
                    column.get("sheet") or banner_sheet,
                    column.get("row_column") or total_column,
                    column.get("row_value") or total_value,
                )
        for sector in banner.get("sectors") or []:
            if isinstance(sector, dict):
                add(
                    sector.get("sheet") or banner_sheet,
                    sector.get("row_column") or total_column,
                    sector.get("row_value") or total_value,
                )

    for table in _spec_tables(spec):
        columns = table.get("columns") or []
        label_column = (
            columns[0].get("column")
            if columns and isinstance(columns[0], dict)
            else ""
        )
        for value in table.get("include_rows") or []:
            add(table.get("sheet"), label_column, value)
    return references


def _missing_prompt_rows(
    spec: dict[str, Any], evidence: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Promptda aytilib, hech bir blok qator tanlovida saqlanmagan qiymatlar."""
    references = _prompt_row_references(spec)
    missing: dict[str, dict[str, Any]] = {}
    for sheet, row_data in (evidence.get("rows") or {}).items():
        column = str(row_data.get("column") or "")
        represented = references.get((sheet, column), set())
        values = [
            value
            for value in row_data.get("values") or []
            if _match_text(value) not in represented
        ]
        if values:
            missing[sheet] = {"column": column, "values": values}
    return missing


def _prompt_fidelity_issues(spec: dict[str, Any], evidence: dict[str, Any]) -> list[str]:
    """Excelga yaroqli, ammo promptni buzgan AI javobini rad etadi."""
    issues: list[str] = []
    all_blocks = [
        *(spec.get("kpis") or []), *(spec.get("highlights") or []),
        *(spec.get("charts") or []), *(spec.get("banners") or []), *_spec_tables(spec),
    ]
    used_sheets = {
        str(block.get("sheet") or "")
        for block in all_blocks
        if isinstance(block, dict) and block.get("sheet")
    }
    for banner in spec.get("banners") or []:
        if isinstance(banner, dict):
            used_sheets.update(str(name) for name in banner.get("sheets") or [] if name)
            for column in banner.get("columns") or []:
                if isinstance(column, dict) and column.get("sheet"):
                    used_sheets.add(str(column["sheet"]))
    absent_sheets = [name for name in evidence.get("sheets") or [] if name not in used_sheets]
    if absent_sheets:
        issues.append("aytilgan varaqlar ishlatilmagan: " + ", ".join(absent_sheets))

    for sheet, required_columns in (evidence.get("columns") or {}).items():
        used: set[str] = set()
        for block in all_blocks:
            if not isinstance(block, dict) or block.get("sheet") != sheet:
                continue
            for key in ("column", "category_column", "value_column", "x_column", "plan_column", "fact_column", "percent_column"):
                if block.get(key):
                    used.add(str(block[key]))
            used.update(str(name) for name in block.get("y_columns") or [] if name)
            for column in block.get("columns") or []:
                if isinstance(column, dict) and (not column.get("sheet") or column.get("sheet") == sheet):
                    used.update(str(column.get(key) or "") for key in ("column", "plan_column", "fact_column") if column.get(key))
        missing = [name for name in required_columns if name not in used]
        if missing:
            issues.append(f'"{sheet}" varagidagi aytilgan ustunlar ishlatilmagan: ' + ", ".join(missing))

    for sheet, row_data in _missing_prompt_rows(spec, evidence).items():
        issues.append(
            f'"{sheet}" varagidagi aytilgan qatorlar blok tanlovida saqlanmagan: '
            + ", ".join(row_data["values"])
        )
    return issues


def _prompt_evidence_tables(parsed: dict[str, Any], evidence: dict[str, Any]) -> list[dict[str, Any]]:
    """AI ikki urinishda ham aniq qatorni unutsa, Excelning o'zidan jadval quradi."""
    sheets = {str(sheet.get("sheet_name") or ""): sheet for sheet in as_workbook(parsed).get("sheets") or []}
    tables: list[dict[str, Any]] = []
    for sheet_name, row_data in (evidence.get("rows") or {}).items():
        sheet = sheets.get(sheet_name)
        if not sheet:
            continue
        label_column = row_data["column"]
        required = (evidence.get("columns") or {}).get(sheet_name) or []
        columns = [label_column] + [
            name for name in required
            if name != label_column and any(meta.get("name") == name for meta in sheet.get("columns") or [])
        ]
        if len(columns) < 2:
            numeric = next((meta.get("name") for meta in sheet.get("columns") or [] if meta.get("type") == "number"), None)
            if numeric:
                columns.append(numeric)
        if len(columns) < 2:
            continue
        names = row_data["values"]
        tables.append({
            "title": f"{', '.join(names[:3])} — {sheet_name}",
            "sheet": sheet_name,
            "columns": [{"column": name, "label": name, "unit": ""} for name in columns],
            "sort_by": "",
            "filters": [],
            "include_rows": names,
            "exclude_rows": [],
            "aggregate": "sum",
            "direction": "best",
            "limit": len(names),
            "skip_totals": False,
        })
    return tables


def _with_prompt_evidence_fallback(
    spec: dict[str, Any], parsed: dict[str, Any], evidence: dict[str, Any]
) -> dict[str, Any]:
    missing_rows = _missing_prompt_rows(spec, evidence)
    forced = _prompt_evidence_tables(parsed, {**evidence, "rows": missing_rows})
    if not forced:
        return spec
    return {
        **spec,
        "tables": [
            *forced,
            # Fallback faqat yetishmagan qatorni to'ldiradi. Shu varaqdagi
            # model/foydalanuvchi sozlagan boshqa jadval, filtr va ustunlarni
            # o'chirishga haqqi yo'q.
            *(spec.get("tables") or []),
        ],
    }


async def generate_spec(
    *,
    title: str,
    admin_prompt: str,
    user_prompt: str | None = None,
    summary_text: str | None = None,
    parsed: dict[str, Any],
    base_spec: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str | None]:
    """(spec, xato). Hech qachon xato ko'tarmaydi — zaxira spec qaytadi.

    Ikki urinish: birinchisida hamma blok rad etilsa, model AYNAN rad etish
    sabablari bilan qayta so'raladi. Birinchi urinishdagi nosozliklarning
    ko'pi — jadvaldan «siljigan» ustun nomlari, va ularni aytib berish yetarli.
    """
    error: str | None = None
    feedback: str | None = None
    # Diagramma so'ralganmi. So'ralgan bo'lsa `charts: []` javob ham nosozlik —
    # ilgari u jimgina o'tib ketardi (kpis bo'lgani uchun spec «bo'sh emas»
    # sanalardi), foydalanuvchi esa diagrammasiz dashboard olib, sababini
    # bilmasdi.
    asked = f"{admin_prompt or ''} {user_prompt or ''}"
    prompt_evidence = _prompt_evidence(asked, parsed)
    wants_banners = bool(_BANNER_WORDS.search(asked))
    expected_banner_sheets = _mentioned_sheet_names(
        asked, as_workbook(parsed).get("sheets") or []
    )
    wants_charts = bool(_CHART_WORDS.search(asked))
    # Mini jadval — standart blok, so'ralishi shart emas: jadvalda reja/fakt
    # juftligi bo'lsa u chiqishi KERAK. Model uni bermasa qayta so'raladi.
    # Mini jadval — standart blok: varaqda nomlar ustuni va kamida bitta
    # raqamli ustun bo'lsa u chiqishi KERAK. Model uni bermasa qayta so'raladi.
    explicitly_wants_tables = bool(_TABLE_WORDS.search(asked))
    wants_tables = explicitly_wants_tables or (not wants_banners and (
        any(
            _first_text_column(s) and _numeric_names(s)
            for s in as_workbook(parsed).get("sheets") or []
        )
    ))
    best: dict[str, Any] | None = None
    deadline = asyncio.get_running_loop().time() + _SPEC_GENERATION_BUDGET_SECONDS

    for attempt in (1, 2):
        user_msg = _payload(
            title=title,
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            summary_text=summary_text,
            parsed=parsed,
            feedback=feedback,
            base_spec=base_spec,
            prompt_evidence=prompt_evidence,
        )
        try:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise TimeoutError
            raw = await asyncio.wait_for(
                asyncio.to_thread(_call_openai, _SYSTEM, user_msg),
                timeout=remaining,
            )
        except TimeoutError:
            error = (
                "AI dashboard tuzish vaqt chegarasidan oshdi — "
                "avtomatik dashboard ishlatildi"
            )
            logger.warning(
                "dashboard_files: spec generation exceeded %.0fs budget",
                _SPEC_GENERATION_BUDGET_SECONDS,
            )
            break
        except OpenAIAPIError as exc:
            # Tarmoqdagi vaqtinchalik uzilish yoki model sekinligi preview'ni
            # 500/504 qilmaydi. Quyida Excel asosidagi zaxira spec qaytadi.
            error = (
                "AI javobi vaqtida kelmadi — Excel ma'lumotidan avtomatik "
                "dashboard yaratildi"
                if exc.transient
                else f"AI dashboard tuzolmadi: {exc}"
            )
            logger.warning(
                "dashboard_files: OpenAI spec request failed on attempt %s: %s",
                attempt,
                exc,
            )
            break
        except Exception as exc:  # noqa: BLE001 — dashboard yo'qligi yuklashni buzmasin
            # JSON kesilishi, eski qator filtri kabi ichki texnik sabablarni
            # foydalanuvchiga xato sifatida qaytarmaymiz: pastda Excelning
            # o'zidan yaroqli zaxira dashboard quriladi.
            error = "AI javobi to'liq olinmadi — Excel ma'lumotidan avtomatik dashboard yaratildi"
            logger.warning(
                "dashboard_files: spec failed on attempt %s: %s", attempt, exc, exc_info=True
            )
            break  # transport/auth xatosi qayta urinishda ham tuzalmaydi

        # trusted=False — modelning o'zi yozgan raqamlari (qo'lda KPI,
        # `extra_rows`) shu yerda tushadi: dashboardga faqat fayldan
        # hisoblangan qiymat chiqadi.
        spec, rejects = validate_spec(raw, parsed, trusted=False)
        if not is_empty(spec):
            # So'ralgan-u berilmagan blok turlari. Bo'sh bo'lsa — hammasi joyida.
            missing: list[tuple[str, str, str]] = []
            if wants_banners and not spec["banners"]:
                missing.append((
                    "banners",
                    "davr banneri so'ralgan edi, lekin `banners` bo'sh qaytdi — "
                    "har bir so'ralgan varaq uchun 1..10 ta haqiqiy Excel qiymat "
                    "ustuni bilan banner qo'sh; `sectors` va mini_table faqat "
                    "foydalanuvchi so'ragan bo'lsa qo'shiladi",
                    "AI davr bannerini bermadi — quyidan «Davr banneri» qo'shib sozlash mumkin",
                ))
            elif wants_banners and expected_banner_sheets:
                generated_sheets = {
                    name
                    for banner in spec["banners"]
                    for name in [
                        banner.get("sheet"),
                        *(banner.get("sheets") or []),
                        *(column.get("sheet") for column in banner.get("columns") or []),
                    ]
                    if name
                }
                absent_sheets = [name for name in expected_banner_sheets if name not in generated_sheets]
                if absent_sheets:
                    missing.append((
                        "banners",
                        "quyidagi aytilgan visible varaqlar uchun banner yetishmayapti: "
                        f"{', '.join(absent_sheets)} — ularni bitta bannerning `sheets` "
                        "ro'yxati va tegishli `columns[].sheet` manbalari bilan birlashtir",
                        "AI barcha so'ralgan davr bannerlarini bermadi: "
                        f"{', '.join(absent_sheets)}",
                    ))
            if wants_charts and not spec["charts"]:
                missing.append((
                    "charts",
                    "diagramma so'ralgan edi, lekin `charts` bo'sh qaytdi — "
                    "so'ralgan har bir diagramma uchun `charts` ga blok qo'sh",
                    "AI diagramma bermadi — quyidan «Diagramma» qo'shib o'zingiz sozlashingiz mumkin",
                ))
            # Banner ichidagi ``mini_table`` ham foydalanuvchi so'ragan mini
            # jadvaldir; faqat top-level ``tables`` ni tekshirish to'g'ri
            # javobni asossiz rad etardi.
            if wants_tables and not _spec_tables(spec):
                missing.append((
                    "tables",
                    "mini jadval so'ralgan edi, lekin `tables` bo'sh qaytdi — "
                    "nomlar ustuni va ko'rsatkich ustunlarini `columns` ga "
                    "yozib `tables` ga blok qo'sh (eng yaxshi va eng yomon "
                    "uchun alohida)",
                    "AI mini jadval bermadi — quyidan «Mini jadval» qo'shib o'zingiz sozlashingiz mumkin",
                ))
            fidelity_issues = _prompt_fidelity_issues(spec, prompt_evidence)
            if fidelity_issues:
                missing.append((
                    "prompt",
                    "foydalanuvchi aytgan Excel ma'lumotlari aynan saqlanmadi: "
                    + "; ".join(fidelity_issues),
                    "AI promptdagi aniq Excel ma'lumotlarini to'liq ishlatmadi",
                ))
            if not missing:
                return spec, None
            # Bloklar bor, lekin so'ralganining bir qismi yo'q: ta'rifni saqlab
            # qo'yamiz va modeldan AYNAN o'shani so'raymiz.
            best = spec
            feedback = "; ".join(m[1] for m in missing) + (
                f"; rad etilgan: {'; '.join(dict.fromkeys(rejects))[:300]}" if rejects else ""
            )
            error = " · ".join(m[2] for m in missing)
            logger.warning(
                "dashboard_files: %s bo'sh chiqdi (%s urinish)",
                ", ".join(m[0] for m in missing),
                attempt,
            )
            continue
        feedback = "; ".join(dict.fromkeys(rejects))[:500] or "blok berilmadi"
        error = f"AI bergan bloklar jadvalga mos kelmadi ({feedback}) — avtomatik dashboard ishlatildi"
        logger.warning("dashboard_files: spec bo'sh chiqdi (%s urinish): %s", attempt, feedback)

    fallback = fallback_spec(
        parsed,
        include_banner=wants_banners,
        banner_sheets=expected_banner_sheets,
    )
    # AI qisman to'g'ri dashboard bergan, lekin aynan so'ralgan bannerni
    # bermagan bo'lsa, KPI/jadvallarni saqlaymiz va bannerni deterministik
    # zaxiradan qo'shamiz. Aks holda timeoutdan keyin `best` tanlanib, banner
    # yana bo'sh qolardi.
    if best is not None:
        if wants_banners and not best.get("banners"):
            best = {**best, "banners": fallback["banners"]}
        result = _with_prompt_evidence_fallback(best, parsed, prompt_evidence)
    else:
        result = _with_prompt_evidence_fallback(fallback, parsed, prompt_evidence)

    # AI javobi yuqorida validate_spec()dan o'tadi, ammo deterministik
    # fallback va prompt-evidence repair keyinroq qo'shiladi. Ular ham aynan
    # shu yakuniy normalizatsiyadan o'tmasdan API schema'siga chiqmasin.
    # Masalan, Excelning 60 belgidan uzun ustun nomi fallback banner labeliga
    # ko'chsa, shu yerda xavfsiz qisqartiriladi va preview 500 bermaydi.
    result, _ = validate_spec(result, parsed, trusted=False)
    return result, error


#: Blok turlarining o'zbekcha nomi — bitta blokni qayta yozdirishda modelga
#: AYNAN qaysi blok ustida ishlayotgani shu nom bilan aytiladi.
BLOCK_LABELS = {
    "banners": "davr ko'rsatkichlari banneri",
    "kpis": "ko'rsatkich kartochkasi",
    "highlights": "eng yaxshi/eng past ro'yxati",
    "charts": "diagramma",
    "tables": "mini jadval",
    "notes": "izoh matni",
}


async def edit_block(
    *,
    kind: str,
    block: dict[str, Any] | None,
    instruction: str,
    title: str,
    admin_prompt: str,
    parsed: dict[str, Any],
    summary_text: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """(yangi blok, xato). BITTA blokni promt bo'yicha qayta yozadi.

    Dashboardning qolgan qismi umuman tegilmaydi: modelga faqat shu blok
    namuna sifatida beriladi va javobdan faqat SHU turdagi birinchi blok
    olinadi. Butun ta'rifni qayta so'rash xavfli edi — model bitta blokni
    to'g'rilayotganda qolganlarini jimgina o'zgartirib yuborardi.
    """
    if kind not in BLOCK_LABELS:
        return None, "noma'lum blok turi"

    empty: dict[str, Any] = {
        "banners": [], "kpis": [], "highlights": [], "charts": [], "notes": [], "tables": [],
    }
    base = {**empty, kind: [block]} if block else None
    label = BLOCK_LABELS[kind]
    spec, error = await generate_spec(
        title=title,
        admin_prompt=admin_prompt,
        user_prompt=(
            f"FAQAT BITTA blok ustida ishlayapsan — «{label}». "
            f"Ko'rsatma: {instruction}\n"
            f"Javobda `{kind}` ro'yxatida AYNAN BITTA blok bo'lsin, qolgan "
            "ro'yxatlarni bo'sh massiv qoldir. Dashboardning boshqa bloklariga "
            "tegma — ular bu javobda umuman ishtirok etmaydi."
        ),
        summary_text=summary_text,
        parsed=parsed,
        base_spec=base,
    )
    if error:
        return None, error
    blocks = spec.get(kind) or []
    if not blocks:
        return None, f"AI so'ralgan {label} blokini qaytarmadi"
    edited = blocks[0]
    if kind == "banners" and isinstance(block, dict):
        # `generate_spec(... trusted=False)` AI yozgan manual raqamlarni ataylab
        # olib tashlaydi. Ammo mavjud blokdagi manual ustunlar AI'niki emas —
        # ularni foydalanuvchi kiritgan. Oddiy sarlavha/uslub tahriri shu
        # qiymatlarni o'chirmasligi uchun avvalgi joylariga qaytaramiz.
        manual_columns = [
            (index, column)
            for index, column in enumerate(block.get("columns") or [])
            if isinstance(column, dict) and column.get("source") == "manual"
        ]
        if manual_columns:
            edited_columns = [
                column
                for column in (edited.get("columns") or [])
                if not (
                    isinstance(column, dict)
                    and any(column.get("key") == manual.get("key") for _, manual in manual_columns)
                )
            ]
            for index, manual in manual_columns:
                edited_columns.insert(min(index, len(edited_columns)), manual)
            edited = {**edited, "columns": edited_columns[:10]}
    return edited, None


async def build(
    *,
    title: str,
    admin_prompt: str,
    user_prompt: str | None = None,
    summary_text: str | None = None,
    parsed: dict[str, Any],
    spec: dict[str, Any] | None = None,
    regenerate: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], str | None, bool]:
    """(spec, dashboard, xato, ta'rif qaytadan tuzildimi).

    Uch holat:
      • saqlangan spec bor va `regenerate=False` — LLM CHAQIRILMAYDI, faqat
        qayta hisoblanadi. Odatdagi yo'l: xodim jadval yuklaydi, dashboard
        tarkibi o'zgarmaydi, faqat raqamlar yangilanadi.
      • `regenerate=True` (xodim qo'shimcha ko'rsatma yozgan) — mavjud ta'rif
        LLM'ga NAMUNA sifatida beriladi va ustiga so'ralgani qo'shiladi.
      • spec umuman yo'q — ta'rif shu fayl va promt bo'yicha tuziladi.

    Oxirgi qiymat (`generated`) chaqiruvchiga kerak: ta'rif qaytadan tuzilgan
    bo'lsa uni saqlab qo'yish kerak, aks holda keyingi yuklamada dashboard
    yana boshqacha chiqardi.
    """
    error: str | None = None
    effective: dict[str, Any] | None = None
    if spec:
        effective, _ = validate_spec(spec, parsed)

    must_generate = regenerate or effective is None or is_empty(effective)
    if must_generate:
        previous = effective
        effective, error = await generate_spec(
            title=title,
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            summary_text=summary_text,
            parsed=parsed,
            base_spec=previous,
        )
        # Mavjud ta'rif bo'lgan bo'lsa natija ALMASHTIRILMAYDI, birlashtiriladi:
        # xodimning bitta qo'shimcha jumlasi admin sozlagan bloklarni o'chirib
        # yuborishi mumkin emas (model ba'zan ta'rifning bir qismini tashlab
        # ketardi). Bloklarni o'chirish faqat tahrirlagich orqali.
        if previous and not is_empty(previous) and error is None:
            effective, _ = validate_spec(merge_specs(previous, effective), parsed)
    return effective, compute(effective, parsed), error, must_generate
