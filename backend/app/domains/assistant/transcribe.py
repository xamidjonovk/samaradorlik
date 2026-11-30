# -*- coding: utf-8 -*-
"""Speech-to-text for the assistant via OpenAI Transcriptions API."""
from __future__ import annotations

import asyncio

from app.domains.virtual_office import gemini
from app.shared.openai_client import transcribe_audio

_INSTRUCTION = gemini._STT_PROMPT


def _transcribe_sync(audio: bytes, mime_type: str) -> str:
    normalized_mime, suffix = gemini._normalize_audio_mime(mime_type)
    result = transcribe_audio(
        audio,
        filename=f"assistant{suffix}",
        mime_type=normalized_mime,
        prompt=_INSTRUCTION,
    )
    return str(result.get("text") or "").strip()


async def transcribe(audio: bytes, mime_type: str) -> str:
    """Return the spoken words, or '' when nothing was recognised."""
    return await asyncio.get_event_loop().run_in_executor(
        None, _transcribe_sync, audio, mime_type
    )
