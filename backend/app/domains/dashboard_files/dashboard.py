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
from typing import Any

from app.domains.data_reports.excel import coerce_number, normalize_header
from app.shared.core.config import settings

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

#: Ko'rsatkich bloklari soni. Ko'proq bo'lsa ekranda «raqamlar devori» paydo
#: bo'lib, eng muhimi ko'zga tashlanmay qoladi.
MAX_KPIS = 8

#: «Eng yaxshi / eng past» bloklari va har biridagi qatorlar soni.
MAX_HIGHLIGHTS = 4
MAX_HIGHLIGHT_ROWS = 5
#: Admin blokdagi qatorlar sonini shu oraliqda o'zgartira oladi.
MIN_HIGHLIGHT_ROWS = 2
HIGHLIGHT_ROWS_CEILING = 10

#: Erkin matnli izoh bloklari (admin yozadi, jadvaldan olinmaydi).
MAX_NOTES = 4

#: «Mini jadval» bloklari — reja/amalda/foiz ustunli reyting jadvali.
#: «Eng yaxshi/eng past» ro'yxatidan farqi: u BITTA raqamni ko'rsatadi, bu esa
#: rejani, faktni va bajarilish foizini bir qatorda beradi — rahbar aynan shu
#: uchtasini birga so'raydi.
MAX_TABLES = 4
MAX_TABLE_ROWS = 5
MIN_TABLE_ROWS = 2
TABLE_ROWS_CEILING = 20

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


_SYSTEM = """Sen hokimlik uchun ishlaydigan ma'lumot tahlilchisisan. Foydalanuvchi
Excel faylining VARAQLARI, ustunlari va namuna qatorlarini beradi. Vazifang —
FOYDALANUVCHI KO'RSATMASIDA aytilgan dashboardni tuzish.

FAQAT JSON qaytar, boshqa hech narsa yozma. Format:
{
  "kpis": [
    {"label": "blok nomi (o'zbekcha, qisqa)",
     "sheet": "varaq nomi",
     "column": "ustun nomi",
     "aggregate": "sum|avg|max|min|count|first",
     "row_column": "(ixtiyoriy) qator tanlanadigan ustun",
     "row_value": "(ixtiyoriy) o'sha ustundagi qiymat",
     "unit": "so'm|ta|%|(bo'sh)",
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
     "unit": "so'm|ta|%|(bo'sh)"}
  ],
  "charts": [
    {"title": "diagramma sarlavhasi",
     "sheet": "varaq nomi",
     "type": "bar|hbar|line|area|pie",
     "x_column": "kategoriya yoki sana ustuni",
     "y_columns": ["o'lchanadigan ustun", "..."],
     "aggregate": "sum|avg|max|min|count",
     "row_from": null, "row_to": null, "skip_totals": true,
     "unit": "so'm|ta|%|(bo'sh)"}
  ],
  "tables": [
    {"title": "jadval sarlavhasi (masalan: Eng yaxshi 5 ta hudud)",
     "sheet": "varaq nomi",
     "category_column": "nom/hudud/tashkilot ustuni",
     "plan_column": "REJA (prognoz) ustuni",
     "fact_column": "AMALDA (fakt) ustuni",
     "category_label": "jadval sarlavhasidagi 1-ustun nomi",
     "plan_label": "jadval sarlavhasidagi 2-ustun nomi",
     "fact_label": "jadval sarlavhasidagi 3-ustun nomi",
     "percent_label": "jadval sarlavhasidagi 4-ustun nomi (odatda: Foiz)",
     "aggregate": "sum|avg|max|min",
     "direction": "best|worst",
     "limit": 5,
     "row_from": null, "row_to": null, "skip_totals": true,
     "unit": "so'm|ta|(bo'sh)"}
  ]
}

MAJBURIY qoidalar:
1. KO'RSATMAGA AYNAN AMAL QIL. Unda nima so'ralgan bo'lsa — o'sha bo'lsin:
   qaysi varaq, qaysi ustun, qanday taqqoslash, qanday diagramma. Ko'rsatmada
   aytilgan har bir talab uchun alohida blok ber.
2. Ko'rsatmada varaq nomi aytilgan bo'lsa (masalan "2-varaqdan ol",
   "Hududlar varag'i bo'yicha"), o'sha blokning `sheet` maydoniga AYNAN
   o'sha varaq nomini yoz. Aytilmagan bo'lsa ham `sheet` ni har doim to'ldir.
3. Varaq va ustun nomlarini FAQAT quyidagi ro'yxatdan, AYNAN xuddi shu
   yozilishda ol. Nom to'qib chiqarma, qisqartirma, tarjima qilma.
3a. Ko'rsatmada ustun HARFI aytilsa («E, F, G, H ustunlarni ol»), ro'yxatdagi
   o'sha harfli ustunni top va uning TO'LIQ NOMINI yoz — javobda harf emas,
   nom bo'lishi kerak.
4. RAQAM YOZMA. Sen faqat qaysi ustundan qanday ko'rsatkich chiqishini
   aytasan; hisoblashni tizim o'zi bajaradi.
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
9. 3 tadan 8 tagacha `kpis`, 1 tadan 4 tagacha `highlights` ber.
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
11. MINI JADVAL (`tables`). Ko'rsatmada «mini jadval», «jadval ko'rinishida»,
   «reja va amalda», «bajarilish foizi», «eng yaxshi/eng yomon N ta ...»
   so'ralsa — `highlights` EMAS, `tables` ber. Farqi: `highlights` bitta
   raqamli ro'yxat, `tables` esa nom + reja + amalda + foiz ustunli jadval.
11a. `plan_column` — «Reja», «Прогноз», «Режа», «Belgilangan» kabi ustun;
   `fact_column` — «Amalda», «Fakt», «Ижро», «Бажарилди» kabi ustun. Ikkalasi
   ham RAQAMLI bo'lsin. Ikkalasidan biri jadvalda yo'q bo'lsa `tables` berma.
11b. Foizni SEN HISOBLAMA — tizim uni amalda/reja dan o'zi chiqaradi va
   jadvalni AYNAN o'sha foiz bo'yicha tartiblaydi.
11c. «Eng yaxshi va eng yomon N ta» so'ralsa IKKITA blok ber: biri
   `direction: "best"`, ikkinchisi `direction: "worst"`, `limit` esa
   so'ralgan son (aytilmasa 5). Rang tizim tomonidan qo'yiladi: best —
   yashil, worst — qizil.
11d. USTUN SARLAVHALARI (`*_label`) — jadvalda ko'rinadigan matn. Ularni
   QOTIB QOLGAN «Nomi/Reja/Amalda» deb yozma:
   • ko'rsatmada sarlavha aytilgan bo'lsa («ustunlar: Tuman, Prognoz,
     Ijro, Bajarilish») — AYNAN o'sha so'zlarni yoz;
   • aytilmagan bo'lsa — Excel ustunining O'Z NOMINI qisqartirib yoz
     («Инвестиция режаси (млрд сўм)» → «Reja (mlrd so'm)»), ya'ni
     `category_label` ni `category_column` dan, `plan_label` ni
     `plan_column` dan, `fact_label` ni `fact_column` dan ol;
   • `percent_label` — odatda «Foiz», lekin ko'rsatmada boshqacha aytilsa
     («bajarilish %», «ижро фоизи») o'shani yoz.
   Har bir sarlavha qisqa bo'lsin (2-3 so'z)."""

_USER_TEMPLATE = """Fayl: {title}

VARAQLAR VA USTUNLAR (faqat shu nomlardan foydalan):
{sheets}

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


def _default_sheet(workbook: dict[str, Any]) -> dict[str, Any] | None:
    """Varaq ko'rsatilmaganda ishlatiladigan varaq — eng ko'p ma'lumotlisi.

    «Eng kattasi» qoidasi `excel._pick_sheet` bilan bir xil mantiqda: muqova
    yoki ko'rsatma varag'i odatda kichkina bo'ladi.
    """
    sheets = workbook.get("sheets") or []
    if not sheets:
        return None
    return max(sheets, key=lambda s: (s.get("row_count") or 0) * len(s.get("columns") or []))


def _sheet_resolver(workbook: dict[str, Any]):
    """Varaq nomini haqiqiy varaqqa moslashtiradi.

    Model varaq nomini «2-varaq», «Hududlar » kabi yozishi mumkin, shuning
    uchun aynan moslik → normallashtirilgan moslik → noyob ichki moslik →
    tartib raqami («2-varaq») bo'yicha qidiriladi. Topilmasa asosiy varaq
    qaytadi: noto'g'ri varaqdan raqam olishdan ko'ra, asosiy varaqni ishlatib
    blokni saqlab qolgan ma'qul (ustun nomlari baribir tekshiriladi).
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
        # «2-varaq» / «varaq 2» / «sheet 3» — tartib raqami bo'yicha.
        match = re.search(r"(\d+)", key)
        if match:
            idx = int(match.group(1)) - 1
            if 0 <= idx < len(sheets):
                return sheets[idx]
        return fallback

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


# ── spec tekshiruvi ─────────────────────────────────────────────────────────


def validate_spec(raw: Any, parsed: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """(spec, rad etilganlar). Specni jadvalga nisbatan tozalaydi.

    Mavjud bo'lmagan ustunga tayangan blok tushib qoladi: to'liqmas dashboard —
    noto'g'ri raqam ko'rsatadigan dashboarddan yaxshiroq. Rad etish sabablari
    qaytariladi — ular LLM'ga ikkinchi urinishda ko'rsatiladi.
    """
    workbook = as_workbook(parsed)
    rejects: list[str] = []
    if not isinstance(raw, dict) or not (workbook.get("sheets") or []):
        return {"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []}, rejects

    pick_sheet = _sheet_resolver(workbook)

    kpis: list[dict[str, Any]] = []
    for item in raw.get("kpis") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            continue

        # Qo'lda kiritilgan ko'rsatkich: jadvalda yo'q, lekin dashboardda
        # kerak bo'ladigan raqam (masalan yillik reja). AI bunday blok bera
        # olmaydi — uni faqat admin qo'shadi, shuning uchun «raqam har doim
        # jadvaldan» qoidasi buzilmaydi: bu raqam odam kiritgan, o'ylab
        # topilgan emas.
        if item.get("source") == "manual":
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
        })
        if len(highlights) >= MAX_HIGHLIGHTS:
            break

    charts: list[dict[str, Any]] = []
    for item in raw.get("charts") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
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
        })
        if len(charts) >= MAX_CHARTS:
            break

    # Mini jadvallar — nom / reja / amalda / foiz. Reja va fakt ustunlarining
    # IKKALASI ham kerak: bittasi yo'q bo'lsa foizni hisoblab bo'lmaydi va
    # blokning butun ma'nosi yo'qoladi, shuning uchun bunday blok o'tmaydi.
    tables: list[dict[str, Any]] = []
    for item in raw.get("tables") or []:
        if not isinstance(item, dict):
            continue
        sheet = pick_sheet(item.get("sheet"))
        if sheet is None:
            continue
        resolve = _column_resolver(sheet)
        category = resolve(item.get("category_column"))
        plan = resolve(item.get("plan_column"))
        fact = resolve(item.get("fact_column"))
        if category is None or plan is None or fact is None:
            rejects.append(
                f'mini jadval uchun "{item.get("category_column")}"/'
                f'"{item.get("plan_column")}"/"{item.get("fact_column")}" topilmadi'
            )
            continue
        if plan == fact:
            rejects.append("mini jadvalda reja va amalda ustuni bir xil")
            continue
        numeric = _numeric_names(sheet)
        non_numeric = [c for c in (plan, fact) if c not in numeric]
        if non_numeric:
            rejects.append(f"mini jadvalda raqamli emas: {', '.join(non_numeric)}")
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        direction = "worst" if item.get("direction") == "worst" else "best"
        try:
            limit = int(item.get("limit") or MAX_TABLE_ROWS)
        except (TypeError, ValueError):
            limit = MAX_TABLE_ROWS
        tables.append({
            "title": str(
                item.get("title")
                or ("Eng yaxshi ko'rsatkichlar" if direction == "best" else "Eng past ko'rsatkichlar")
            )[:120],
            "sheet": sheet["sheet_name"],
            "category_column": category,
            "plan_column": plan,
            "fact_column": fact,
            # Ustun sarlavhalari. Berilmasa jadvalning O'Z ustun nomi olinadi —
            # «Nomi/Reja/Amalda» degan qotib qolgan matn hech qayerda yozilmagan,
            # chunki har bir hisobotda ular boshqacha ataladi.
            "category_label": _label(item.get("category_label"), category),
            "plan_label": _label(item.get("plan_label"), plan),
            "fact_label": _label(item.get("fact_label"), fact),
            "percent_label": _label(item.get("percent_label"), "Foiz"),
            "aggregate": aggregate,
            "direction": direction,
            "limit": max(MIN_TABLE_ROWS, min(TABLE_ROWS_CEILING, limit)),
            **_row_scope(item),
            "unit": _clean_unit(item.get("unit")),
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
        "kpis": kpis,
        "highlights": highlights,
        "charts": charts,
        "notes": notes,
        "tables": tables,
    }, rejects


def is_empty(spec: Any) -> bool:
    if not isinstance(spec, dict):
        return True
    return not any(
        spec.get(key) for key in ("kpis", "highlights", "charts", "notes", "tables")
    )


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

    folded = {
        key: {col: round(_aggregate(vals, aggregate), 2) for col, vals in cols.items()}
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

    kpis: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("kpis") or []):
        if item.get("source") == "manual":
            # Admin qo'lda kiritgan raqam — jadvaldan qidirilmaydi.
            kpis.append({
                "label": item["label"],
                "value": round(float(item.get("manual_value") or 0), 2),
                "unit": item.get("unit") or "",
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
            "value": round(_aggregate(values, item["aggregate"]), 2),
            "unit": item.get("unit") or "",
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
            "value_column": item["value_column"],
            "category_column": item["category_column"],
            "sheet": sheet_name,
            "index": position,
            "items": ranked[:max(MIN_HIGHLIGHT_ROWS, min(HIGHLIGHT_ROWS_CEILING, limit))],
        })

    # Mini jadval: nom · reja · amalda · foiz. Foiz SHU YERDA hisoblanadi
    # (fakt / reja × 100) va tartiblash AYNAN shu foiz bo'yicha ketadi — bu
    # blokning butun mazmuni shunda.
    tables: list[dict[str, Any]] = []
    for position, item in enumerate(spec.get("tables") or []):
        rows, sheet_name = rows_of(item)
        value_columns = [item["plan_column"], item["fact_column"]]
        scoped = data_rows(
            rows,
            row_from=item.get("row_from"),
            row_to=item.get("row_to"),
            skip_totals=item.get("skip_totals", True),
            label_column=item["category_column"],
            value_columns=value_columns,
        )
        order, folded = _group(
            scoped, item["category_column"], value_columns, item.get("aggregate") or "sum"
        )
        ranked: list[dict[str, Any]] = []
        for key in order:
            plan = folded[key][item["plan_column"]]
            fact = folded[key][item["fact_column"]]
            # Reja nol bo'lsa foiz yo'q (nolga bo'lish). Bunday qator
            # tartiblanmaydi — «foiz bo'yicha eng yaxshi 5 ta» degan blokda
            # foizi yo'q qator birinchi o'ringa chiqib qolishi mumkin emas.
            if not plan:
                continue
            ranked.append({
                "name": key,
                "plan": plan,
                "fact": fact,
                "percent": round(fact / plan * 100, 1),
            })
        # Bitta qatorli «reyting» taqqoslash emas — highlights bilan bir xil qoida.
        if len(ranked) < MIN_TABLE_ROWS:
            continue
        ranked.sort(key=lambda r: r["percent"], reverse=item.get("direction") == "best")
        limit = int(item.get("limit") or MAX_TABLE_ROWS)
        tables.append({
            "title": item["title"],
            "direction": item.get("direction") or "best",
            "unit": item.get("unit") or "",
            "category_column": item["category_column"],
            "plan_column": item["plan_column"],
            "fact_column": item["fact_column"],
            # Sarlavhalar ta'rifdan keladi; eski (label'siz) ta'riflar uchun
            # ustun nomining o'ziga tushadi, «Foiz» esa yagona standart matn.
            "category_label": item.get("category_label") or item["category_column"],
            "plan_label": item.get("plan_label") or item["plan_column"],
            "fact_label": item.get("fact_label") or item["fact_column"],
            "percent_label": item.get("percent_label") or "Foiz",
            "sheet": sheet_name,
            "index": position,
            "rows": ranked[: max(MIN_TABLE_ROWS, min(TABLE_ROWS_CEILING, limit))],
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
                rest[y] = round(sum(float(p.get(y) or 0) for p in tail), 2)
            points = head + [rest]
        charts.append({
            "type": item["type"],
            "title": item["title"],
            "x_key": "x",
            "x_label": item["x_column"],
            "series": y_cols,
            "aggregate": item["aggregate"],
            "unit": item.get("unit") or "",
            "sheet": sheet_name,
            "index": position,
            "data": points,
        })

    return {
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


def fallback_spec(parsed: dict[str, Any]) -> dict[str, Any]:
    """LLM ishlamasa ham dashboard bo'sh qolmasin.

    Asosiy varaqning tuzilishidan: birinchi raqamli ustunlar — ko'rsatkich
    bloklari, birinchi matn ustuni bo'yicha eng yuqori/eng past ro'yxatlari va
    bitta ustunli diagramma.
    """
    workbook = as_workbook(parsed)
    sheet = _default_sheet(workbook)
    if sheet is None:
        return {"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []}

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
    charts: list[dict[str, Any]] = []
    if categorical and numeric:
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
    # to'ldirib tashlaydi. Zaxira ta'rif faqat raqamlarni ko'rsatadi, kerak
    # bo'lsa admin (yoki xodim) tahrirlagichdan diagramma qo'shadi.

    # Mini jadval ham ATAYLAB qo'shilmaydi: u reja/fakt juftligini talab qiladi
    # va uni ustun nomidan taxmin qilish noto'g'ri raqam berish xavfini
    # tug'diradi. So'ralsa AI beradi, yoki tahrirlagichdan qo'lda qo'shiladi.
    return {"kpis": kpis, "highlights": highlights, "charts": charts, "notes": [], "tables": []}


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("javobda JSON topilmadi")
    return json.loads(text[start:end + 1])


def _call_gemini(system: str, user_msg: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_BATCH_FALLBACK_MODEL,
        contents=f"{system}\n\n{user_msg}",
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            # Ko'p varaqli fayl uchun spec uzun bo'ladi (kpis + highlights +
            # charts): 2000 tokenda javob yarmida kesilib, JSON buzilardi.
            max_output_tokens=6000,
            # `analysis.py` dagi bilan bir xil sabab: thinking yoqiq bo'lsa
            # butun token budjeti mulohazaga ketib, matn bo'sh qaytadi.
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    return _extract_json(response.text or "")


def _call_claude(system: str, user_msg: str) -> dict[str, Any]:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    message = client.messages.create(
        model=settings.DATA_REPORT_AI_MODEL or settings.AI_MODEL,
        max_tokens=6000,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    return _extract_json("".join(b.text for b in message.content if b.type == "text"))


def _column_letter(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA. Excel ustun harfi."""
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _sheet_block(sheet: dict[str, Any]) -> str:
    columns = sheet.get("columns") or []
    numeric = [c["name"] for c in columns if c["type"] == "number"]
    categorical = [c["name"] for c in columns if c["type"] != "number"]
    lines = [
        f'### VARAQ: "{sheet["sheet_name"]}" ({sheet.get("row_count") or 0} qator)',
        "Ustunlar:",
        # Harf ham beriladi: ko'rsatmalarda ustun ko'pincha «E, F, G ustunlarni
        # ol» deb harf bilan aytiladi, nom bilan emas.
        *[f'  - {_column_letter(i)}: "{c["name"]}" — {c["type"]}' for i, c in enumerate(columns)],
        f'  RAQAMLI: {", ".join(chr(34) + n + chr(34) for n in numeric) or "(yo\'q)"}',
        f'  MATN/SANA: {", ".join(chr(34) + n + chr(34) for n in categorical) or "(yo\'q)"}',
        "Namuna qatorlar:",
        json.dumps((sheet.get("rows") or [])[:SAMPLE_ROWS], ensure_ascii=False, indent=1),
    ]
    return "\n".join(lines)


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
) -> str:
    workbook = as_workbook(parsed)
    return _USER_TEMPLATE.format(
        title=title or "(nomsiz)",
        sheets="\n\n".join(_sheet_block(s) for s in workbook.get("sheets") or []),
        summary=(
            _base_spec_block(base_spec)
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
    provider = (settings.LLM_PROVIDER or "claude").lower()
    error: str | None = None
    feedback: str | None = None
    # Diagramma so'ralganmi. So'ralgan bo'lsa `charts: []` javob ham nosozlik —
    # ilgari u jimgina o'tib ketardi (kpis bo'lgani uchun spec «bo'sh emas»
    # sanalardi), foydalanuvchi esa diagrammasiz dashboard olib, sababini
    # bilmasdi.
    asked = f"{admin_prompt or ''} {user_prompt or ''}"
    wants_charts = bool(_CHART_WORDS.search(asked))
    wants_tables = bool(_TABLE_WORDS.search(asked))
    best: dict[str, Any] | None = None

    for attempt in (1, 2):
        user_msg = _payload(
            title=title,
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            summary_text=summary_text,
            parsed=parsed,
            feedback=feedback,
            base_spec=base_spec,
        )
        try:
            if provider == "claude":
                if not settings.ANTHROPIC_API_KEY:
                    raise RuntimeError("ANTHROPIC_API_KEY sozlanmagan")
                raw = await asyncio.to_thread(_call_claude, _SYSTEM, user_msg)
            else:
                if not settings.GEMINI_API_KEY:
                    raise RuntimeError("GEMINI_API_KEY sozlanmagan")
                raw = await asyncio.to_thread(_call_gemini, _SYSTEM, user_msg)
        except Exception as exc:  # noqa: BLE001 — dashboard yo'qligi yuklashni buzmasin
            error = f"AI dashboard tuzolmadi: {exc}"
            logger.warning(
                "dashboard_files: spec failed on attempt %s: %s", attempt, exc, exc_info=True
            )
            break  # transport/auth xatosi qayta urinishda ham tuzalmaydi

        spec, rejects = validate_spec(raw, parsed)
        if not is_empty(spec):
            # So'ralgan-u berilmagan blok turlari. Bo'sh bo'lsa — hammasi joyida.
            missing: list[tuple[str, str, str]] = []
            if wants_charts and not spec["charts"]:
                missing.append((
                    "charts",
                    "diagramma so'ralgan edi, lekin `charts` bo'sh qaytdi — "
                    "so'ralgan har bir diagramma uchun `charts` ga blok qo'sh",
                    "AI diagramma bermadi — quyidan «Diagramma» qo'shib o'zingiz sozlashingiz mumkin",
                ))
            if wants_tables and not spec["tables"]:
                missing.append((
                    "tables",
                    "mini jadval so'ralgan edi, lekin `tables` bo'sh qaytdi — "
                    "nom/reja/amalda ustunlarini topib `tables` ga blok qo'sh "
                    "(eng yaxshi va eng yomon uchun alohida)",
                    "AI mini jadval bermadi — quyidan «Mini jadval» qo'shib o'zingiz sozlashingiz mumkin",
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

    # Ikkinchi urinishda ham diagramma chiqmasa — KPI'lari bor ta'rif zaxira
    # ta'rifdan yaxshiroq, shuning uchun o'sha qaytadi.
    return best or fallback_spec(parsed), error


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
        effective, error = await generate_spec(
            title=title,
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            summary_text=summary_text,
            parsed=parsed,
            base_spec=effective,
        )
    return effective, compute(effective, parsed), error, must_generate
