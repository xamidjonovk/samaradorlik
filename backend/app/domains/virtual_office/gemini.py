# -*- coding: utf-8 -*-
"""Virtual office uchun OpenAI STT + topshiriq ajratish.

kotibiyat_uz/backend/app/modules/voice_tasks/gemini.py dan ko'chirildi, lekin:
  • STT OpenAI Transcriptions API orqali bajariladi;
  • statik deputy ID lar o'rniga tizim foydalanuvchilari (str UUID) member_id;
  • topshiriqni belgilash ofis turiga (Raxbar / bo'lim boshlig'i) qarab.

Sinxron OpenAI HTTP chaqiruvlari thread-poolda bajariladi (run_in_executor).
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from app.shared.openai_client import complete, transcribe_audio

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
                    "due_date": {
                        "type": "string",
                        "nullable": True,
                        "description": (
                            "Muddat FAQAT ISO sana formatida: YYYY-MM-DD. Nutqda "
                            "nisbiy muddat aytilsa (masalan 'ertaga', 'dushanbagacha', "
                            "'3 kun ichida', 'shu hafta oxirigacha') uni bugungi sanaga "
                            "nisbatan aniq YYYY-MM-DD ga aylantiring. Muddat aytilmagan "
                            "bo'lsa null qaytaring — o'zingizdan to'qib chiqarmang."
                        ),
                    },
                },
                "required": ["member_id", "title", "description", "priority"],
            },
        },
    },
    "required": ["summary", "tasks"],
}

# ---------------------------------------------------------------------------
# Topshiriqni belgilash — prompt qurish (ofis turiga qarab)
# ---------------------------------------------------------------------------
_DESC_MAX = 300  # prompt-size guard; the DB cap is 2000


def _clip(v: str | None) -> str:
    """Trim + truncate one description for the prompt."""
    v = (v or "").strip()
    if len(v) > _DESC_MAX:
        return v[:_DESC_MAX] + "…"
    return v


def _member_line(m: dict) -> str:
    """Bitta a'zo satri — vazifa tavsiflari bo'lsa qo'shiladi.

    `Vazifasi` = admin yozgan, `Qo'shimcha` = foydalanuvchi o'zi yozgan.
    Ikkalasi ham alohida yorliq bilan beriladi (proveniyans modelga ko'rinadi).
    """
    line = (
        f"- ID: {m['id']} | {m['full_name']} ({m.get('role', '')})"
        f" | Bo'lim: {m.get('department_name') or '—'} | Daraja: {m.get('level', '')}"
    )
    admin_desc = _clip(m.get("role_description"))
    if admin_desc:
        line += f" | Vazifasi: {admin_desc}"
    self_desc = _clip(m.get("role_description_self"))
    if self_desc:
        line += f" | Qo'shimcha: {self_desc}"
    return line


def _format_members(members: list[dict]) -> tuple[str, str | None]:
    """A'zolar ro'yxati matni + zaxira (fallback) a'zo id."""
    if not members:
        return "", None
    return "\n".join(_member_line(m) for m in members), members[0]["id"]


_DESC_RULE = (
    " Agar nutqda ism aytilmagan bo'lsa, a'zoning `Vazifasi` (rahbariyat "
    "belgilagan mas'uliyat) va `Qo'shimcha` (a'zo o'zi qo'shgan) tavsiflarini "
    "topshiriq mazmuni bilan solishtirib, eng mos bajaruvchini tanlang."
)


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
        ) + _DESC_RULE
    # Bo'lim boshlig'i ofisi — a'zolar bo'lim xodimlari
    return (
        "Bu BO'LIM BOSHLIG'I ofisi. A'zolar — shu bo'lim xodimlari. "
        "Har bir topshiriqni:\n"
        "  1) topshiriqda ism aytilgan bo'lsa — o'sha xodimga;\n"
        "  2) aks holda topshiriq uchun eng mos ROL / mas'uliyatdagi xodimga belgilang."
    ) + _DESC_RULE


def _date_rule() -> str:
    """Bugungi sanani berib, nisbiy muddatlarni ISO ga aylantirish qoidasi."""
    from datetime import datetime, timezone

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return (
        f"Bugungi sana: {today}. Har bir topshiriq uchun nutqda muddat aytilgan "
        f"bo'lsa, uni shu sanaga nisbatan hisoblab, due_date maydoniga aniq "
        f"YYYY-MM-DD formatida yozing (masalan 'ertaga' → keyingi kun, "
        f"'3 kun ichida' → +3 kun). Muddat aytilmagan bo'lsa due_date = null."
    )


def _build_prompt(transcript: str, members: list[dict], scope: str) -> str:
    members_text, fallback_id = _format_members(members)
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida rahbar tomonidan aytilgan nutq matni. {_assignment_rule(scope)}

Agar topshiriq qaysi a'zoga tegishli ekanini aniqlay olmasangiz, ID: {fallback_id} ga belgilang.
Barcha natijalar O'zbek tilida bo'lishi shart.

{_date_rule()}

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

{_date_rule()}

=== OFIS A'ZOLARI ===
{members_text}

=== HUJJAT MATNI ===
{document_text}

=== KO'RSATMA ===
member_id aniq ro'yxatdagi UUID bo'lsin. Faqat JSON qaytaring.
Summary da hujjatning viloyat uchun mohiyatini 2-3 jumlada yozing."""


class GeminiOutputTooLong(RuntimeError):
    """Model javobi max_output_tokens ga tiqilib, JSON yarim uzildi.

    Alohida tur — chaqiruvchi buni foydalanuvchiga tushunarli xabar bilan
    ("nutq juda uzun") ko'rsatishi kerak, xom JSON xatosi bilan emas.
    """


def _generate_json(prompt: str) -> dict[str, Any]:
    text = complete(
        system="Faqat so'ralgan JSON obyektini qaytar.",
        user=prompt,
        max_output_tokens=8192,
        json_mode=True,
    )
    try:
        return json.loads(text or "{}")
    except json.JSONDecodeError as exc:
        raise GeminiOutputTooLong(
            "openai_invalid_json: model javobi to'liq JSON emas"
        ) from exc


# ---------------------------------------------------------------------------
# STT — OpenAI Transcriptions API
# ---------------------------------------------------------------------------
def _normalize_audio_mime(mime: str | None) -> tuple[str, str]:
    """OpenAI Transcriptions API uchun MIME va fayl kengaytmasi."""
    m = (mime or "").split(";")[0].strip().lower()
    if "webm" in m:
        return "audio/webm", ".webm"
    if "ogg" in m or "opus" in m:
        return "audio/ogg", ".ogg"
    if "wav" in m:
        return "audio/wav", ".wav"
    if "mpeg" in m or "mp3" in m:
        return "audio/mp3", ".mp3"
    if "aac" in m or "mp4" in m or "m4a" in m:
        return "audio/mp4", ".m4a"
    if "flac" in m:
        return "audio/flac", ".flac"
    return "audio/webm", ".webm"


_STT_PROMPT = (
    "Bu o'zbekcha audio. Faqat aytilgan matnni so'zma-so'z qaytaring, "
    "boshqa hech narsa yozmang."
)


def _transcribe_bytes(audio: bytes, mime_type: str) -> str:
    """Audioni OpenAI Transcriptions API orqali matnga aylantiradi."""
    normalized_mime, suffix = _normalize_audio_mime(mime_type)
    result = transcribe_audio(
        audio,
        filename=f"recording{suffix}",
        mime_type=normalized_mime,
        prompt=_STT_PROMPT,
    )
    return str(result.get("text") or "").strip()


def _transcribe_via_files_api(audio: bytes, mime_type: str) -> str:
    """Legacy compatibility wrapper for callers using the old helper name."""
    return _transcribe_bytes(audio, mime_type)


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


# ---------------------------------------------------------------------------
# Bitta topshiriq ajratish — manba (audio draft) uchun sodda yo'l
# ---------------------------------------------------------------------------
_SINGLE_TASK_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Topshiriq sarlavhasi"},
        "description": {"type": "string", "description": "Topshiriq tavsifi"},
        "priority": {
            "type": "string",
            "enum": ["yuqori", "o'rta", "past"],
            "description": "Topshiriq ustuvorligi",
        },
        "due_date": {
            "type": "string",
            "nullable": True,
            "description": (
                "Muddat FAQAT ISO sana formatida: YYYY-MM-DD. Nutqda "
                "nisbiy muddat aytilsa (masalan 'ertaga', 'dushanbagacha', "
                "'3 kun ichida', 'shu hafta oxirigacha') uni bugungi sanaga "
                "nisbatan aniq YYYY-MM-DD ga aylantiring. Muddat aytilmagan "
                "bo'lsa null qaytaring — o'zingizdan to'qib chiqarmang."
            ),
        },
    },
    "required": ["title", "description", "priority"],
}


def _build_single_task_prompt(transcript: str) -> str:
    return f"""Siz Toshkent viloyati hokimiyatining aqlli kotibisiz.

Quyida rahbar tomonidan aytilgan qisqa nutq matni. Nutqdan BITTA topshiriqning
asosiy maydonlarini ajratib oling: sarlavha, tavsif, ustuvorlik va muddat.
Belgilash (a'zo/ijrochi) kerak emas — faqat topshiriq mazmunini ajrating.
Barcha natijalar O'zbek tilida bo'lishi shart.

{_date_rule()}

=== NUTQ MATNI ===
{transcript}

=== KO'RSATMA ===
Faqat JSON qaytaring, boshqa hech narsa yozmang."""


def _generate_single_task_json(prompt: str) -> dict[str, Any]:
    text = complete(
        system="Faqat so'ralgan JSON obyektini qaytar.",
        user=prompt,
        max_output_tokens=1024,
        json_mode=True,
    )
    try:
        return json.loads(text or "{}")
    except json.JSONDecodeError as exc:
        raise GeminiOutputTooLong(
            "openai_invalid_json: model javobi to'liq JSON emas"
        ) from exc


async def extract_single_task(transcript: str) -> dict[str, Any]:
    prompt = _build_single_task_prompt(transcript)
    return await asyncio.get_event_loop().run_in_executor(
        None, _generate_single_task_json, prompt
    )


def extract_pdf_text(data: bytes) -> str:
    """PDF baytlaridan matn ajratish (pypdf)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
