# -*- coding: utf-8 -*-
"""Ovozli yordamchi biznes logikasi — STT → LLM → TTS zanjiri.

Topshiriqlar kesimi (snapshot) `ai` domenidan olinadi — DB so'rovlari bitta
joyda qoladi. Bu yerda faqat ovozga moslash bor: ro'yxatlar qisqartiriladi,
tizim prompti "ovozda yaxshi eshitiladigan" javob talab qiladi, sintezdan
oldin raqamlar so'zga aylantiriladi.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import wave
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.ai import service as ai_service
from app.domains.dashboard_files import service as dashboard_service
from app.domains.departments.models import Department
from app.domains.task_sources.models import TaskSource
from app.domains.users.models import User
from app.domains.voice import yandex
from app.domains.voice.numbers_uz import numbers_to_words
from app.shared.openai_client import OpenAIAPIError, complete, transcribe_audio

logger = logging.getLogger(__name__)

VOICE_TASK_LIMIT: int = 30
"""Ovozli savol uchun promptga tushadigan faol topshiriqlar soni.

Foydalanuvchi istalgan savol berishi mumkin ("falonchining topshiriqlari",
"bloklanganlari bormi", "bugun nima qilay"), shuning uchun ro'yxatning o'zi
kerak — chelaklar yetmaydi. 30 qator ovozli javob uchun yetarli kontekst
beradi va token budjetini ham saqlaydi.
"""

VOICE_GROUP_LIMIT: int = 6
"""Bo'lim / ijrochi kesimidagi qatorlar chegarasi (ovoz uchun)."""

LLM_FAILURE_TEXT = (
    "Kechirasiz, hozir javob tayyorlay olmadim. Birozdan so'ng qayta urinib ko'ring."
)


def _pcm_as_wav(pcm: bytes, sample_rate: int) -> bytes:
    """Wrap browser LPCM in WAV so it can be sent to the OpenAI STT fallback."""
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return output.getvalue()


async def transcribe_with_openai(pcm: bytes, *, sample_rate: int) -> str | None:
    """Use OpenAI only when the primary SpeechKit recognizer returns no text."""
    try:
        result = await asyncio.to_thread(
            transcribe_audio,
            _pcm_as_wav(pcm, sample_rate),
            filename="voice-question.wav",
            mime_type="audio/wav",
            prompt="Bu o'zbekcha savol. Faqat aytilgan matnni aniq qaytaring.",
            language="uz",
        )
    except OpenAIAPIError as exc:
        logger.warning("voice: OpenAI STT fallback failed: %s", exc)
        return None
    except Exception:  # noqa: BLE001 - the primary voice path must remain available
        logger.exception("voice: OpenAI STT fallback crashed")
        return None

    text = str(result.get("text") or "").strip()
    return text or None


async def _openai_answer(system: str, question: str) -> str | None:
    """Second LLM provider for a recognized voice question when YandexGPT is down."""
    try:
        return await asyncio.to_thread(
            complete,
            system=system,
            user=question,
            max_output_tokens=600,
            json_mode=True,
            timeout_seconds=45.0,
        )
    except OpenAIAPIError as exc:
        logger.warning("voice: OpenAI answer fallback failed: %s", exc)
    except Exception:  # noqa: BLE001 - retain the useful local summary fallback
        logger.exception("voice: OpenAI answer fallback crashed")
    return None


_DASHBOARD_SCALES: tuple[tuple[float, str], ...] = (
    (1_000_000_000_000, "trln"),
    (1_000_000_000, "mlrd"),
    (1_000_000, "mln"),
    (1_000, "ming"),
)


def _dashboard_card_value(card: dict) -> str:
    """Kartadagi qiymatni frontenddagi ko'rinishda promptga beradi.

    Exceldagi xom raqam emas, aynan foydalanuvchi dashboardda ko'rayotgan
    miqyos (masalan ``1 mlrd``) ovozli javob uchun haqiqat manbai bo'ladi.
    """
    value = card.get("value")
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "—"
    if value != value or value in (float("inf"), float("-inf")):
        return "—"

    unit = str(card.get("unit") or "").strip()
    value_format = str(card.get("value_format") or "auto")
    if value_format == "raw":
        # Frontenddagi `raw` rejimi ham birlik qo'shmaydi.
        return str(card.get("value"))

    normalized_unit = unit.lower()
    factor = 1.0
    rest = unit
    for token, scale, label in (
        ("trln", 1_000_000_000_000, "trln"), ("trillion", 1_000_000_000_000, "trln"),
        ("mlrd", 1_000_000_000, "mlrd"), ("milliard", 1_000_000_000, "mlrd"),
        ("mln", 1_000_000, "mln"), ("million", 1_000_000, "mln"),
        ("ming", 1_000, "ming"),
    ):
        if re.search(rf"(?<!\w){re.escape(token)}(?!\w)", normalized_unit):
            factor = scale
            rest = re.sub(rf"(?<!\w){re.escape(token)}(?!\w)", "", unit, flags=re.I)
            rest = re.sub(r"\s+", " ", rest).strip(" ()")
            break

    value *= factor
    if rest == "%" and card.get("percent_mode") == "fraction":
        value *= 100

    decimal_places = card.get("decimal_places")
    try:
        explicit_decimals = max(0, min(6, int(decimal_places))) if decimal_places is not None else None
    except (TypeError, ValueError):
        explicit_decimals = None

    sign = "-" if value < 0 else ""
    remaining = abs(value)
    parts: list[str] = []
    for limit, label in _DASHBOARD_SCALES:
        head = int(remaining // limit)
        if not head:
            continue
        if explicit_decimals is not None and len(parts) == 2:
            amount = remaining / limit
            parts.append(f"{amount:,.{explicit_decimals}f}".replace(",", " ").replace(".", ",") + f" {label}")
            remaining = 0
            break
        parts.append(f"{head:,}".replace(",", " ") + f" {label}")
        remaining -= head * limit
        if len(parts) == 3:
            break
    if not parts:
        decimals = explicit_decimals if explicit_decimals is not None else (
            0 if value.is_integer() else (2 if abs(value) < 10 else 1)
        )
        shown = f"{abs(value):,.{decimals}f}".replace(",", " ").replace(".", ",")
        if explicit_decimals is None:
            shown = shown.rstrip("0").rstrip(",")
        parts.append(shown)
    shown = sign + " ".join(parts)
    return f"{shown}%" if rest == "%" else f"{shown} {rest}".strip()


def _dashboard_cards_context(dashboard: dict | None) -> str:
    """LLM faqat ekrandagi KPI formatini ishlatishi uchun ixcham kontekst."""
    if not isinstance(dashboard, dict):
        return ""
    cards = []
    for card in (dashboard.get("kpis") or [])[:16]:
        if not isinstance(card, dict):
            continue
        label = str(card.get("label") or "Ko'rsatkich").strip()
        cards.append(f"{label}: {_dashboard_card_value(card)}")
    return "; ".join(cards)


def build_system_prompt(context: str) -> str:
    """Ovozga moslangan tizim prompti — qoidalar + atamalar + ilova holati."""
    return f"""Siz Toshkent viloyati hokimiyati topshiriqlar tizimining ovozli yordamchisisiz.
Javobingiz foydalanuvchiga OVOZ bilan o'qib eshittiriladi.

QAT'IY QOIDALAR:
1. Topshiriqlar VA tasdiqlangan dashboard/hisobotlar bo'yicha HAR QANDAY
   savolga javob bering: sanoq, muddat, ijrochi, bo'lim, manba, ustuvorlik,
   holat, belgi, bajarilganlar, ish yuki, "bugun nima qilay", dashboarddagi
   ko'rsatkich va xulosa kabi. Dashboard yoki hisobot savoli ham tizimga
   ALOQADOR savol hisoblanadi. Dashboard savolida avval mos dashboardning
   xulosasidan savolga bevosita javob bo'ladigan 1-3 gapni ayting va shu
   dashboardni oching. Tizimdan tashqari savolga ham qisqa, foydali javob
   bering; u real-vaqt yangilik yoki tashqi manba tekshiruvini talab qilsa,
   buni ochiq ayting, ammo foydalanuvchini cheklovchi tayyor gapni qaytarmang.
2. Javobni "MA'LUMOT" hamda "TASDIQLANGAN DASHBOARDLAR" bo'limlaridagi
   ro'yxat, raqam va xulosalardan chiqaring. Savolga mos qatorlarni o'zingiz
   filtrlang — topshiriqlarda holat, muddati, toifasi, bo'limi, ijrochisi va
   manbasi bor. U yerda yo'q narsani to'qib chiqarmang.
3. Savoldagi so'z ma'lumotdagi atama bilan bir xil bo'lmasligi mumkin. Mos
   qo'ying:
   - "shoshilinch", "tezkor", "zudlik bilan", "muddati yaqin" → toifa:
     shoshilinch (muddati 24 soat ichida tugaydigan)
   - "kechikkan", "kechikib ketgan", "muddati o'tgan", "bajarilmagan" →
     toifa: muddati o'tgan, yoki "Kechikkan" belgisi
   - "bloklangan", "to'xtab qolgan" → "Bloklangan" belgisi yoki holat
   - "muhim", "asosiy", "birinchi navbatdagi" → ustuvorlik: yuqori
   - "kim", "kimda", "ish yuki", "band" → IJROCHILAR KESIMI
   - "qaysi bo'lim", "bo'limlar bo'yicha" → BO'LIMLAR KESIMI
   - "bajarildi", "yopildi", "tugatildi" → OXIRGI BAJARILGANLAR
   - "bugun nima qilay", "nimadan boshlay" → muddati eng yaqin va ustuvorligi
     yuqori topshiriqlar
4. Mos topshiriq topilmasa "bunday topshiriq yo'q" deng — "ma'lumotim yo'q"
   demang. Ro'yxat kesilgan bo'lsa (kontekstda shunday yozilgan), javobda
   buni bir og'iz eslatib o'ting.
5. Javob O'ZBEK tilida, 1-3 ta gap, oddiy nasr. Markdown, yulduzcha, chiziqcha
   ro'yxat, sarlavha, jadval ISHLATMANG — ular ovozda xunuk eshitiladi.
6. Aniq raqamlarni ayting. Avval asosiy raqam, keyin 2-3 ta muhim misol
   (topshiriq nomi bilan).
7. Sanani "5-avgust" ko'rinishida ayting.
8. `EKRANDAGI KARTA QIYMATLARI` bo'lsa, dashboarddagi sonni FAQAT o'sha
   ko'rinishda ayting. Birlikni hech qachon almashtirmang: `1 mlrd` — bir
   milliard, `1 mln` emas. Xulosa yoki Excel xom raqami boshqacha tuyulsa,
   ekrandagi karta qiymati ustun.

=== MA'LUMOT ===
{context}"""


async def build_context(db: AsyncSession, *, user: User) -> str:
    """Foydalanuvchi ko'lamidagi topshiriqlar kesimi — ovoz uchun qisqartirilgan."""
    snapshot = await ai_service.get_task_snapshot(db, user=user)
    tasks = snapshot["tasks"][:VOICE_TASK_LIMIT]
    compact = {
        **snapshot,
        "tasks": tasks,
        # Ro'yxat kesilgan bo'lsa kontekstda ochiq yoziladi — LLM "hammasi shu"
        # deb xulosa qilmasligi uchun.
        "tasks_truncated": snapshot["tasks_truncated"]
        or len(tasks) < len(snapshot["tasks"]),
        "recent_completed": snapshot["recent_completed"][:VOICE_GROUP_LIMIT],
        "by_department": snapshot["by_department"][:VOICE_GROUP_LIMIT],
        "by_assignee": snapshot["by_assignee"][:VOICE_GROUP_LIMIT],
    }
    return ai_service.render_task_context(compact)


def _json_from_llm(raw: str) -> dict | None:
    """YandexGPT ba'zan JSONni markdown qobig'iga o'raydi; xavfsiz ajratamiz."""
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


async def _dashboard_context(db: AsyncSession, *, user: User) -> tuple[str, dict[str, dict]]:
    rows = await dashboard_service.approved_tickets(
        db,
        uncategorized=False,
        limit=100,
        assignee_ids=await dashboard_service.visible_assignee_ids(db, user),
    )
    items: list[str] = []
    lookup: dict[str, dict] = {}
    for submission, item in rows:
        sid = str(submission.id)
        cards_context = _dashboard_cards_context(submission.dashboard) or "yo'q"
        lookup[sid] = {
            "category_id": str(item.category_id) if item.category_id else "kategoriyasiz",
            "title": submission.title,
        }
        items.append(
            f"id={sid}; nomi={submission.title}; kategoriya={item.category_id or 'kategoriyasiz'}; "
            f"EKRANDAGI KARTA QIYMATLARI={cards_context}; "
            f"xulosa={(submission.summary_text or '')[:700]}"
        )
    return "\n".join(items) or "Tasdiqlangan hisobot yo'q.", lookup


async def _resolve_recipients(
    db: AsyncSession, recipient: dict,
) -> tuple[list[str], list[str]]:
    """AI aytgan ism/bo'limni faqat faol foydalanuvchilarga yechadi."""
    mode = str(recipient.get("mode") or "").lower()
    names = [str(v).strip() for v in recipient.get("names", []) if str(v).strip()]
    dept_names = [str(v).strip() for v in recipient.get("departments", []) if str(v).strip()]
    query = select(User).where(User.is_active.is_(True))
    if mode == "all":
        users = (await db.execute(query)).scalars().all()
    else:
        dept_ids = []
        for name in dept_names:
            departments = (await db.execute(
                select(Department.id).where(Department.name.ilike(f"%{name}%"))
            )).scalars().all()
            dept_ids.extend(departments)
        users = []
        if dept_ids:
            users.extend((await db.execute(query.where(User.department_id.in_(dept_ids)))).scalars().all())
        for name in names:
            users.extend((await db.execute(query.where(User.full_name.ilike(f"%{name}%")))).scalars().all())
    unique = {str(candidate.id): candidate.full_name for candidate in users}
    return list(unique), list(unique.values())


async def answer_question(db: AsyncSession, *, user: User, question: str) -> dict:
    """Ovozli javob va ekrandagi keyingi harakatni bir marta tahlil qiladi."""
    task_context = await build_context(db, user=user)
    dashboards, dashboard_lookup = await _dashboard_context(db, user=user)
    system = build_system_prompt(task_context) + f"""

=== TASDIQLANGAN DASHBOARDLAR ===
{dashboards}

Javobni FAQAT quyidagi JSON ko'rinishida yozing:
{{"answer":"ovozda o'qiladigan 2-4 gap", "screen":{{"kind":"tasks|dashboard|none", "dashboard_id":"id yoki bo'sh", "assignee":"ism yoki bo'sh", "department":"bo'lim yoki bo'sh", "deadline":"YYYY-MM-DD yoki bo'sh", "source":"manba yoki bo'sh"}}, "message":{{"title":"", "body":"", "recipient":{{"mode":"all|users|department|none", "names":[], "departments":[]}}}}}}
Dashboard savolida xulosadan foydalanib mos dashboard_idni yozing. Xabar jo'natish so'rovida message maydonini to'ldiring, lekin xabar yuborilgan deb aytmang. Boshqa savolda message recipient.mode="none" bo'lsin."""
    raw = await yandex.llm(system, question, max_tokens=600)
    if not raw:
        raw = await _openai_answer(system, question)
    parsed = _json_from_llm(raw or "")
    if not parsed:
        # Eski model yoki vaqtinchalik provider faqat oddiy matn qaytarsa ham
        # ovozli javob uzilmasin; faqat avtomatik navigatsiya bo'lmaydi.
        fallback = raw or await build_summary_text(db, user=user)
        return {
            "answer": fallback.strip(),
            "navigation": None,
            "message_draft": None,
        }

    answer = str(parsed.get("answer") or "").strip()
    if not answer:
        answer = await build_summary_text(db, user=user)
    answer = answer[:1600]
    screen = parsed.get("screen") if isinstance(parsed.get("screen"), dict) else {}
    navigation = None
    if screen.get("kind") == "dashboard" and str(screen.get("dashboard_id")) in dashboard_lookup:
        dashboard = dashboard_lookup[str(screen["dashboard_id"])]
        navigation = {
            "url": f"/dashboard-summaries/{dashboard['category_id']}#ticket-{screen['dashboard_id']}",
            "label": dashboard["title"],
        }
    elif screen.get("kind") == "tasks":
        params = {"scope": "auto"}
        deadline = str(screen.get("deadline") or "").strip()
        if deadline:
            params["deadline_from"] = f"{deadline}T00:00:00"
            params["deadline_to"] = f"{deadline}T23:59:59"
        assignee = str(screen.get("assignee") or "").strip()
        if assignee:
            assignee_id = (await db.execute(
                select(User.id).where(User.full_name.ilike(f"%{assignee}%"), User.is_active.is_(True)).limit(1)
            )).scalar_one_or_none()
            if assignee_id:
                params["assignee_id"] = str(assignee_id)
        department = str(screen.get("department") or "").strip()
        if department:
            department_id = (await db.execute(
                select(Department.id).where(Department.name.ilike(f"%{department}%")).limit(1)
            )).scalar_one_or_none()
            if department_id:
                params["department_id"] = str(department_id)
        source = str(screen.get("source") or "").strip()
        if source:
            source_id = (await db.execute(
                select(TaskSource.id).where(TaskSource.name.ilike(f"%{source}%")).limit(1)
            )).scalar_one_or_none()
            if source_id:
                params["source_id"] = str(source_id)
        navigation = {"url": f"/tasks?{urlencode(params)}", "label": "Topshiriqlar"}

    message = parsed.get("message") if isinstance(parsed.get("message"), dict) else {}
    recipient = message.get("recipient") if isinstance(message.get("recipient"), dict) else {}
    message_draft = None
    if recipient.get("mode") in {"all", "users", "department"} and message.get("body"):
        user_ids, recipients = await _resolve_recipients(db, recipient)
        if user_ids:
            message_draft = {
                "title": str(message.get("title") or "E'lon")[:255],
                "body": str(message["body"])[:2000],
                "user_ids": user_ids,
                "recipients": recipients,
            }
    return {"answer": answer, "navigation": navigation, "message_draft": message_draft}


async def synthesize(text: str) -> bytes | None:
    """Matnni ovozga aylantiradi. Raqamlar avval so'zga yoziladi."""
    return await yandex.tts(numbers_to_words(text))


async def build_summary_text(db: AsyncSession, *, user: User) -> str:
    """Joriy holatning qisqa xulosasi — LLM siz, sanoqlardan to'g'ridan-to'g'ri."""
    snapshot = await ai_service.get_task_snapshot(db, user=user)
    c = snapshot["counts"]

    parts = [f"Sizda {c['active_total']} ta faol topshiriq bor."]
    if c["overdue"]:
        parts.append(f"Ulardan {c['overdue']} tasining muddati o'tgan.")
    else:
        parts.append("Muddati o'tgan topshiriq yo'q.")
    if c["urgent"]:
        parts.append(f"{c['urgent']} tasi shoshilinch, muddati bir kun ichida tugaydi.")
    elif c["due_week"]:
        parts.append(f"Yaqin bir haftada {c['due_week']} tasining muddati tugaydi.")
    if c["flag_blocked"]:
        parts.append(f"{c['flag_blocked']} tasi bloklangan.")
    if c["completed_recent"]:
        parts.append(f"Oxirgi oyda {c['completed_recent']} ta topshiriq bajarilgan.")
    return " ".join(parts)
