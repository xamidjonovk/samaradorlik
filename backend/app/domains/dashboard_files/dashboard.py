"""Excel + promt → dashboard (ko'rsatkich bloklari va eng yaxshi/yomon ro'yxatlar).

`analysis.py` shu faylning matnli xulosasini yozadi, bu modul esa uni RAQAMLAR
bilan ko'rsatadi: bir nechta yirik ko'rsatkich bloki va «eng yaxshi / eng past»
ro'yxatlari.

ASOSIY QOIDA — `data_reports/analysis.py` bilan bir xil: LLM faqat NIMANI
ko'rsatishni tanlaydi (qaysi ustun, qanday jamlash, qanday nomlash). Raqamning
o'zi HAR DOIM shu yerda, jadval qatorlaridan hisoblanadi. Shuning uchun
modelning «o'ylab topgan» raqami dashboardga tusha olmaydi, o'ylab topgan
ustun nomi esa tekshiruvda tushib qoladi.

Ikki bosqich ataylab ajratilgan:

  `generate_spec()` — LLM (yoki zaxira qoida) bilan SPEC tuziladi. Spec — bu
      dashboardning ta'rifi: qaysi ustundan qanday blok chiqadi.
  `compute()`       — spec + jadval → ko'rsatiladigan raqamlar. LLM'siz, tez.

Nega ajratilgan: admin topshiriq yaratayotganda shablon fayl bo'yicha spec bir
marta tuziladi va u tahrirlanib saqlanadi (`DashboardItem.dashboard_spec`).
Keyin xodim har safar yangi fayl yuklaganda faqat `compute()` ishlaydi — ya'ni
dashboard avtomatik yangilanadi, ko'rinishi esa davrdan davrga o'zgarmaydi.
Spec saqlanmagan bo'lsa, o'sha faylning o'zidan yangi spec tuziladi.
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
AGGREGATES = {"sum", "avg", "max", "min", "count"}

#: Blok ranglari. Front shu nomlarni o'z palitrasiga bog'laydi.
TONES = {"primary", "success", "warning", "danger", "info"}

#: Ko'rsatkich bloklari soni. Ko'proq bo'lsa ekranda «raqamlar devori» paydo
#: bo'lib, eng muhimi ko'zga tashlanmay qoladi.
MAX_KPIS = 6

#: «Eng yaxshi / eng past» bloklari va har biridagi qatorlar soni.
MAX_HIGHLIGHTS = 4
MAX_HIGHLIGHT_ROWS = 5

#: LLM'ga beriladigan namuna qatorlar — ma'noni tushunishga yetadi, qimmat emas.
SAMPLE_ROWS = 12


_SYSTEM = """Sen hokimlik uchun ishlaydigan ma'lumot tahlilchisisan. Foydalanuvchi
Excel jadvalining ustunlari va namuna qatorlarini beradi. Vazifang — shu
jadvaldan RAHBAR uchun dashboard tuzish: eng muhim umumiy ko'rsatkichlar va
eng yaxshi / eng past hudud yoki toifalar.

FAQAT JSON qaytar, boshqa hech narsa yozma. Format:
{
  "kpis": [
    {"label": "blok nomi (o'zbekcha, qisqa)",
     "column": "ustun nomi",
     "aggregate": "sum|avg|max|min|count",
     "unit": "so'm|ta|%|(bo'sh)",
     "tone": "primary|success|warning|danger|info"}
  ],
  "highlights": [
    {"title": "blok sarlavhasi (masalan: Eng yaxshi hududlar)",
     "category_column": "nom/hudud/toifa ustuni",
     "value_column": "o'lchanadigan ustun",
     "aggregate": "sum|avg|max|min|count",
     "direction": "best|worst",
     "unit": "so'm|ta|%|(bo'sh)"}
  ]
}

MAJBURIY qoidalar:
- Ustun nomlarini FAQAT "MAVJUD USTUNLAR" ro'yxatidan, AYNAN xuddi shu
  yozilishda ol. Nom to'qib chiqarma, qisqartirma, tarjima qilma.
- RAQAM YOZMA. Sen faqat qaysi ustundan qanday ko'rsatkich chiqishini
  aytasan; hisoblashni tizim o'zi bajaradi.
- 3 tadan 6 tagacha `kpis` ber — eng muhimlari, takrorlanmasin.
- `highlights`: 1 tadan 4 tagacha. Odatda bittasi "best", bittasi "worst"
  bo'lgani ma'qul va ikkalasi bir xil ustunlar juftligiga qurilsin — shunda
  taqqoslash mantiqiy chiqadi.
- `category_column` — matn ustuni (hudud, tuman, tashkilot, toifa nomi).
- `aggregate="count"` dan tashqari holatda `column`/`value_column` faqat
  RAQAMLI ustun bo'lsin.
- `unit` — o'lchov birligining qisqa yozuvi; bilmasang bo'sh qoldir.
- `tone` — ma'noga qarab: umumiy hajm "primary", yaxshi natija "success",
  ogohlantirish "warning", muammo "danger"."""

_USER_TEMPLATE = """Jadval: {title}

MAVJUD USTUNLAR (faqat shu nomlardan foydalan):
{columns}

RAQAMLI ustunlar: {numeric}
MATN/SANA ustunlari: {categorical}

Namuna qatorlar (jami {row_count} ta qator):
{sample}

ADMIN KO'RSATMASI: {admin_prompt}{user_prompt}{summary}"""


# ── spec tekshiruvi ─────────────────────────────────────────────────────────


def _resolver(parsed: dict[str, Any]):
    """LLM aytgan ustun nomini haqiqiy ustunga moslashtiradi.

    Excel sarlavhalari o'lchov birligi va qator uzilishi bilan keladi
    ("Reja\\n(mln so'm)"), model esa uni tekislab qaytaradi — qat'iy
    solishtirish butun blokni yo'q qilardi. Shuning uchun: aynan moslik →
    normallashtirilgan moslik → faqat noyob bo'lsa, bir tomonlama ichki moslik.
    """
    names = [c["name"] for c in parsed.get("columns") or []]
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


def _clean_unit(raw: Any) -> str:
    unit = str(raw or "").strip()
    return "" if unit.lower() in {"(bo'sh)", "(bosh)", "none", "null"} else unit[:24]


def validate_spec(raw: Any, parsed: dict[str, Any]) -> dict[str, Any]:
    """Foydalanuvchi yoki LLM bergan specni jadvalga nisbatan tozalaydi.

    Mavjud bo'lmagan ustunga tayangan blok jimgina tushib qoladi: to'liqmas
    dashboard — noto'g'ri raqam ko'rsatadigan dashboarddan yaxshiroq.
    """
    if not isinstance(raw, dict):
        return {"kpis": [], "highlights": []}

    resolve = _resolver(parsed)
    numeric = {c["name"] for c in parsed.get("columns") or [] if c["type"] == "number"}

    kpis: list[dict[str, Any]] = []
    for item in raw.get("kpis") or []:
        if not isinstance(item, dict):
            continue
        column = resolve(item.get("column"))
        if column is None:
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        if aggregate != "count" and column not in numeric:
            continue
        kpis.append({
            "label": str(item.get("label") or column)[:120],
            "column": column,
            "aggregate": aggregate,
            "unit": _clean_unit(item.get("unit")),
            "tone": item.get("tone") if item.get("tone") in TONES else "primary",
        })
        if len(kpis) >= MAX_KPIS:
            break

    highlights: list[dict[str, Any]] = []
    for item in raw.get("highlights") or []:
        if not isinstance(item, dict):
            continue
        category = resolve(item.get("category_column"))
        value = resolve(item.get("value_column"))
        if category is None or value is None or category == value:
            continue
        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        if aggregate != "count" and value not in numeric:
            continue
        direction = "worst" if item.get("direction") == "worst" else "best"
        highlights.append({
            "title": str(
                item.get("title") or ("Eng yuqori" if direction == "best" else "Eng past")
            )[:120],
            "category_column": category,
            "value_column": value,
            "aggregate": aggregate,
            "direction": direction,
            "unit": _clean_unit(item.get("unit")),
        })
        if len(highlights) >= MAX_HIGHLIGHTS:
            break

    return {"kpis": kpis, "highlights": highlights}


def is_empty(spec: Any) -> bool:
    if not isinstance(spec, dict):
        return True
    return not (spec.get("kpis") or []) and not (spec.get("highlights") or [])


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
    return sum(values)


def _column_values(rows: list[dict[str, Any]], column: str, aggregate: str) -> list[float]:
    if aggregate == "count":
        return [1.0 for r in rows if r.get(column) not in (None, "")]
    out: list[float] = []
    for row in rows:
        num = coerce_number(row.get(column))
        if num is not None:
            out.append(num)
    return out


def compute(spec: dict[str, Any], parsed: dict[str, Any]) -> dict[str, Any]:
    """Spec + jadval → ko'rsatiladigan dashboard. LLM chaqirilmaydi.

    Har safar yangi fayl yuklanganda aynan shu funksiya qayta ishlaydi —
    dashboardning «avtomatik yangilanishi» shu.
    """
    rows = parsed.get("rows") or []

    kpis: list[dict[str, Any]] = []
    for item in spec.get("kpis") or []:
        values = _column_values(rows, item["column"], item["aggregate"])
        kpis.append({
            "label": item["label"],
            "value": round(_aggregate(values, item["aggregate"]), 2),
            "unit": item.get("unit") or "",
            "tone": item.get("tone") or "primary",
            "column": item["column"],
            "aggregate": item["aggregate"],
        })

    highlights: list[dict[str, Any]] = []
    for item in spec.get("highlights") or []:
        buckets: dict[str, list[float]] = {}
        for row in rows:
            raw_key = row.get(item["category_column"])
            if raw_key is None or str(raw_key).strip() == "":
                continue
            key = str(raw_key).strip()
            if item["aggregate"] == "count":
                buckets.setdefault(key, []).append(1.0)
                continue
            num = coerce_number(row.get(item["value_column"]))
            if num is not None:
                buckets.setdefault(key, []).append(num)

        ranked = [
            {"name": name, "value": round(_aggregate(values, item["aggregate"]), 2)}
            for name, values in buckets.items()
        ]
        if not ranked:
            continue
        # Bitta toifadan iborat ro'yxat «eng yaxshi/eng past» degani emas —
        # taqqoslanadigan narsa yo'q, shuning uchun blok chiqarilmaydi.
        if len(ranked) < 2:
            continue
        ranked.sort(key=lambda r: r["value"], reverse=item["direction"] == "best")
        highlights.append({
            "title": item["title"],
            "direction": item["direction"],
            "unit": item.get("unit") or "",
            "value_column": item["value_column"],
            "category_column": item["category_column"],
            "items": ranked[:MAX_HIGHLIGHT_ROWS],
        })

    return {
        "kpis": kpis,
        "highlights": highlights,
        "row_count": parsed.get("row_count") or len(rows),
        "sheet_name": parsed.get("sheet_name"),
    }


# ── spec tuzish ─────────────────────────────────────────────────────────────


def fallback_spec(parsed: dict[str, Any]) -> dict[str, Any]:
    """LLM ishlamasa ham dashboard bo'sh qolmasin.

    Jadvalning o'z tuzilishidan: birinchi raqamli ustunlar — ko'rsatkich
    bloklari, birinchi matn ustuni bo'yicha eng yuqori/eng past ro'yxatlari.
    """
    columns = parsed.get("columns") or []
    numeric = [c["name"] for c in columns if c["type"] == "number"]
    categorical = [c["name"] for c in columns if c["type"] != "number"]

    tones = ["primary", "info", "success", "warning"]
    kpis = [
        {
            "label": name,
            "column": name,
            "aggregate": "sum",
            "unit": "",
            "tone": tones[i % len(tones)],
        }
        for i, name in enumerate(numeric[:4])
    ]
    if not kpis and columns:
        kpis = [{
            "label": "Qatorlar soni",
            "column": columns[0]["name"],
            "aggregate": "count",
            "unit": "ta",
            "tone": "primary",
        }]

    highlights: list[dict[str, Any]] = []
    if categorical and numeric:
        base = {
            "category_column": categorical[0],
            "value_column": numeric[0],
            "aggregate": "sum",
            "unit": "",
        }
        highlights = [
            {**base, "title": f"Eng yuqori — {categorical[0]}", "direction": "best"},
            {**base, "title": f"Eng past — {categorical[0]}", "direction": "worst"},
        ]

    return {"kpis": kpis, "highlights": highlights}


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
            max_output_tokens=2000,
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
        max_tokens=2000,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    return _extract_json("".join(b.text for b in message.content if b.type == "text"))


def _payload(
    *,
    title: str,
    admin_prompt: str,
    user_prompt: str | None,
    summary_text: str | None,
    parsed: dict[str, Any],
) -> str:
    columns = parsed.get("columns") or []
    numeric = [c["name"] for c in columns if c["type"] == "number"]
    categorical = [c["name"] for c in columns if c["type"] != "number"]
    return _USER_TEMPLATE.format(
        title=title or "(nomsiz)",
        columns="\n".join(f'- "{c["name"]}" — {c["type"]}' for c in columns),
        numeric=", ".join(f'"{n}"' for n in numeric) or "(yo'q)",
        categorical=", ".join(f'"{n}"' for n in categorical) or "(yo'q)",
        row_count=parsed.get("row_count") or 0,
        sample=json.dumps((parsed.get("rows") or [])[:SAMPLE_ROWS], ensure_ascii=False, indent=1),
        admin_prompt=admin_prompt or "(ko'rsatma yo'q — jadvalning o'zidan eng muhimini tanla)",
        user_prompt=f"\n\nXODIM QO'SHIMCHA KO'RSATMASI: {user_prompt}" if user_prompt else "",
        summary=(
            f"\n\nSHU FAYL BO'YICHA MATNLI XULOSA:\n{summary_text[:2000]}"
            if summary_text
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
) -> tuple[dict[str, Any], str | None]:
    """(spec, xato). Hech qachon xato ko'tarmaydi — zaxira spec qaytadi."""
    provider = (settings.LLM_PROVIDER or "claude").lower()
    user_msg = _payload(
        title=title,
        admin_prompt=admin_prompt,
        user_prompt=user_prompt,
        summary_text=summary_text,
        parsed=parsed,
    )

    error: str | None = None
    try:
        if provider == "claude":
            if not settings.ANTHROPIC_API_KEY:
                raise RuntimeError("ANTHROPIC_API_KEY sozlanmagan")
            raw = await asyncio.to_thread(_call_claude, _SYSTEM, user_msg)
        else:
            if not settings.GEMINI_API_KEY:
                raise RuntimeError("GEMINI_API_KEY sozlanmagan")
            raw = await asyncio.to_thread(_call_gemini, _SYSTEM, user_msg)
        spec = validate_spec(raw, parsed)
        if not is_empty(spec):
            return spec, None
        error = "AI bergan bloklar jadval ustunlariga mos kelmadi — avtomatik dashboard ishlatildi"
        logger.warning("dashboard_files: dashboard spec bo'sh chiqdi")
    except Exception as exc:  # noqa: BLE001 — dashboard yo'qligi yuklashni buzmasin
        error = f"AI dashboard tuzolmadi: {exc}"
        logger.warning("dashboard_files: dashboard spec failed: %s", exc, exc_info=True)

    return fallback_spec(parsed), error


async def build(
    *,
    title: str,
    admin_prompt: str,
    user_prompt: str | None = None,
    summary_text: str | None = None,
    parsed: dict[str, Any],
    spec: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str | None]:
    """(spec, dashboard, xato).

    Tayyor spec berilsa — LLM chaqirilmaydi, faqat qayta hisoblanadi. Aynan
    shu yo'l xodim fayl yuklaganda ishlaydi: dashboard darhol va bir xil
    ko'rinishda yangilanadi.
    """
    error: str | None = None
    effective = validate_spec(spec, parsed) if spec else None
    if effective is None or is_empty(effective):
        effective, error = await generate_spec(
            title=title,
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            summary_text=summary_text,
            parsed=parsed,
        )
    return effective, compute(effective, parsed), error
