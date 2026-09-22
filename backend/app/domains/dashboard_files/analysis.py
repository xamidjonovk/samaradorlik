"""Sheet + prompt → an optional prose summary (OpenAI).

THE ONLY LLM CALL LEFT IN THIS PRODUCT. The dashboard is built by hand: the
user picks cells, and compute() reads them. Nothing a model says reaches a
figure. Do not assume from this file that the dashboard still involves one.

OPTIONAL, deliberately. With OPENAI_API_KEY set the summary is written; with
no key summarize() returns None and the submission proceeds normally. An
absent optional summary is not a failure, and the approve path no longer
refuses an empty one — a key the product does not otherwise need must not be
what stands between an employee and submitting a report.

Unlike data_reports, which asks the model for a JSON chart spec, this endpoint
wants prose: one readable Uzbek summary an employee can edit before approving.
So there is no JSON contract to validate — the model's text *is* the answer.

The model receives the WHOLE workbook as text (see excel_text.py), not a
sample: a summary that has only seen the first N rows will confidently
misdescribe the tail, which is worse than being slow.

Exactly three things reach the model: the admin's instruction, the employee's
optional extra instruction, and the workbook. Item title, period, category and
submission title are catalogue metadata — they steered the wording without
adding any fact the sheet does not already carry, so they stay out.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.shared.core.config import settings
from app.shared.openai_client import complete

logger = logging.getLogger(__name__)

_SYSTEM = """Sen hokimlik uchun ishlaydigan tajribali ma'lumot tahlilchisisan.
Foydalanuvchi Excel jadvali va unga oid ko'rsatmalarni beradi. Vazifang — shu
ma'lumotdan qisqa, aniq va faktlarga asoslangan matnli xulosa yozish.

Qoidalar:
- FAQAT o'zbek tilida yoz.
- 3-6 xatboshi, har biri 1-3 gapdan. Sarlavha qo'shma, markdown ishlatma.
- Har bir da'voni jadvaldagi raqam bilan asosla. Jadvalda yo'q raqamni
  to'qib chiqarma va taxmin qilma.
- Eng muhim o'zgarish, eng yuqori va eng past ko'rsatkichlarni ko'rsat.
- Ma'lumot yetarli bo'lmasa, buni ochiq yoz — bo'sh gap yozma."""


def build_prompt(
    *,
    admin_prompt: str,
    user_prompt: str | None,
    workbook: dict[str, Any],
) -> str:
    """Admin instruction + the employee's optional one + the entire workbook as
    CSV text (`workbook` is workbook_to_text output). Nothing else."""
    parts = [f"ADMIN KO'RSATMASI:\n{admin_prompt}"]
    if user_prompt:
        parts.append(f"XODIM QO'SHIMCHA KO'RSATMASI:\n{user_prompt}")

    sheets = ", ".join(workbook["sheet_names"]) or "(nomsiz)"
    note = (
        # Only ever true for a workbook past the cost guard. Saying so out loud
        # stops the model from describing the missing tail as if it saw it.
        "\n\nDIQQAT: fayl juda katta bo'lgani uchun oxirgi qatorlar kesilgan — "
        "kesilgan qism haqida xulosa chiqarma."
        if workbook["truncated"]
        else ""
    )
    parts.append(
        f"EXCEL FAYL — TO'LIQ MAZMUNI (CSV ko'rinishida, varaqlar: {sheets}; "
        f"jami {workbook['total_rows']} ta qator).\n"
        f"Har varaq '### VARAQ:' sarlavhasi bilan boshlanadi, birinchi qator — "
        f"ustun nomlari.{note}\n\n{workbook['text']}"
    )
    return "\n\n".join(parts)


def _call_openai(system: str, user_msg: str, max_output_tokens: int = 4000) -> str:
    return complete(
        system=system,
        user=user_msg,
        max_output_tokens=max_output_tokens,
    )


def _fallback_summary(workbook: dict[str, Any]) -> str:
    """Model matn bermasa ham yuklovchi bo'sh xulosa oynasini ko'rmasin.

    Bu AI xulosasini almashtirish emas: faqat provider 200 qaytarib, `content`
    bo'sh bergan kam uchraydigan holat uchun faktik, tahrirlanadigan zaxira.
    """
    sheets = ", ".join(workbook["sheet_names"])
    rows = workbook["total_rows"]
    preview = [
        line.strip()
        for line in workbook["text"].splitlines()
        if line.strip() and not line.startswith("### VARAQ:")
    ][:3]
    source = " ".join(preview)
    detail = f" Jadvalning boshlang'ich ma'lumotlari: {source}." if source else ""
    return (
        f"Yuklangan faylda {sheets} varaq(lar)i va jami {rows} ta to'ldirilgan qator mavjud."
        f" Ushbu ma'lumotlar fayldan bevosita o'qildi.{detail}"
        " Batafsil xulosani shu yerda tahrirlab to'ldirishingiz mumkin."
    )


def _compact_workbook(workbook: dict[str, Any], limit: int = 90_000) -> dict[str, Any]:
    """Katta jadval modelning kontekstini to'ldirib qo'ysa, yakuniy xulosa
    uchun bosh va oxirgi qismlarni saqlagan ixcham nusxa qaytaradi."""
    text = workbook["text"]
    if len(text) <= limit:
        return workbook
    half = limit // 2
    compact = dict(workbook)
    compact["text"] = (
        text[:half]
        + "\n\n[... faylning o'rta qismi ixchamlashtirildi ...]\n\n"
        + text[-half:]
    )
    compact["truncated"] = True
    return compact


async def summarize(
    *,
    admin_prompt: str,
    user_prompt: str | None,
    workbook: dict[str, Any],
) -> str | None:
    """The summary, or None when no key is configured.

    Raises RuntimeError with an Uzbek message the router turns into a 502 when
    a key IS set and the call fails — a configured provider going wrong is
    worth reporting; an unconfigured one is not.
    """
    if not settings.OPENAI_API_KEY:
        logger.info("dashboard_files: OPENAI_API_KEY yo'q — xulosa yozilmaydi")
        return None

    user_msg = build_prompt(
        admin_prompt=admin_prompt,
        user_prompt=user_prompt,
        workbook=workbook,
    )
    logger.info(
        "dashboard_files: prompt %s chars, %s row(s), %s sheet(s), truncated=%s",
        len(user_msg),
        workbook["total_rows"],
        len(workbook["sheet_names"]),
        workbook["truncated"],
    )
    # The HTTP call is sync — keep it off the event loop. Reasoning models can
    # consume the output budget internally, and huge spreadsheets can leave no
    # room for a final message. Retry with a larger budget, then a compact but
    # representative workbook context before conceding to the factual fallback.
    attempts = ((workbook, 4000), (workbook, 8000), (_compact_workbook(workbook), 8000))
    for attempt, (source, output_limit) in enumerate(attempts, start=1):
        attempt_prompt = build_prompt(
            admin_prompt=admin_prompt,
            user_prompt=user_prompt,
            workbook=source,
        )
        text = await asyncio.to_thread(
            _call_openai,
            _SYSTEM,
            attempt_prompt
            + "\n\nJavobni hozir oddiy matn sifatida albatta yakunla.",
            output_limit,
        )
        if text.strip():
            return text.strip()
        logger.warning("dashboard_files: AI returned empty summary, attempt=%s", attempt)

    logger.error("dashboard_files: AI returned empty summary three times; using factual fallback")
    return _fallback_summary(workbook)
