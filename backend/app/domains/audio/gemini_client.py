"""Gemini Files API wrapper for batch meeting transcription.

Projects: projects-shcy

Responsibilities
----------------
- transcribe_meeting(path, languages) -> MeetingTranscription
- Always uses the Files API (inline path skipped — meetings can exceed 19 MB)
- Polls upload state with a 180s cap; raises _TransientSTTError on timeout
- Submits a structured JSON schema prompt for diarized utterances
- Validates response with Pydantic
- Retries 4x on 429/5xx with exp backoff
- Raises _PermanentSTTError / _TransientSTTError (reusing stt_worker sentinels)
- Logs token usage per call
- Model from settings.GEMINI_BATCH_MODEL (default gemini-2.5-pro)
"""
from __future__ import annotations

import json
import logging
import os
import pathlib
import time
from typing import List, Optional

from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Reuse failure sentinels from stt_worker (avoid circular import)
# ---------------------------------------------------------------------------

class _TransientSTTError(Exception):
    """Transient — do NOT commit Kafka offset; redeliver."""


class _PermanentSTTError(Exception):
    """Permanent — route to DLQ and commit offset."""


# ---------------------------------------------------------------------------
# Output schema
# ---------------------------------------------------------------------------

class Utterance(BaseModel):
    speaker_id: str = Field(..., description="e.g. 'Speaker 1'")
    speaker_name: Optional[str] = Field(None, description="Name when identifiable from audio")
    start_ms: int = Field(..., ge=0, description="Start time in milliseconds from audio start")
    end_ms: int = Field(..., ge=0, description="End time in milliseconds from audio start")
    text: str = Field(..., min_length=1)
    language: Optional[str] = Field(None, description="'uz', 'ru', or mixed indicator")


class MeetingTranscription(BaseModel):
    utterances: List[Utterance] = Field(..., description="Ordered list of transcript utterances")
    model_name: str = Field(..., description="Gemini model used for transcription")
    gemini_file_uri: Optional[str] = Field(None, description="Gemini Files API URI (for re-runs)")


# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

_SCHEMA_JSON = json.dumps({
    "type": "object",
    "required": ["utterances"],
    "properties": {
        "utterances": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["speaker_id", "start_ms", "end_ms", "text"],
                "properties": {
                    "speaker_id": {"type": "string"},
                    "speaker_name": {"type": "string"},
                    "start_ms": {"type": "integer", "minimum": 0},
                    "end_ms": {"type": "integer", "minimum": 0},
                    "text": {"type": "string"},
                    "language": {"type": "string"},
                },
            },
        }
    },
})


def _build_prompt(
    languages: list[str],
    template_context: dict | None = None,
) -> str:
    """Build the Gemini transcription prompt.

    When template_context is provided (projects-asi3) the prompt is enriched
    with recurring meeting metadata so the AI can leverage expected participants,
    agenda structure, and typical task types for smarter extraction.
    """
    lang_str = " and ".join(languages) if languages else "Uzbek and Russian"
    base = (
        f"Transcribe the following meeting audio. "
        f"Languages may include {lang_str}, often mixed. "
        "Diarize speakers as Speaker 1, Speaker 2, etc. "
        "When a speaker introduces themselves or is addressed by name, use that name "
        "in the speaker_name field; otherwise omit it. "
        "Provide per-utterance start_ms and end_ms timestamps in milliseconds "
        "relative to audio start. "
    )

    if template_context:
        ctx_parts: list[str] = []
        name = template_context.get("name")
        meeting_type = template_context.get("meeting_type")
        participants = template_context.get("expected_participants")
        agenda = template_context.get("agenda_structure")
        task_types = template_context.get("typical_task_types")

        if name:
            ctx_parts.append(f"Meeting name: {name}")
        if meeting_type and meeting_type != "custom":
            ctx_parts.append(f"Meeting type: {meeting_type}")
        if participants:
            names = ", ".join(
                p.get("name", str(p)) if isinstance(p, dict) else str(p)
                for p in participants
            )
            ctx_parts.append(f"Expected participants: {names}. Use these names when diarizing.")
        if agenda:
            ctx_parts.append(f"Agenda structure: {agenda}")
        if task_types:
            types_str = ", ".join(str(t) for t in task_types)
            ctx_parts.append(f"Typical task types discussed: {types_str}")

        if ctx_parts:
            context_block = (
                "This is a recurring meeting. Context:\n"
                + "\n".join(f"- {p}" for p in ctx_parts)
                + "\nUse this context to improve speaker identification and transcription accuracy.\n"
            )
            base = context_block + base

    return (
        base
        + "Respond ONLY with a JSON object matching this schema (no markdown, no commentary):\n"
        + _SCHEMA_JSON
    )


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """Return a cached google-genai client. Loaded once per worker process."""
    if not hasattr(_get_gemini_client, "_client"):
        try:
            from google import genai  # type: ignore[import]
        except ImportError as exc:
            raise _PermanentSTTError(
                "google-genai package not installed; cannot use GEMINI_BATCH_MODEL"
            ) from exc

        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            raise _PermanentSTTError(
                "GEMINI_API_KEY is not set; cannot use gemini_client.transcribe_meeting"
            )
        _get_gemini_client._client = genai.Client(api_key=api_key)
        logger.info("Gemini batch client initialised")
    return _get_gemini_client._client


def transcribe_meeting(
    path: pathlib.Path,
    languages: list[str] | None = None,
    mime_type: str = "audio/ogg",
    template_context: dict | None = None,
) -> MeetingTranscription:
    """Transcribe a full meeting audio file via Gemini Files API.

    Always uploads via Files API — meetings can exceed the 19 MB inline cap
    so we never attempt inline to keep the code path simple and predictable.

    Args:
        path:      Path to the merged opus/webm file on disk.
        languages: Language hints, default ['uz', 'ru'].
        mime_type: MIME type for the upload (default audio/ogg for .opus output).

    Returns:
        MeetingTranscription with validated utterances list.

    Raises:
        _TransientSTTError: 429/5xx or Files API timeout — let Kafka redeliver.
        _PermanentSTTError: 4xx (non-429), schema invalid, missing key — DLQ.
    """
    from app.shared.core.config import settings

    if languages is None:
        languages = ["uz", "ru"]

    model_name = getattr(settings, "GEMINI_BATCH_MODEL", "gemini-2.5-pro")
    client = _get_gemini_client()

    try:
        from google.genai import types as gtypes  # type: ignore[import]
    except ImportError as exc:
        raise _PermanentSTTError("google-genai not installed") from exc

    # -----------------------------------------------------------------------
    # Upload via Files API
    # -----------------------------------------------------------------------
    logger.info(
        "Gemini batch upload: path=%s size=%d mime=%s model=%s",
        path, path.stat().st_size, mime_type, model_name,
    )

    try:
        uploaded = client.files.upload(
            file=str(path),
            config=gtypes.UploadFileConfig(mime_type=mime_type),
        )
    except Exception as exc:
        exc_str = str(exc)
        if _is_retryable(exc_str):
            raise _TransientSTTError(f"Files API upload failed (transient): {exc_str}") from exc
        raise _PermanentSTTError(f"Files API upload failed (permanent): {exc_str}") from exc

    # Poll until ACTIVE (180s cap)
    deadline = time.time() + 180
    while True:
        state = str(getattr(uploaded, "state", "")).upper()
        if "ACTIVE" in state or "PROCESSED" in state:
            break
        if "FAILED" in state or "ERROR" in state:
            raise _PermanentSTTError(
                f"Gemini Files API file entered FAILED state: {uploaded.name}"
            )
        if time.time() > deadline:
            raise _TransientSTTError(
                f"Gemini Files API upload still PROCESSING after 180s: {uploaded.name}"
            )
        time.sleep(3)
        try:
            uploaded = client.files.get(name=uploaded.name)
        except Exception as poll_exc:
            raise _TransientSTTError(
                f"Files API poll failed: {poll_exc}"
            ) from poll_exc

    file_uri = getattr(uploaded, "uri", None) or getattr(uploaded, "name", None)
    logger.info("Gemini file active: uri=%s", file_uri)

    # -----------------------------------------------------------------------
    # Generate structured transcript
    # -----------------------------------------------------------------------
    prompt = _build_prompt(languages, template_context=template_context)
    contents: list = [uploaded, prompt]

    max_retries = 4
    delay = 2.0
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
            )

            # Log token usage
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                um = response.usage_metadata
                logger.info(
                    "Gemini batch STT usage model=%s prompt_tokens=%s output_tokens=%s total=%s",
                    model_name,
                    getattr(um, "prompt_token_count", "?"),
                    getattr(um, "candidates_token_count", "?"),
                    getattr(um, "total_token_count", "?"),
                )

            raw_text = (response.text or "").strip()
            # Strip markdown code fences if present
            if raw_text.startswith("```"):
                lines = raw_text.splitlines()
                raw_text = "\n".join(lines[1:-1]) if len(lines) > 2 else raw_text

            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError as parse_exc:
                raise _PermanentSTTError(
                    f"Gemini returned non-JSON response (first 200 chars): {raw_text[:200]}"
                ) from parse_exc

            # Validate with pydantic
            if "utterances" not in data:
                raise _PermanentSTTError(
                    f"Gemini response missing 'utterances' field: {raw_text[:200]}"
                )

            try:
                utterances = [Utterance(**u) for u in data["utterances"]]
            except (ValidationError, TypeError) as val_exc:
                raise _PermanentSTTError(
                    f"Gemini utterances schema validation failed: {val_exc}"
                ) from val_exc

            return MeetingTranscription(
                utterances=utterances,
                model_name=model_name,
                gemini_file_uri=file_uri,
            )

        except (_TransientSTTError, _PermanentSTTError):
            raise
        except Exception as exc:
            exc_str = str(exc)
            if attempt < max_retries and _is_retryable(exc_str):
                logger.warning(
                    "Gemini batch generate attempt %d/%d failed (%s), retry in %.1fs",
                    attempt + 1, max_retries, exc_str[:120], delay,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                last_exc = exc
                continue
            if _is_retryable(exc_str):
                raise _TransientSTTError(str(exc)) from exc
            raise _PermanentSTTError(str(exc)) from exc

    # Should never reach here, but satisfy type checker
    raise _TransientSTTError(f"Exhausted retries: {last_exc}")


def _is_retryable(exc_str: str) -> bool:
    return (
        "429" in exc_str
        or "RESOURCE_EXHAUSTED" in exc_str
        or "500" in exc_str
        or "502" in exc_str
        or "503" in exc_str
    )
