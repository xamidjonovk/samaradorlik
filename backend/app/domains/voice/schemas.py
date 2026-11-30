# -*- coding: utf-8 -*-
"""Ovozli yordamchi sxemalari (Yandex SpeechKit + YandexGPT)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class TtsIn(BaseModel):
    """POST /voice/tts — bir martalik ovozli e'lon."""

    text: str = Field(..., min_length=1)


class VoiceTextAskIn(BaseModel):
    """POST /voice/ask-text — typed question for the same assistant."""

    text: str = Field(..., min_length=1, max_length=2000)


class VoiceNavigationOut(BaseModel):
    url: str
    label: str


class VoiceMessageDraftOut(BaseModel):
    title: str
    body: str
    user_ids: list[str]
    recipients: list[str]


class VoiceAskOut(BaseModel):
    """POST /voice/ask javobi.

    `audio_b64` — OggOpus base64. TTS ishlamay qolsa None bo'ladi, lekin
    matnli javob baribir qaytadi (ovoz qatlami ilovani to'sib qo'ymaydi).
    """

    question: str
    answer: str
    audio_b64: str | None = None
    navigation: VoiceNavigationOut | None = None
    message_draft: VoiceMessageDraftOut | None = None


class VoiceSummaryOut(BaseModel):
    """GET /voice/summary — joriy topshiriqlar holatining ovozli xulosasi."""

    text: str
    audio_b64: str | None = None


class VoiceStatusOut(BaseModel):
    """GET /voice/status — provayder sozlanganmi (UI tugmani shu asosda ko'rsatadi)."""

    enabled: bool
