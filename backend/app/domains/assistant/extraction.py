# -*- coding: utf-8 -*-
"""Task extraction for the assistant — with an executor per task.

WHY THIS FILE EXISTS AT ALL
---------------------------
`virtual_office.gemini._build_prompt` already extracts tasks, but it carries a
rule that is wrong for this feature:

    Agar topshiriq qaysi a'zoga tegishli ekanini aniqlay olmasangiz,
    ID: {fallback_id} ga belgilang.

`fallback_id` is `members[0]["id"]` — the first person in the list. So when the
model cannot tell who a task belongs to, it is explicitly told to pick an
arbitrary employee, and `member_id` is `required` in the schema, so it has no
way to say "I don't know". A confidently wrong executor is worse than an empty
field: the reviewer skims past it and the task goes to the wrong person.

That prompt also serves the meetings pipeline, so it is left exactly as it is.
This module is the assistant's own extraction path:

  * `member_id` is nullable — "I could not tell" is a first-class answer
  * `member_mention` carries the hokim's own wording, so the reviewer can see
    what was actually said when nothing resolved
  * `confidence` is reported honestly and drives whether the UI pre-fills

Transport, retries and model selection are reused from `gemini` rather than
reimplemented — same client, same backoff, same model list.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from app.domains.virtual_office import gemini

logger = logging.getLogger(__name__)

# `member_id` and `member_mention` are deliberately NOT in `required`: the model
# must be able to return a task whose executor is unknown.
_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "2-3 jumla o'zbekcha xulosa"},
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Topshiriq sarlavhasi"},
                    "description": {"type": "string", "description": "Topshiriq tavsifi"},
                    "member_id": {
                        "type": "string",
                        "nullable": True,
                        "description": (
                            "Ro'yxatdagi xodimning UUID si. Kim bajarishi ANIQ "
                            "bo'lsagina to'ldiring. Aks holda null qaytaring — "
                            "taxmin qilmang."
                        ),
                    },
                    "member_mention": {
                        "type": "string",
                        "nullable": True,
                        "description": (
                            "Rahbar ijrochini qanday atagan bo'lsa, AYNAN "
                            "o'sha ibora: ism, lavozim yoki bo'lim nomi "
                            "(masalan «Alisherga», «moliya bo'limi»). "
                            "Hech kim aytilmagan bo'lsa null."
                        ),
                    },
                    "confidence": {
                        "type": "string",
                        "enum": ["high", "medium", "low"],
                        "description": (
                            "Ijrochi to'g'ri aniqlanganiga ishonch. `high` — "
                            "ism yoki lavozim aniq aytilgan va ro'yxatda bitta "
                            "mos xodim bor. `medium` — mazmunga qarab taxmin. "
                            "`low` — deyarli noma'lum."
                        ),
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["yuqori", "o'rta", "past"],
                    },
                    "due_date": {
                        "type": "string",
                        "nullable": True,
                        "description": (
                            "Muddat FAQAT YYYY-MM-DD. Nisbiy muddat aytilsa "
                            "bugungi sanaga nisbatan hisoblang. Aytilmagan "
                            "bo'lsa null — o'zingizdan to'qimang."
                        ),
                    },
                },
                "required": ["title", "description", "priority", "confidence"],
            },
        },
    },
    "required": ["summary", "tasks"],
}


def _members_block(members: list[dict]) -> str:
    if not members:
        return "(ro'yxat bo'sh)"
    return "\n".join(
        f"- ID: {m['id']} | {m['full_name']}"
        f" | Lavozim: {m.get('role', '') or '—'}"
        f" | Bo'lim: {m.get('department_name') or '—'}"
        for m in members
    )


def _scope_rule(scope: str) -> str:
    if scope == "top":
        return (
            "Bu hokim ofisi — ro'yxatdagilar bo'lim boshliqlari. Rahbar bir "
            "nutqda bir necha kishiga topshiriq berishi mumkin; har birini "
            "ALOHIDA topshiriq qiling."
        )
    return (
        "Bu bo'lim boshlig'i ofisi — ro'yxatdagilar shu bo'lim xodimlari. "
        "Rahbar bir nutqda bir necha kishiga topshiriq berishi mumkin; har "
        "birini ALOHIDA topshiriq qiling."
    )


def _prompt(source_text: str, members: list[dict], scope: str, *, is_document: bool) -> str:
    kind = "rasmiy hujjat matni" if is_document else "rahbar aytgan nutq matni"
    extra = (
        "\nHujjat viloyat hokimiyatiga tegishli bo'lmasa tasks bo'sh bo'lsin.\n"
        if is_document
        else ""
    )
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida {kind}. Undan bajariladigan topshiriqlarni ajrating va HAR BIRI uchun
kim bajarishi kerakligini aniqlang. {_scope_rule(scope)}
{extra}
IJROCHINI ANIQLASH QOIDASI — bu eng muhim qism:

1. Rahbar ism aytgan bo'lsa («Alisherga tayyorlashni topshiring») va ro'yxatda
   o'sha ismli AYNAN BITTA xodim bo'lsa: member_id = o'sha UUID,
   confidence = "high".
2. Lavozim yoki bo'lim aytilgan bo'lsa («moliya bo'limi qarasin») va ro'yxatda
   unga mos AYNAN BITTA xodim bo'lsa: member_id = o'sha UUID,
   confidence = "high".
3. Bir nechta xodim mos kelsa, yoki faqat mazmunga qarab taxmin qilayotgan
   bo'lsangiz: member_id = null, confidence = "medium".
4. Hech kim aytilmagan va mazmundan ham bilinmasa: member_id = null,
   confidence = "low".

member_id ni HECH QACHON taxmin bilan to'ldirmang. Bilmasangiz null qoldiring —
noto'g'ri ijrochi bo'sh maydondan ancha yomon. Ro'yxatdagi birinchi odamni
"zaxira" sifatida tanlash QAT'IYAN MAN ETILADI.

member_mention ga rahbar aytgan iborani o'zgartirmasdan yozing (ism, lavozim
yoki bo'lim). Hech kim aytilmagan bo'lsa null.

member_id to'ldirilsa, u AYNAN quyidagi ro'yxatdagi UUID bo'lishi shart.
Barcha matnlar O'zbek tilida bo'lsin.

{gemini._date_rule()}

=== XODIMLAR RO'YXATI ===
{_members_block(members)}

=== MANBA MATNI ===
{source_text}

=== KO'RSATMA ===
Faqat JSON qaytaring, boshqa hech narsa yozmang."""


def _generate(prompt: str) -> dict[str, Any]:
    """Same client, same retry ladder and same model list as the office flow."""
    from google.genai import types

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_SCHEMA,
        temperature=0.2,
        max_output_tokens=4096,
    )
    last_err: Exception | None = None
    for model in gemini._TASK_MODELS:
        try:
            resp = gemini._generate_content_retry(model, prompt, config)
            return json.loads(resp.text or "{}")
        except Exception as exc:  # noqa: BLE001 — try the next model, then give up
            last_err = exc
            continue
    raise RuntimeError(f"Topshiriq ajratish ishlamadi: {last_err}")


async def extract_tasks(
    source_text: str,
    members: list[dict],
    *,
    scope: str = "department",
    is_document: bool = False,
) -> dict[str, Any]:
    """Split the submission into tasks, each with a proposed executor."""
    prompt = _prompt(source_text, members, scope, is_document=is_document)
    return await asyncio.get_event_loop().run_in_executor(None, _generate, prompt)
