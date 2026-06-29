# -*- coding: utf-8 -*-
"""Virtual office uchun Gemini mijoz — STT + topshiriq ajratish.

kotibiyat_uz/backend/app/modules/voice_tasks/gemini.py dan ko'chirildi, lekin:
  • Google Cloud Speech o'rniga Gemini STT (core GEMINI_API_KEY / GEMINI_STT_MODEL).
    Transkripsiya core `audio` domeni bilan bir xil yo'l — Gemini Files API +
    `audio/ogg` mime (brauzer webm/opus shu mime bilan qabul qilinadi);
  • statik deputy ID lar o'rniga tizim foydalanuvchilari (str UUID) member_id;
  • topshiriqni belgilash ofis turiga (Raxbar / bo'lim boshlig'i) qarab.

Sinxron `google-genai` chaqiruvlari thread-poolda bajariladi (run_in_executor).
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time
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


# Gemini vaqtinchalik (transient) xatolari — qayta urinishga arziydi
_TRANSIENT_MARKERS = (
    "503", "429", "500", "unavailable", "overloaded", "resource_exhausted",
    "deadline", "rate limit", "try again", "internal error",
)


def _is_transient(exc: Exception) -> bool:
    s = str(exc).lower()
    return any(m in s for m in _TRANSIENT_MARKERS)


def _generate_content_retry(model: str, contents, config, *, attempts: int = 4):
    """generate_content + eksponensial backoff (503/429/overloaded uchun)."""
    client = _client()
    last_err: Exception | None = None
    for i in range(attempts):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if not _is_transient(exc) or i == attempts - 1:
                raise
            time.sleep(min(2 ** i, 8))  # 1s, 2s, 4s, 8s
    raise last_err  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Topshiriqni belgilash — prompt qurish (ofis turiga qarab)
# ---------------------------------------------------------------------------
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


def _assignment_rule(scope: str) -> str:
    """Ofis turiga qarab belgilash qoidasi (goal bo'yicha)."""
    if scope == "top":
        # Raxbar (hokim) ofisi — a'zolar bo'lim boshliqlari
        return (
            "Bu RAXBAR (hokim) ofisi. A'zolar — bo'lim boshliqlari. "
            "Har bir topshiriqni MAS'UL BO'LIM BOSHLIG'IGA belgilang:\n"
            "  1) topshiriqda aniq ism aytilgan bo'lsa — o'sha a'zoga;\n"
            "  2) aks holda topshiriq mazmuniga eng mos BO'LIM (department) va "
            "ROL bo'yicha boshliqqa."
        )
    # Bo'lim boshlig'i ofisi — a'zolar bo'lim xodimlari
    return (
        "Bu BO'LIM BOSHLIG'I ofisi. A'zolar — shu bo'lim xodimlari. "
        "Har bir topshiriqni:\n"
        "  1) topshiriqda ism aytilgan bo'lsa — o'sha xodimga;\n"
        "  2) aks holda topshiriq uchun eng mos ROL / mas'uliyatdagi xodimga belgilang."
    )


def _build_prompt(transcript: str, members: list[dict], scope: str) -> str:
    members_text, fallback_id = _format_members(members)
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida rahbar tomonidan aytilgan nutq matni. {_assignment_rule(scope)}

Agar topshiriq qaysi a'zoga tegishli ekanini aniqlay olmasangiz, ID: {fallback_id} ga belgilang.
Barcha natijalar O'zbek tilida bo'lishi shart.

=== OFIS A'ZOLARI ===
{members_text}

=== NUTQ MATNI ===
{transcript}

=== KO'RSATMA ===
member_id aniq yuqoridagi ro'yxatdagi UUID bo'lishi shart.
Faqat JSON qaytaring, boshqa hech narsa yozmang."""


def _build_document_prompt(document_text: str, members: list[dict], scope: str) -> str:
    members_text, fallback_id = _format_members(members)
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida rasmiy hujjat (farmon/qaror/buyruq) matni. Viloyat hokimiyatiga tegishli
ko'rsatmalarni aniqlab, har biri uchun aniq, bajariladigan topshiriq tuzing.
{_assignment_rule(scope)}

Hujjat viloyatga tegishli bo'lmasa tasks bo'sh bo'lsin.
Aniqlay olmasangiz ID: {fallback_id} ga belgilang. Natija O'zbek tilida.

=== OFIS A'ZOLARI ===
{members_text}

=== HUJJAT MATNI ===
{document_text}

=== KO'RSATMA ===
member_id aniq ro'yxatdagi UUID bo'lsin. Faqat JSON qaytaring.
Summary da hujjatning viloyat uchun mohiyatini 2-3 jumlada yozing."""


def _generate_json(prompt: str) -> dict[str, Any]:
    from google.genai import types
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_RESPONSE_SCHEMA,
        temperature=0.2,
    )
    last_err: Exception | None = None
    for model in _TASK_MODELS:  # 503 da keyingi modelga ham o'tadi (har biri retry bilan)
        try:
            resp = _generate_content_retry(model, prompt, config)
            return json.loads(resp.text or "{}")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise RuntimeError(f"Gemini topshiriq ajratish ishlamadi: {last_err}")


# ---------------------------------------------------------------------------
# STT — core `audio` domeni bilan bir xil: Files API + Gemini-mos mime
# ---------------------------------------------------------------------------
def _normalize_audio_mime(mime: str | None) -> tuple[str, str]:
    """(gemini_mime, file_suffix) — Gemini qabul qiladigan audio mime ga keltirish.

    Gemini audio: wav/mp3/aac/ogg/flac/aiff. Brauzer webm/opus va ogg/opus —
    `audio/ogg` deb yuboriladi (core audio domeni ham shunday qiladi).
    """
    m = (mime or "").split(";")[0].strip().lower()
    if "webm" in m or "ogg" in m or "opus" in m:
        return "audio/ogg", ".ogg"
    if "wav" in m:
        return "audio/wav", ".wav"
    if "mpeg" in m or "mp3" in m:
        return "audio/mp3", ".mp3"
    if "flac" in m:
        return "audio/flac", ".flac"
    if "aac" in m or "mp4" in m or "m4a" in m:
        # mobil m4a (AAC) — Gemini aac sifatida qabul qiladi
        return "audio/aac", ".aac"
    return "audio/ogg", ".ogg"


def _transcribe_bytes(audio: bytes, mime_type: str) -> str:
    """Gemini Files API orqali audioni transkripsiya qilish (core bilan bir xil yo'l)."""
    from google.genai import types as gtypes

    client = _client()
    model = getattr(settings, "GEMINI_STT_MODEL", None) or "gemini-2.0-flash"
    gemini_mime, suffix = _normalize_audio_mime(mime_type)

    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        tmp.write(audio)
        tmp.flush()
        tmp.close()

        uploaded = client.files.upload(
            file=tmp.name,
            config=gtypes.UploadFileConfig(mime_type=gemini_mime),
        )
        # ACTIVE bo'lguncha kutish (max ~120s, eksponensial backoff)
        # Kichik audio fayllar odatda 1-3s ichida tayyor bo'ladi.
        wait = 0.5
        elapsed = 0.0
        while elapsed < 120:
            state = str(getattr(uploaded, "state", "")).upper()
            if state == "ACTIVE":
                break
            if state == "FAILED":
                raise RuntimeError("Gemini Files API fayli FAILED holatda")
            time.sleep(wait)
            elapsed += wait
            wait = min(wait * 1.5, 5)  # 0.5 → 0.75 → 1.1 → … cap at 5s
            uploaded = client.files.get(name=uploaded.name)

        resp = _generate_content_retry(
            model,
            [
                uploaded,
                "Bu o'zbekcha audio. Faqat aytilgan matnni so'zma-so'z qaytaring, "
                "boshqa hech narsa yozmang.",
            ],
            gtypes.GenerateContentConfig(temperature=0.0),
        )
        return (resp.text or "").strip()
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


# ---- Async public API (thread-poolda bajariladi) ----
async def transcribe(audio: bytes, mime_type: str = "audio/ogg") -> str:
    return await asyncio.get_event_loop().run_in_executor(
        None, _transcribe_bytes, audio, mime_type
    )


async def summarize_and_assign(
    transcript: str, members: list[dict], scope: str = "department"
) -> dict[str, Any]:
    prompt = _build_prompt(transcript, members, scope)
    return await asyncio.get_event_loop().run_in_executor(None, _generate_json, prompt)


async def summarize_document_and_assign(
    document_text: str, members: list[dict], scope: str = "department"
) -> dict[str, Any]:
    prompt = _build_document_prompt(document_text, members, scope)
    return await asyncio.get_event_loop().run_in_executor(None, _generate_json, prompt)


def extract_pdf_text(data: bytes) -> str:
    """PDF baytlaridan matn ajratish (pypdf)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
