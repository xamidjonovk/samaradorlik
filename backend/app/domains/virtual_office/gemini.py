# -*- coding: utf-8 -*-
"""Virtual office uchun Gemini mijoz — STT + topshiriq ajratish.

kotibiyat_uz/backend/app/modules/voice_tasks/gemini.py dan ko'chirildi, lekin:
  • Google Cloud Speech o'rniga Gemini audio (inline) bilan transkripsiya
    (core allaqachon GEMINI_API_KEY / GEMINI_STT_MODEL ishlatadi);
  • statik deputy ID lar o'rniga tizim foydalanuvchilari (str UUID) member_id.

Sinxron `google-genai` chaqiruvlari thread-poolda bajariladi (run_in_executor).
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.shared.core.config import settings

# Topshiriqlar uchun JSON sxema — member_id endi tizim foydalanuvchisi UUID (string)
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "2-3 jumla o'zbekcha xulosa"},
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "description": "Ofis a'zosi UUID"},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {"type": "string", "enum": ["yuqori", "o'rta", "past"]},
                    "due_date": {"type": "string", "nullable": True},
                },
                "required": ["member_id", "title", "description", "priority"],
            },
        },
    },
    "required": ["summary", "tasks"],
}

_TASK_MODELS = ["gemini-2.5-flash", "gemini-flash-latest"]


@lru_cache(maxsize=1)
def _client():
    from google import genai  # lazy — google-genai allaqachon o'rnatilgan
    return genai.Client(api_key=settings.GEMINI_API_KEY)


def _format_members(members: list[dict]) -> tuple[str, str | None]:
    """A'zolar ro'yxati matni + zaxira (fallback) a'zo id."""
    if not members:
        return "", None
    text = "\n".join(
        f"- ID: {m['id']} | {m['full_name']} ({m.get('role', '')})"
        f" | Bo'lim: {m.get('department_name') or '—'} | Daraja: {m.get('level', '')}"
        for m in members
    )
    return text, members[0]["id"]


def _build_prompt(transcript: str, members: list[dict]) -> str:
    members_text, fallback_id = _format_members(members)
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Rahbar tomonidan aytilgan nutq matni quyida. Har bir topshiriq yoki ko'rsatmani
ofisdagi eng mos a'zoga (uning roli va bo'limiga qarab) belgilang.

Agar topshiriq qaysi a'zoga tegishli ekanini aniq bilmasangiz, ID: {fallback_id} ga belgilang.

Barcha natijalar O'zbek tilida bo'lishi shart.

=== OFIS A'ZOLARI ===
{members_text}

=== NUTQ MATNI ===
{transcript}

=== KO'RSATMA ===
Har bir topshiriqni eng mos a'zoga belgilang. member_id aniq ro'yxatdagi UUID bo'lsin.
Faqat JSON qaytaring, boshqa hech narsa yozmang."""


def _build_document_prompt(document_text: str, members: list[dict]) -> str:
    members_text, fallback_id = _format_members(members)
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida rasmiy hujjat (farmon/qaror/buyruq) matni. Viloyat hokimiyatiga tegishli
ko'rsatmalarni aniqlab, har biri uchun aniq, bajariladigan topshiriq tuzing va
eng mos ofis a'zosiga belgilang. Hujjat viloyatga tegishli bo'lmasa tasks bo'sh bo'lsin.

Aniq bilmasangiz ID: {fallback_id} ga belgilang. Natija O'zbek tilida.

=== OFIS A'ZOLARI ===
{members_text}

=== HUJJAT MATNI ===
{document_text}

=== KO'RSATMA ===
Faqat JSON qaytaring. Summary da hujjatning viloyat uchun mohiyatini 2-3 jumlada yozing."""


def _generate_json(prompt: str) -> dict[str, Any]:
    from google.genai import types
    client = _client()
    last_err: Exception | None = None
    for model in _TASK_MODELS:
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_RESPONSE_SCHEMA,
                    temperature=0.2,
                ),
            )
            return json.loads(resp.text or "{}")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise RuntimeError(f"Gemini topshiriq ajratish ishlamadi: {last_err}")


def _transcribe_bytes(audio: bytes, mime_type: str) -> str:
    """Gemini bilan audioni transkripsiya qilish (inline bytes)."""
    from google.genai import types
    client = _client()
    model = getattr(settings, "GEMINI_STT_MODEL", "gemini-2.5-flash")
    resp = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=audio, mime_type=mime_type),
            "Bu o'zbekcha audio. Faqat aytilgan matnni so'zma-so'z qaytaring, boshqa hech narsa yozmang.",
        ],
        config=types.GenerateContentConfig(temperature=0.0),
    )
    return (resp.text or "").strip()


# ---- Async public API (thread-poolda bajariladi) ----
import asyncio


async def transcribe(audio: bytes, mime_type: str = "audio/webm") -> str:
    return await asyncio.get_event_loop().run_in_executor(None, _transcribe_bytes, audio, mime_type)


async def summarize_and_assign(transcript: str, members: list[dict]) -> dict[str, Any]:
    prompt = _build_prompt(transcript, members)
    return await asyncio.get_event_loop().run_in_executor(None, _generate_json, prompt)


async def summarize_document_and_assign(document_text: str, members: list[dict]) -> dict[str, Any]:
    prompt = _build_document_prompt(document_text, members)
    return await asyncio.get_event_loop().run_in_executor(None, _generate_json, prompt)


def extract_pdf_text(data: bytes) -> str:
    """PDF baytlaridan matn ajratish (pypdf)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
