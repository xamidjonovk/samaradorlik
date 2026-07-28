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
- If the primary model's retries are exhausted and still empty, one more
  attempt is made with settings.GEMINI_BATCH_FALLBACK_MODEL (default
  gemini-2.5-flash) before giving up (bd samaradorlik-2v5)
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


class _GeminiResponseSchema(BaseModel):
    """Schema passed to Gemini's structured output. Only the fields the model
    must produce — ``model_name`` and ``gemini_file_uri`` are filled in
    Python after the API returns and must NOT be requested from Gemini."""

    utterances: List[Utterance]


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

    return base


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

    result = _generate_transcript(client, model_name, contents, gtypes, file_uri)
    if result is not None:
        return result

    # Primary model exhausted its in-call retries and every attempt came back
    # empty (bd samaradorlik-2v5). gemini-2.5-pro deterministically re-returns
    # empty for near-silent audio, but occasionally a different model succeeds
    # where -pro gives up — try the configured fallback model ONCE before
    # giving up entirely.
    fallback_model = getattr(settings, "GEMINI_BATCH_FALLBACK_MODEL", "gemini-2.5-flash")
    logger.warning(
        "Gemini model=%s returned empty after all retries — trying fallback model=%s",
        model_name, fallback_model,
    )
    fallback_result = _generate_transcript(
        client, fallback_model, contents, gtypes, file_uri, max_retries=0
    )
    if fallback_result is not None:
        return fallback_result

    # Fallback also came back empty — terminal.
    raise _PermanentSTTError(
        f"gemini_empty_response: Gemini returned empty transcript "
        f"after all retries on model={model_name} and fallback={fallback_model}"
    )


def _generate_transcript(
    client,
    model_name: str,
    contents: list,
    gtypes,
    file_uri: str | None,
    max_retries: int = 4,
) -> MeetingTranscription | None:
    """Call ``client.models.generate_content`` for ``model_name``, retrying on
    empty responses and transient errors.

    Returns the validated ``MeetingTranscription`` on success, or ``None`` if
    every attempt came back with a well-formed but empty transcript (the
    caller decides whether to try a fallback model or give up). Raises
    ``_TransientSTTError``/``_PermanentSTTError`` for all other failure modes
    (blocked content, invalid schema, non-retryable API errors), exactly as
    before this was extracted from ``transcribe_meeting``.
    """
    delay = 2.0
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=gtypes.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GeminiResponseSchema,
                ),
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

            # Surface finish_reason / safety_ratings BEFORE touching response.text.
            # Root cause (2026-07-03): response.text can come back empty for
            # reasons other than "the audio was silent" — e.g. finish_reason
            # SAFETY/RECITATION/PROHIBITED_CONTENT/MAX_TOKENS/OTHER, or a
            # candidate being blocked outright. Previously these all collapsed
            # into the same "gemini_empty_response" bucket as genuine silence,
            # making the two indistinguishable from logs/error_reason alone.
            finish_reason = None
            safety_ratings = None
            candidates = getattr(response, "candidates", None) or []
            if candidates:
                first = candidates[0]
                finish_reason = getattr(first, "finish_reason", None)
                safety_ratings = getattr(first, "safety_ratings", None)
                if finish_reason is not None:
                    logger.info(
                        "Gemini batch STT finish_reason=%s safety_ratings=%s model=%s",
                        finish_reason, safety_ratings, model_name,
                    )

            finish_reason_str = str(finish_reason) if finish_reason is not None else ""
            non_stop_finish = finish_reason_str and not finish_reason_str.endswith(
                ("STOP", "FINISH_REASON_UNSPECIFIED")
            )

            raw_text = (response.text or "").strip() if _has_text(response) else ""

            if not raw_text and non_stop_finish:
                # Distinct, diagnosable reason code instead of the generic
                # "gemini_empty_response" — this is a block/truncation, not
                # necessarily silent audio. finalize.py splits on the first
                # ":" for audio_sessions.error_reason, so keep the prefix
                # short and stable.
                raise _PermanentSTTError(
                    f"gemini_blocked_{finish_reason_str.lower()}: Gemini returned empty "
                    f"text with finish_reason={finish_reason_str} safety_ratings="
                    f"{safety_ratings} model={model_name}"
                )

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

            # Empty-response retry: gemini-2.5-pro intermittently returns a
            # well-formed but EMPTY transcript ({"utterances": []}) for audio
            # that is clearly audible. This is a transient model hiccup, not a
            # silent recording — retry a few times before giving up so a single
            # flaky call does not permanently fail an otherwise-good session.
            plain_text = " ".join(u.text.strip() for u in utterances).strip()
            if not utterances and not plain_text:
                if attempt < max_retries:
                    logger.warning(
                        "Gemini returned EMPTY transcript (attempt %d/%d) "
                        "output_tokens=%s — retrying in %.1fs",
                        attempt + 1,
                        max_retries,
                        getattr(
                            getattr(response, "usage_metadata", None),
                            "candidates_token_count",
                            "?",
                        ),
                        delay,
                    )
                    time.sleep(delay)
                    delay = min(delay * 2, 30.0)
                    continue
                # Exhausted in-call retries for this model — let the caller
                # decide whether to try a fallback model or give up.
                logger.warning(
                    "Gemini model=%s returned empty transcript after %d attempts",
                    model_name, max_retries + 1,
                )
                return None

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


def _has_text(response) -> bool:
    """Return True if accessing response.text is safe.

    The google-genai SDK's `.text` property can raise (rather than return
    None/empty) when the candidate was blocked before producing any Part —
    e.g. a prompt-level safety block. Guard so we fall through to the
    finish_reason/safety_ratings diagnostic path instead of crashing with an
    unrelated AttributeError/ValueError that would masquerade as a generic
    _TransientSTTError via the outer except-Exception clause.
    """
    try:
        _ = response.text
        return True
    except Exception:
        return False


def _is_retryable(exc_str: str) -> bool:
    return (
        "429" in exc_str
        or "RESOURCE_EXHAUSTED" in exc_str
        or "500" in exc_str
        or "502" in exc_str
        or "503" in exc_str
    )
