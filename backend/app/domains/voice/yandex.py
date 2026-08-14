# -*- coding: utf-8 -*-
"""Yandex Cloud provayder mijozi — SpeechKit STT/TTS + YandexGPT.

Barcha chaqiruvlar SERVER tomonda bajariladi; brauzer API kalitni ko'rmaydi.

Xatolik siyosati (majburiy): har bir funksiya non-200 yoki tarmoq xatosida
`None` qaytaradi va javob tanasini qisqartirib log qiladi. So'rov yo'liga
hech qachon exception otilmaydi — ovoz qatlami butunlay o'lik bo'lsa ham
ilova ishlayveradi.
"""
from __future__ import annotations

import asyncio
import logging

import httpx

from app.shared.core.config import settings

logger = logging.getLogger(__name__)

STT_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
LLM_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
TTS_URL = "https://tts.api.cloud.yandex.net/speech/v1/tts:synthesize"

# STT/TTS qisqa chaqiruvlar; LLM sekinroq bo'lishi mumkin.
_STT_TIMEOUT = 30.0
_LLM_TIMEOUT = 45.0
_TTS_TIMEOUT = 30.0
_LLM_ATTEMPTS = 3
_LLM_RETRY_DELAY = 0.5


def enabled() -> bool:
    """Kalit va folder mavjudmi — yo'q bo'lsa butun ovoz qatlami o'chirilgan."""
    return bool(settings.YANDEX_API_KEY and settings.YANDEX_FOLDER_ID)


def _headers() -> dict[str, str]:
    return {"Authorization": f"Api-Key {settings.YANDEX_API_KEY}"}


def _log_bad(label: str, resp: httpx.Response) -> None:
    body = resp.text[:300] if resp.text else ""
    logger.warning("yandex %s failed: status=%s body=%s", label, resp.status_code, body)


# ---------------------------------------------------------------------------
# STT — raw LPCM 16-bit signed, mono
# ---------------------------------------------------------------------------
async def stt(pcm: bytes, *, sample_rate: int = 16000, lang: str | None = None) -> str | None:
    """LPCM baytlarini matnga aylantiradi. Tanilmasa/xatoda None."""
    if not enabled() or not pcm:
        return None

    primary = lang or settings.YANDEX_VOICE_LANG
    fallback = settings.YANDEX_STT_FALLBACK_LANG
    # Har bir lokal SpeechKit v1 da qo'llanmaydi — birinchi urinish xato bersa
    # zaxira til bilan bir marta qayta uriniladi.
    langs = [primary] + ([fallback] if fallback and fallback != primary else [])

    try:
        async with httpx.AsyncClient(timeout=_STT_TIMEOUT) as client:
            for candidate in langs:
                resp = await client.post(
                    STT_URL,
                    params={
                        "lang": candidate,
                        "folderId": settings.YANDEX_FOLDER_ID,
                        "format": "lpcm",
                        "sampleRateHertz": str(sample_rate),
                    },
                    headers={**_headers(), "Content-Type": "application/octet-stream"},
                    content=pcm,
                )
                if resp.status_code == 200:
                    return (resp.json().get("result") or "").strip()
                _log_bad(f"stt(lang={candidate})", resp)
    except Exception:  # noqa: BLE001 — so'rov yo'liga otilmaydi
        logger.exception("yandex stt request error")
    return None


# ---------------------------------------------------------------------------
# LLM — YandexGPT Foundation Models
# ---------------------------------------------------------------------------
async def llm(system_text: str, user_text: str, *, max_tokens: int = 300) -> str | None:
    """system + user xabardan javob matnini qaytaradi, xatoda None.

    YandexGPT'dagi qisqa 429/5xx va tarmoq uzilishlari foydalanuvchiga darhol
    xato bo'lib ko'rinmasligi uchun uch martagacha qayta uriniladi.
    """
    if not enabled():
        return None

    model_uri = f"gpt://{settings.YANDEX_FOLDER_ID}/{settings.YANDEX_GPT_MODEL}"
    payload = {
        "modelUri": model_uri,
        "completionOptions": {"temperature": 0.3, "maxTokens": str(max_tokens)},
        "messages": [
            {"role": "system", "text": system_text},
            {"role": "user", "text": user_text},
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=_LLM_TIMEOUT) as client:
            for attempt in range(_LLM_ATTEMPTS):
                try:
                    resp = await client.post(LLM_URL, headers=_headers(), json=payload)
                    if resp.status_code == 200:
                        alternatives = (
                            (resp.json().get("result") or {}).get("alternatives") or []
                        )
                        if not alternatives:
                            logger.warning("yandex llm: bo'sh alternatives")
                            return None
                        return (
                            alternatives[0].get("message", {}).get("text") or ""
                        ).strip() or None

                    _log_bad(f"llm(attempt={attempt + 1})", resp)
                    retryable = resp.status_code == 429 or resp.status_code >= 500
                    if not retryable or attempt == _LLM_ATTEMPTS - 1:
                        return None
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    logger.warning(
                        "yandex llm request attempt %d/%d failed: %s",
                        attempt + 1,
                        _LLM_ATTEMPTS,
                        exc,
                    )
                    if attempt == _LLM_ATTEMPTS - 1:
                        return None
                except Exception:  # noqa: BLE001
                    logger.exception("yandex llm request error")
                    return None

                await asyncio.sleep(_LLM_RETRY_DELAY * (2**attempt))
    except Exception:  # noqa: BLE001 — so'rov yo'liga otilmaydi
        logger.exception("yandex llm client error")
    return None


# ---------------------------------------------------------------------------
# TTS — OggOpus
# ---------------------------------------------------------------------------
async def tts(text: str, *, lang: str | None = None, voice: str | None = None) -> bytes | None:
    """Matnni OggOpus audioga aylantiradi, xatoda None."""
    if not enabled() or not text.strip():
        return None

    clipped = text.strip()[: settings.YANDEX_TTS_MAX_CHARS]
    data = {
        "text": clipped,
        "lang": lang or settings.YANDEX_VOICE_LANG,
        "voice": voice or settings.YANDEX_TTS_VOICE,
        "format": "oggopus",
        "folderId": settings.YANDEX_FOLDER_ID,
    }

    try:
        async with httpx.AsyncClient(timeout=_TTS_TIMEOUT) as client:
            resp = await client.post(TTS_URL, headers=_headers(), data=data)
            if resp.status_code != 200:
                _log_bad("tts", resp)
                return None
            return resp.content or None
    except Exception:  # noqa: BLE001
        logger.exception("yandex tts request error")
    return None
