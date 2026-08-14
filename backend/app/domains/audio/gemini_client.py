"""OpenAI meeting diarization client.

The module name and ``gemini_file_uri`` output field remain for database and
import compatibility; no Google API is called.
"""
from __future__ import annotations

import logging
import os
import pathlib
import time
from functools import lru_cache
from typing import List, Optional

from pydantic import BaseModel, Field, ValidationError

from app.shared.openai_client import OpenAIAPIError, transcribe_audio

logger = logging.getLogger(__name__)


class _TransientSTTError(Exception):
    """Transient OpenAI failure; do not commit the Kafka offset."""


class _PermanentSTTError(Exception):
    """Permanent OpenAI or response-validation failure."""


class Utterance(BaseModel):
    speaker_id: str = Field(..., description="Provider speaker label")
    speaker_name: Optional[str] = None
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)
    text: str = Field(..., min_length=1)
    language: Optional[str] = None


class MeetingTranscription(BaseModel):
    utterances: List[Utterance]
    model_name: str = Field(..., description="OpenAI diarization model used")
    gemini_file_uri: Optional[str] = Field(
        None,
        description="Legacy field retained for persisted-record compatibility",
    )


def _build_prompt(
    languages: list[str],
    template_context: dict | None = None,
) -> str:
    """Retained for callers/tests; the diarization endpoint needs no prompt."""

    language_text = " and ".join(languages) if languages else "Uzbek and Russian"
    context = template_context or {}
    meeting_name = context.get("name")
    prefix = f"Meeting: {meeting_name}. " if meeting_name else ""
    return f"{prefix}Transcribe and diarize {language_text} meeting audio."


def _utterances_from_response(data: dict) -> list[Utterance]:
    segments = data.get("segments") or []
    utterances: list[Utterance] = []
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        speaker = str(segment.get("speaker") or "Speaker").strip()
        try:
            start_ms = max(0, round(float(segment.get("start") or 0) * 1000))
            end_ms = max(start_ms, round(float(segment.get("end") or 0) * 1000))
            utterances.append(
                Utterance(
                    speaker_id=speaker,
                    speaker_name=None,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                    language=None,
                )
            )
        except (TypeError, ValueError, ValidationError) as exc:
            raise _PermanentSTTError(
                f"OpenAI diarization segment is invalid: {segment}"
            ) from exc
    return utterances


@lru_cache(maxsize=1)
def _get_whisper_model():
    """Load the local Uzbek STT model once per finalize-worker process."""

    from faster_whisper import WhisperModel

    model_size = os.environ.get("WHISPER_MODEL_SIZE", "small")
    device = os.environ.get("WHISPER_DEVICE", "cpu")
    compute_type = os.environ.get("WHISPER_COMPUTE_TYPE", "int8")
    logger.info(
        "Loading meeting faster-whisper model size=%s device=%s compute_type=%s",
        model_size,
        device,
        compute_type,
    )
    return WhisperModel(model_size, device=device, compute_type=compute_type)


def _transcribe_with_whisper(
    path: pathlib.Path,
    *,
    language: str | None,
) -> MeetingTranscription:
    """Transcribe locally when OpenAI is unavailable or not configured."""

    try:
        model = _get_whisper_model()
        segments, _info = model.transcribe(
            str(path),
            language=language or "uz",
            beam_size=5,
            vad_filter=True,
            initial_prompt=(
                "Bu o'zbek tilidagi rasmiy yig'ilish bayonnomasi. "
                "Ismlar, tashkilotlar, sanalar va topshiriqlarni aniq yozing."
            ),
        )
        utterances = [
            Utterance(
                speaker_id="Speaker 1",
                start_ms=max(0, round(float(segment.start) * 1000)),
                end_ms=max(0, round(float(segment.end) * 1000)),
                text=str(segment.text).strip(),
                language=language or "uz",
            )
            for segment in segments
            if str(segment.text).strip()
        ]
    except Exception as exc:  # noqa: BLE001 — workerga provider xatosi sifatida chiqadi
        raise _TransientSTTError(f"faster-whisper transcription failed: {exc}") from exc

    if not utterances:
        raise _PermanentSTTError(
            "whisper_empty_response: audio ichidan nutq aniqlanmadi"
        )
    model_size = os.environ.get("WHISPER_MODEL_SIZE", "small")
    return MeetingTranscription(
        utterances=utterances,
        model_name=f"faster-whisper-{model_size}",
        gemini_file_uri=None,
    )


def transcribe_meeting(
    path: pathlib.Path,
    languages: list[str] | None = None,
    mime_type: str = "audio/webm",
    template_context: dict | None = None,
) -> MeetingTranscription:
    """Transcribe a merged meeting file with OpenAI or local Whisper."""

    from app.shared.core.config import settings

    del template_context
    language = languages[0] if languages else None
    provider = settings.STT_PROVIDER.strip().lower()
    if provider == "whisper" or not settings.OPENAI_API_KEY:
        if not settings.OPENAI_API_KEY:
            logger.warning(
                "OPENAI_API_KEY is not configured; using local faster-whisper"
            )
        return _transcribe_with_whisper(path, language=language)

    try:
        audio = path.read_bytes()
    except OSError as exc:
        raise _PermanentSTTError(f"Meeting audio could not be read: {path}") from exc

    delay = 2.0
    for attempt in range(5):
        try:
            data = transcribe_audio(
                audio,
                filename=path.name,
                mime_type=mime_type,
                language=language,
                diarize=True,
            )
            utterances = _utterances_from_response(data)
            for utterance in utterances:
                utterance.language = language
            if not utterances:
                raise _PermanentSTTError(
                    "openai_empty_response: OpenAI returned no diarized utterances"
                )
            return MeetingTranscription(
                utterances=utterances,
                model_name=settings.OPENAI_DIARIZATION_MODEL,
                gemini_file_uri=None,
            )
        except OpenAIAPIError as exc:
            if exc.retryable and attempt < 4:
                logger.warning(
                    "OpenAI diarization attempt %d/5 failed; retrying in %.1fs: %s",
                    attempt + 1,
                    delay,
                    exc,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            logger.warning(
                "OpenAI diarization unavailable after %d attempt(s); "
                "falling back to local faster-whisper: %s",
                attempt + 1,
                exc,
            )
            return _transcribe_with_whisper(path, language=language)

    raise _TransientSTTError("OpenAI diarization retries exhausted")
