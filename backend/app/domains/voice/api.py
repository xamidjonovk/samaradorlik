# -*- coding: utf-8 -*-
"""Ovozli yordamchi endpointlari — Yandex SpeechKit STT/TTS + YandexGPT.

  GET  /voice/status    provayder sozlanganmi (UI tugmani shu asosda ko'rsatadi)
  POST /voice/tts       {text} → audio/ogg baytlari (bir martalik e'lon)
  POST /voice/ask       xom LPCM tanasi → {question, answer, audio_b64}
  GET  /voice/summary   joriy holat xulosasi → {text, audio_b64}

Audio format shartnomasi (SpeechKit v1 talabi — o'zgartirilmaydi):
  yuqoriga:  LPCM 16-bit signed, mono, 16000 Hz, kontersiz, WAV sarlavhasiz
  pastga:    OggOpus (xom `audio/ogg` yoki JSON ichida base64)
"""
from __future__ import annotations

import base64
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.domains.users.models import User
from app.domains.voice import service, yandex
from app.domains.voice.schemas import (
    TtsIn,
    VoiceAskOut,
    VoiceStatusOut,
    VoiceSummaryOut,
    VoiceTextAskIn,
)
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status", response_model=VoiceStatusOut)
async def voice_status(current_user: User = Depends(get_current_user)):
    """Kalit sozlanganmi. Yo'q bo'lsa UI ovoz tugmasini ko'rsatmaydi."""
    return VoiceStatusOut(enabled=yandex.enabled())


@router.post("/tts")
async def voice_tts(
    payload: TtsIn,
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Matnni OggOpus ovozga aylantiradi."""
    audio = await service.synthesize(payload.text)
    if audio is None:
        raise HTTPException(status_code=503, detail="Ovoz sintezi mavjud emas")
    return Response(content=audio, media_type="audio/ogg")


@router.post("/ask", response_model=VoiceAskOut)
async def voice_ask(
    request: Request,
    sr: int = Query(16000, description="LPCM namuna chastotasi (Hz)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Xom LPCM savol → matn → javob → ovoz. To'liq STT/LLM/TTS zanjiri."""
    body = await request.body()

    if len(body) < settings.YANDEX_STT_MIN_BYTES:
        raise HTTPException(status_code=400, detail="audio too short")

    # SpeechKit v1 qattiq chegarasi — undan ortig'i kesiladi (rad etilmaydi).
    if len(body) > settings.YANDEX_STT_MAX_BYTES:
        body = body[: settings.YANDEX_STT_MAX_BYTES]

    question = await yandex.stt(body, sample_rate=sr)
    if not question:
        question = await service.transcribe_with_openai(body, sample_rate=sr)
    if not question:
        raise HTTPException(status_code=422, detail="speech not recognized")

    result = await service.answer_question(db, user=current_user, question=question)
    answer = result["answer"]
    audio = await service.synthesize(answer)

    return VoiceAskOut(
        question=question,
        answer=answer,
        audio_b64=base64.b64encode(audio).decode() if audio else None,
        navigation=result.get("navigation"),
        message_draft=result.get("message_draft"),
    )


@router.post("/ask-text", response_model=VoiceAskOut)
async def voice_ask_text(
    payload: VoiceTextAskIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Typed question → the same task/dashboard assistant, without STT/TTS."""
    question = payload.text.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is empty")
    result = await service.answer_question(db, user=current_user, question=question)
    return VoiceAskOut(
        question=question,
        answer=result["answer"],
        audio_b64=None,
        navigation=result.get("navigation"),
        message_draft=result.get("message_draft"),
    )


@router.get("/summary", response_model=VoiceSummaryOut)
async def voice_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Joriy topshiriqlar holatining qisqa ovozli xulosasi."""
    text = await service.build_summary_text(db, user=current_user)
    audio = await service.synthesize(text)
    return VoiceSummaryOut(
        text=text,
        audio_b64=base64.b64encode(audio).decode() if audio else None,
    )
