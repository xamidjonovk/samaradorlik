"""Sheet + prompts → text summary (Gemini).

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


def _call_gemini(system: str, user_msg: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_BATCH_FALLBACK_MODEL,  # gemini-2.5-flash — tez va tasdiqlangan
        contents=f"{system}\n\n{user_msg}",
        config=types.GenerateContentConfig(
            max_output_tokens=2000,
            # 2.5-flash reasons before answering; with thinking left on, a long
            # prompt burns the whole budget on thoughts and returns empty text.
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        ),
    )
    return (response.text or "").strip()


async def summarize(
    *,
    admin_prompt: str,
    user_prompt: str | None,
    workbook: dict[str, Any],
) -> str:
    """Ask Gemini for the summary. Raises RuntimeError with an Uzbek message
    the router turns into a 502 — the upload itself is still persisted."""
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY sozlanmagan")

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
    # The SDK is sync — keep it off the event loop.
    text = await asyncio.to_thread(_call_gemini, _SYSTEM, user_msg)
    if not text:
        raise RuntimeError("AI bo'sh javob qaytardi — qayta urinib ko'ring")
    return text
