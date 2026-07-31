"""Sheet → chart specs.

The LLM only ever chooses *what* to plot (which column on x, which measures on
y, which chart type, what to call it). It never returns numbers. Every series
is computed here from the parsed rows, so a hallucinated figure cannot reach
the dashboard — and a hallucinated *column* is dropped by validation.

If the LLM is unavailable or returns nothing usable, `_fallback_charts` still
produces a sensible bar/line chart, so an upload is never a dead end.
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

CHART_TYPES = {"bar", "line", "area", "pie"}
AGGREGATES = {"sum", "avg", "count", "none"}
MAX_CHARTS = 6
#: Categories per chart. Beyond this a bar chart is unreadable, so we keep the
#: top N by magnitude and fold the rest into "Boshqalar".
MAX_CATEGORIES = 30
#: Sample rows handed to the LLM — enough to infer meaning, small enough to stay cheap.
SAMPLE_ROWS = 15

_SYSTEM = """Sen tajribali ma'lumot tahlilchisisan. Foydalanuvchi Excel jadvalining
ustunlari va namuna qatorlarini beradi. Vazifang — shu jadvaldan qanday
grafiklar qurish kerakligini hal qilish va muhim xulosalarni topish.

FAQAT JSON qaytar, boshqa hech narsa yozma. Format:
{
  "summary": "1-2 gap: jadval nima haqida",
  "insights": ["raqamga asoslangan xulosa 1", "xulosa 2", "xulosa 3"],
  "charts": [
    {
      "type": "bar|line|area|pie",
      "title": "grafik sarlavhasi (o'zbekcha)",
      "x_column": "ustun nomi",
      "y_columns": ["o'lchanadigan ustun nomi", "..."],
      "aggregate": "sum|avg|count|none"
    }
  ]
}

MAJBURIY qoidalar:
- `x_column` va `y_columns` da FAQAT "MAVJUD USTUNLAR" ro'yxatidagi nomlarni,
  AYNAN xuddi shu yozilishda ishlat. Nom to'qib chiqarma, qisqartirma,
  tarjima qilma, o'lchov birligini olib tashlama.
- `y_columns` — faqat RAQAMLI deb belgilangan ustunlar
  (aggregate="count" bo'lsa istalgan ustun bo'lishi mumkin).
- `x_column` — odatda MATN yoki SANA ustuni (kategoriya/davr).
- 3 tadan 5 tagacha TURLI grafik ber. Bir xil ustunni takrorlab, faqat
  turini o'zgartirgan grafiklar berma — har biri boshqa savolga javob bersin.
- Grafik turini mazmunga qarab tanla:
  * vaqt/oy/sana bo'yicha dinamika → "line"
  * kategoriyalarni taqqoslash → "bar"
  * umumiy hajmning o'sishi → "area"
  * butunning ulushlari (5-8 kategoriya) → "pie"
- `x_column` qiymatlari takrorlansa aggregate="sum" yoki "avg" qo'y;
  har bir qator noyob bo'lsa aggregate="none".
- insights: aniq raqam va nomlar bilan ("Fevralda fakt rejadan 8% oshdi"),
  umumiy gap emas ("ko'rsatkichlar yaxshi").
- Agar RAQAMLI ustun umuman bo'lmasa, aggregate="count" bilan matn ustunini
  sanaydigan grafik ber."""

_USER_TEMPLATE = """Jadval: {title}

MAVJUD USTUNLAR (faqat shu nomlardan foydalan):
{columns}

RAQAMLI ustunlar: {numeric}
MATN/SANA ustunlari: {categorical}

Namuna qatorlar (jami {row_count} ta qator):
{sample}

Foydalanuvchi ko'rsatmasi: {prompt}{feedback}"""


def _prompt_payload(
    title: str,
    prompt: str | None,
    parsed: dict[str, Any],
    feedback: str | None = None,
) -> str:
    columns = "\n".join(
        f'- "{c["name"]}" — {c["type"]}' for c in parsed["columns"]
    )
    numeric = [c["name"] for c in parsed["columns"] if c["type"] == "number"]
    categorical = [c["name"] for c in parsed["columns"] if c["type"] != "number"]
    sample = json.dumps(parsed["rows"][:SAMPLE_ROWS], ensure_ascii=False, indent=1)
    return _USER_TEMPLATE.format(
        title=title,
        columns=columns,
        numeric=", ".join(f'"{n}"' for n in numeric) or "(yo'q)",
        categorical=", ".join(f'"{n}"' for n in categorical) or "(yo'q)",
        row_count=parsed["row_count"],
        sample=sample,
        prompt=prompt or "(ko'rsatma berilmagan — jadvalning o'zidan eng muhim ko'rsatkichlarni tanla)",
        feedback=f"\n\nOLDINGI URINISH RAD ETILDI: {feedback}\nUstun nomlarini yuqoridagi ro'yxatdan AYNAN ko'chir." if feedback else "",
    )


# ── LLM plumbing ────────────────────────────────────────────────────────────
# Mirrors app/celery/tasks/ai_analysis_worker.py provider switching. Both SDKs
# are sync, so they run in a worker thread to keep the event loop free.


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("javobda JSON topilmadi")
    return json.loads(text[start:end + 1])


def _call_claude(system: str, user_msg: str) -> dict[str, Any]:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    message = client.messages.create(
        model=settings.DATA_REPORT_AI_MODEL or settings.AI_MODEL,
        max_tokens=3000,  # 3-5 charts + insights do not fit in 2000
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    return _extract_json("".join(b.text for b in message.content if b.type == "text"))


def _call_gemini(system: str, user_msg: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_BATCH_FALLBACK_MODEL,  # gemini-2.5-flash — tez va tasdiqlangan
        contents=f"{system}\n\n{user_msg}",
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=2000,
            # 2.5-flash reasons before answering; with thinking left on, a
            # long system prompt burns the whole token budget on thoughts and
            # returns empty text. This endpoint needs the JSON, not the
            # reasoning, so thinking is switched off outright.
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    return _extract_json(response.text or "")


async def _ask_llm(
    title: str,
    prompt: str | None,
    parsed: dict[str, Any],
    feedback: str | None = None,
) -> dict[str, Any]:
    provider = (settings.LLM_PROVIDER or "claude").lower()
    user_msg = _prompt_payload(title, prompt, parsed, feedback)

    if provider == "claude":
        if not settings.ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY sozlanmagan")
        return await asyncio.to_thread(_call_claude, _SYSTEM, user_msg)
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY sozlanmagan")
    return await asyncio.to_thread(_call_gemini, _SYSTEM, user_msg)


# ── validation + series computation ─────────────────────────────────────────


#: One parser for both type inference and series maths, so a column the
#: parser called "number" can never fail to aggregate later.
_as_number = coerce_number


def _build_series(spec: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Aggregate `rows` into recharts-ready `[{x, <measure>: n, ...}]`."""
    x_col = spec["x_column"]
    y_cols = spec["y_columns"]
    aggregate = spec["aggregate"]

    buckets: dict[str, dict[str, list[float]]] = {}
    order: list[str] = []
    for row in rows:
        raw_x = row.get(x_col)
        key = "—" if raw_x is None else str(raw_x)
        if key not in buckets:
            buckets[key] = {y: [] for y in y_cols}
            order.append(key)
        for y in y_cols:
            if aggregate == "count":
                buckets[key][y].append(1.0)
                continue
            num = _as_number(row.get(y))
            if num is not None:
                buckets[key][y].append(num)

    points: list[dict[str, Any]] = []
    for key in order:
        point: dict[str, Any] = {"x": key}
        for y in y_cols:
            values = buckets[key][y]
            if not values:
                point[y] = 0
            elif aggregate == "avg":
                point[y] = round(sum(values) / len(values), 2)
            elif aggregate == "none":
                point[y] = round(values[0], 2)
            else:  # sum, count
                point[y] = round(sum(values), 2)
        points.append(point)

    if not points:
        return None

    if len(points) > MAX_CATEGORIES:
        points.sort(key=lambda p: sum(abs(_as_number(p[y]) or 0) for y in y_cols), reverse=True)
        head, tail = points[:MAX_CATEGORIES], points[MAX_CATEGORIES:]
        rest: dict[str, Any] = {"x": "Boshqalar"}
        for y in y_cols:
            rest[y] = round(sum(_as_number(p[y]) or 0 for p in tail), 2)
        points = head + [rest]

    return {
        "type": spec["type"],
        "title": spec["title"],
        "x_key": "x",
        "x_label": x_col,
        "series": y_cols,
        "aggregate": aggregate,
        "data": points,
    }


def _resolver(parsed: dict[str, Any]):
    """Map an LLM-supplied column label onto a real column name.

    Exact match first, then a normalised match (case, newlines and repeated
    spaces), then a containment match. Real Excel headers carry units and line
    breaks — "Reja\\n(mln so'm)" comes back from the model as "Reja (mln so'm)"
    or plain "Reja", and a strict comparison rejected the whole chart.
    """
    names = [c["name"] for c in parsed["columns"]]
    exact = {n: n for n in names}
    folded = {normalize_header(n).casefold(): n for n in names}

    def resolve(label: Any) -> str | None:
        if not isinstance(label, str):
            return None
        if label in exact:
            return exact[label]
        key = normalize_header(label).casefold()
        if key in folded:
            return folded[key]
        # One-sided containment, only when it is unambiguous.
        hits = [orig for f, orig in folded.items() if key and (key in f or f in key)]
        return hits[0] if len(hits) == 1 else None

    return resolve


def _validate_specs(
    raw: Any, parsed: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Keep specs whose columns resolve; report why the rest were dropped."""
    if not isinstance(raw, list):
        return [], ["AI javobida `charts` ro'yxati yo'q"]

    resolve = _resolver(parsed)
    numeric = {c["name"] for c in parsed["columns"] if c["type"] == "number"}

    specs: list[dict[str, Any]] = []
    rejects: list[str] = []
    for item in raw[:MAX_CHARTS]:
        if not isinstance(item, dict):
            continue
        x_col = resolve(item.get("x_column"))
        if x_col is None:
            rejects.append(f'x_column "{item.get("x_column")}" topilmadi')
            continue

        aggregate = item.get("aggregate") if item.get("aggregate") in AGGREGATES else "sum"
        y_cols: list[str] = []
        for raw_y in item.get("y_columns") or []:
            y = resolve(raw_y)
            if y is None:
                rejects.append(f'y_column "{raw_y}" topilmadi')
            elif y != x_col and y not in y_cols:
                y_cols.append(y)

        if aggregate != "count":
            dropped = [y for y in y_cols if y not in numeric]
            if dropped:
                rejects.append(f"raqamli emas: {', '.join(dropped)}")
            y_cols = [y for y in y_cols if y in numeric]
        if not y_cols:
            continue

        chart_type = item.get("type") if item.get("type") in CHART_TYPES else "bar"
        if chart_type == "pie":
            y_cols = y_cols[:1]  # a pie encodes exactly one measure
        specs.append({
            "type": chart_type,
            "title": str(item.get("title") or x_col)[:200],
            "x_column": x_col,
            "y_columns": y_cols[:5],
            "aggregate": aggregate,
        })
    return specs, rejects


def _fallback_charts(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """No usable AI specs? Derive a small, varied set from the column types."""
    numeric = [c["name"] for c in parsed["columns"] if c["type"] == "number"]
    categorical = [c["name"] for c in parsed["columns"] if c["type"] != "number"]

    if not numeric:
        # Nothing to measure — count occurrences of the first category instead,
        # which still answers "what is in this sheet?".
        if not categorical:
            return []
        return [{
            "type": "bar",
            "title": f"{categorical[0]} bo'yicha taqsimot",
            "x_column": categorical[0],
            "y_columns": [categorical[0]],
            "aggregate": "count",
        }]

    date_col = next(
        (c["name"] for c in parsed["columns"] if c["type"] == "date"), None
    )
    x_col = date_col or (categorical[0] if categorical else parsed["columns"][0]["name"])

    charts: list[dict[str, Any]] = [{
        "type": "line" if date_col else "bar",
        "title": f"{x_col} bo'yicha ko'rsatkichlar",
        "x_column": x_col,
        "y_columns": numeric[:4],
        "aggregate": "sum",
    }]
    # A second, different view: share of the leading measure per category.
    if categorical and len(numeric) >= 1:
        alt_x = next((c for c in categorical if c != x_col), x_col)
        charts.append({
            "type": "pie",
            "title": f"{numeric[0]} — {alt_x} bo'yicha ulush",
            "x_column": alt_x,
            "y_columns": [numeric[0]],
            "aggregate": "sum",
        })
    return charts


async def analyse(title: str, prompt: str | None, parsed: dict[str, Any]) -> dict[str, Any]:
    """Return {charts, insights, summary, ai_error}. Never raises.

    Two attempts: if validation rejects everything, the model is asked again
    with the exact rejection reasons. Most first-round failures are column
    labels that drifted from the sheet, and naming them fixes it.
    """
    ai_error: str | None = None
    specs: list[dict[str, Any]] = []
    insights: list[str] = []
    summary: str | None = None
    feedback: str | None = None

    for attempt in (1, 2):
        try:
            result = await _ask_llm(title, prompt, parsed, feedback)
            specs, rejects = _validate_specs(result.get("charts"), parsed)
            new_insights = [
                str(i)[:400] for i in (result.get("insights") or []) if str(i).strip()
            ][:6]
            insights = new_insights or insights
            summary = str(result.get("summary") or "")[:1000] or summary
            if specs:
                ai_error = None
                break
            feedback = "; ".join(dict.fromkeys(rejects))[:500] or "grafik berilmadi"
            ai_error = (
                f"AI grafiklari qabul qilinmadi ({feedback}) — avtomatik grafik ishlatildi"
            )
            logger.warning(
                "data_reports: no valid chart specs on attempt %s — %s", attempt, feedback
            )
        except Exception as exc:
            logger.warning(
                "data_reports: AI analysis failed on attempt %s: %s", attempt, exc,
                exc_info=True,
            )
            ai_error = f"AI tahlil qilolmadi: {exc}"
            break  # a transport/auth failure will not fix itself on a retry

    if not specs:
        specs = _fallback_charts(parsed)

    charts = [c for c in (_build_series(s, parsed["rows"]) for s in specs) if c]
    if not charts and ai_error is None:
        ai_error = "Grafik qurish uchun raqamli ustun topilmadi"

    return {
        "charts": charts,
        "insights": insights,
        "summary": summary,
        "ai_error": ai_error,
    }
