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

_TASK_MODELS = ["gemini-2.5-flash", "gemini-flash-latest"]


@lru_cache(maxsize=1)
def _client():
    from google import genai  # lazy — google-genai allaqachon o'rnatilgan
    return genai.Client(api_key=settings.GEMINI_API_KEY)


# Gemini vaqtinchalik (transient) xatolari — qayta urinishga arziydi.
# Aniqroq markerlar: "500"/"deadline"/"try again" kabi keng mos kelishlar olib
# tashlandi (ular xato-bo'lmagan matnlarga ham mos kelib, keraksiz retry qilardi).
_TRANSIENT_MARKERS = (
    "503", "429", "unavailable", "overloaded", "resource_exhausted",
    "rate limit", "deadline exceeded", "internal error",
)


def _is_transient(exc: Exception) -> bool:
    s = str(exc).lower()
    return any(m in s for m in _TRANSIENT_MARKERS)


def _generate_content_retry(model: str, contents, config, *, attempts: int = 2):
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
            time.sleep(min(2 ** i, 4))  # 1s, 2s (cap 4s)
    raise last_err  # type: ignore[misc]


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


def _finish_reason(resp) -> str:
    """Nomzodning finish_reason i katta harfda ('' — agar yo'q bo'lsa).

    `audio`/`task_analysis` domenlaridagi bir xil tekshiruv bilan mos.
    """
    candidates = getattr(resp, "candidates", None) or []
    if not candidates:
        return ""
    fr = getattr(candidates[0], "finish_reason", None)
    return str(fr).upper() if fr is not None else ""


def _loads_checked(resp) -> dict[str, Any]:
    """finish_reason ni tekshirib, keyin JSON ni o'qiydi.

    MAX_TOKENS da json.loads "Unterminated string ..." beradi — bu sababni
    yashiradi. Shuning uchun .text ga tegishdan OLDIN tekshiramiz.
    """
    if _finish_reason(resp).endswith("MAX_TOKENS"):
        raise GeminiOutputTooLong(
            "gemini_max_tokens: model javobi chegaradan oshdi (nutq juda uzun)"
        )
    return json.loads(resp.text or "{}")


def _generate_json(prompt: str) -> dict[str, Any]:
    from google.genai import types
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_RESPONSE_SCHEMA,
        temperature=0.2,
        # Uzun nutq → ko'p topshiriq, har biri 36-belgili UUID + o'zbekcha
        # title/description (~2-3 token/so'z). 2048 da JSON satr o'rtasida
        # uzilib, json.loads "Unterminated string ..." berardi. 5 daqiqalik
        # yozuv (~12 topshiriq ≈ 2-3k token) uchun 8192 zaxira qoldiradi.
        max_output_tokens=8192,
    )
    last_err: Exception | None = None
    for model in _TASK_MODELS:  # 503 da keyingi modelga ham o'tadi (har biri retry bilan)
        try:
            resp = _generate_content_retry(model, prompt, config)
            return _loads_checked(resp)
        except GeminiOutputTooLong:
            # Determinstik: cap `config` da — barcha _TASK_MODELS uchun bir xil.
            # Keyingi modelga o'tish aynan shu joyda yana uziladi, shuning uchun
            # bekorga chaqirmasdan darhol chiqamiz.
            raise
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


# Gemini inline-request cap. Ostidagi audioni to'g'ridan-to'g'ri bayt sifatida
# yuboramiz — Files API upload + ACTIVE-poll (asosiy sekinlik manbai) chetlab
# o'tiladi. Kattaroq fayllar Files API. Chegara `audio`/meetings pipeline bilan
# bir xil setting (GEMINI_INLINE_AUDIO_MAX_BYTES) dan olinadi.
_STT_PROMPT = (
    "Bu o'zbekcha audio. Faqat aytilgan matnni so'zma-so'z qaytaring, "
    "boshqa hech narsa yozmang."
)


def _transcribe_bytes(audio: bytes, mime_type: str) -> str:
    """Audioni transkripsiya qiladi. Kichik audio → inline (tez), aks holda Files API."""
    from google.genai import types as gtypes

    model = getattr(settings, "GEMINI_STT_MODEL", None) or "gemini-2.0-flash"
    gemini_mime, _ = _normalize_audio_mime(mime_type)

    # Tez yo'l: kichik audioni inline bayt sifatida yuborish (upload/poll yo'q).
    # SDK versiyasi Part.from_bytes ni qo'llab-quvvatlamasa — Files API ga tushamiz.
    inline_max = getattr(settings, "GEMINI_INLINE_AUDIO_MAX_BYTES", 19 * 1024 * 1024)
    if len(audio) <= inline_max:
        try:
            part = gtypes.Part.from_bytes(data=audio, mime_type=gemini_mime)
        except Exception:  # noqa: BLE001
            part = None
        if part is not None:
            resp = _generate_content_retry(
                model,
                [part, _STT_PROMPT],
                gtypes.GenerateContentConfig(temperature=0.0),
            )
            return (resp.text or "").strip()

    return _transcribe_via_files_api(audio, mime_type)


def _transcribe_via_files_api(audio: bytes, mime_type: str) -> str:
    """Katta audio uchun Files API yo'li (core `audio` domeni bilan bir xil)."""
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
        # ACTIVE bo'lguncha kutish (max ~120s, eksponensial backoff).
        # Kichik audio fayllar odatda <1s ichida tayyor — past pol (0.2s) bilan
        # birinchi tekshiruvni tez qilamiz, keyin sekinlashadi.
        wait = 0.2
        elapsed = 0.0
        while elapsed < 120:
            state = str(getattr(uploaded, "state", "")).upper()
            if state == "ACTIVE":
                break
            if state == "FAILED":
                raise RuntimeError("Gemini Files API fayli FAILED holatda")
            time.sleep(wait)
            elapsed += wait
            wait = min(wait * 1.5, 3)  # 0.2 → 0.3 → 0.45 → … cap at 3s
            uploaded = client.files.get(name=uploaded.name)

        resp = _generate_content_retry(
            model,
            [uploaded, _STT_PROMPT],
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
    from google.genai import types
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_SINGLE_TASK_SCHEMA,
        temperature=0.2,
        # 512 was too tight — an unremarkable title+description alone can
        # exceed it and truncate the JSON mid-string (json.loads then raises
        # "Unterminated string..."). 1024 leaves real headroom for one task's
        # fields without the multi-task/summary budget of _generate_json's 2048.
        max_output_tokens=1024,
    )
    last_err: Exception | None = None
    for model in _TASK_MODELS:
        try:
            resp = _generate_content_retry(model, prompt, config)
            return _loads_checked(resp)
        except GeminiOutputTooLong:
            raise  # cap `config` da — keyingi model ham xuddi shu joyda uziladi
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise RuntimeError(f"Gemini bitta topshiriq ajratish ishlamadi: {last_err}")


async def extract_single_task(transcript: str) -> dict[str, Any]:
    prompt = _build_single_task_prompt(transcript)
    return await asyncio.get_event_loop().run_in_executor(
        None, _generate_single_task_json, prompt
    )


# ---------------------------------------------------------------------------
# Erkin matnli javob — topshiriqlar bo'yicha savol-javob uchun
# ---------------------------------------------------------------------------
_ANSWER_MAX_TOKENS = 2048


def _answer_config():
    """Erkin matn uchun config — JSON sxema yo'q, "thinking" o'chirilgan.

    gemini-2.5-flash da "thinking" yoqilgan bo'lsa, budjet o'ylashga sarflanib
    javob matni bo'sh qaytishi mumkin (finish_reason=MAX_TOKENS). Javob qisqa
    (ovozda o'qiladi) — o'ylash kerak emas. SDK eski bo'lsa ThinkingConfig
    bo'lmaydi, o'shanda oddiy config bilan davom etamiz.
    """
    from google.genai import types
    try:
        return types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=_ANSWER_MAX_TOKENS,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
        )
    except Exception:  # noqa: BLE001 — SDK ThinkingConfig ni qo'llamasa
        return types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=_ANSWER_MAX_TOKENS,
        )


def _generate_text(prompt: str) -> str:
    config = _answer_config()
    last_err: Exception | None = None
    for model in _TASK_MODELS:
        try:
            resp = _generate_content_retry(model, prompt, config)
            if _finish_reason(resp).endswith("MAX_TOKENS"):
                raise GeminiOutputTooLong(
                    "gemini_max_tokens: javob chegaradan oshdi"
                )
            text = (resp.text or "").strip()
            if text:
                return text
            last_err = RuntimeError("bo'sh javob")
        except GeminiOutputTooLong:
            raise  # cap `config` da — keyingi model ham xuddi shu joyda uziladi
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise RuntimeError(f"Gemini matnli javob bermadi: {last_err}")


async def answer_text(prompt: str) -> str:
    """Promptga erkin matnli (JSON emas) javob qaytaradi."""
    return await asyncio.get_event_loop().run_in_executor(None, _generate_text, prompt)


def extract_pdf_text(data: bytes) -> str:
    """PDF baytlaridan matn ajratish (pypdf)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
