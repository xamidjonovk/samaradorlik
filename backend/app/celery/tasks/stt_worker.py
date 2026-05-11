"""STT Celery worker — Gemini (primary) / faster-whisper (fallback) pipeline.

Provider selection
------------------
Set ``STT_PROVIDER=gemini`` (default) to use Google Gemini multimodal API for
Uzbek transcription.  Set ``STT_PROVIDER=whisper`` to revert to the original
faster-whisper path without any code change.

Consumption model
-----------------
Two Celery tasks, each acting as a Kafka consumer loop:

  transcribe_chunk_consumer()
    Consumes audio.raw.chunks
    For each message:
      1. Fetch raw audio bytes from MinIO (minio_key)
      2. Transcribe via selected provider
      3. Persist AudioTranscript(is_final=False) to DB
      4. Publish to audio.transcripts.partial

  finalize_session_consumer()
    Consumes ai.analysis.requests (session end signal)
    For each message:
      1. Load all partial AudioTranscript rows for the session
      2. Concatenate into a single text
      3. Persist AudioTranscript(is_final=True)
      4. Publish to audio.transcripts.final
      5. Mark AudioSession as DONE

Design notes
------------
- Both consumers run with celery -A app.celery.app worker --queues stt.
- Consumer loops are intentionally blocking (Kafka poll inside an async loop
  wrapped by asyncio.run) — Celery tasks that never return are fine because
  we run them in dedicated workers with concurrency=1.
- Gemini: audio bytes are sent inline (base64) via the File-API-less path for
  chunks under 20 MB.  Retry with exponential backoff on 429/5xx.
- Token/cost is logged per chunk when Gemini returns usage metadata.

Offset commit policy (manual commit — enable_auto_commit=False)
---------------------------------------------------------------
Offsets are committed ONLY after a message is fully handled (DB persisted +
Kafka partial published, or routed to DLQ).  On any unhandled exception or
transient failure (429, 5xx, network), the offset is NOT committed so Kafka
redelivers the message.

Failure classification for audio.raw.chunks:
  Permanent (→ DLQ + commit):
    - MinIO key not found (NoSuchKey / 404)
    - Gemini 4xx response that is not 429
    - Empty / malformed payload (missing required fields)
  Transient (→ raise, no commit, let Kafka redeliver):
    - Gemini 429 / 5xx / network error
    - Any unexpected exception in the handler

DLQ topic: audio.raw.chunks.dlq
  Payload: original message value + {"__error": str, "__ts": epoch}
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import pathlib
import subprocess
import tempfile
import time
from typing import Any

from celery import shared_task

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Failure classification sentinels
# ---------------------------------------------------------------------------


class _TransientSTTError(Exception):
    """Transient failure — do NOT commit Kafka offset; let Kafka redeliver.

    Examples: Gemini 429, 5xx, network timeout.
    """


class _PermanentSTTError(Exception):
    """Permanent failure — route to DLQ and commit offset.

    Examples: MinIO key not found, Gemini 4xx (non-429), malformed payload.
    """


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run(coro):
    """Run a coroutine in a fresh event loop (Celery task context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Provider: Gemini
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """Return a cached google-genai client. Loaded once per worker process."""
    if not hasattr(_get_gemini_client, "_client"):
        from google import genai  # type: ignore[import]

        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set; cannot use STT_PROVIDER=gemini"
            )
        _get_gemini_client._client = genai.Client(api_key=api_key)
        logger.info("Gemini client initialised")
    return _get_gemini_client._client


def _transcribe_bytes_gemini(
    data: bytes,
    language: str | None = "uz",
    mime_type: str = "audio/ogg",
) -> tuple[str, None, None, None]:
    """Transcribe audio bytes via Gemini multimodal API.

    Returns (text, None, None, None) — Gemini does not return word-level
    timestamps in the basic transcription path.

    Retries on 429 / 5xx up to 4 times with exponential backoff.
    Logs token usage after each call.
    """
    from google import genai  # type: ignore[import]
    from google.genai import types as gtypes  # type: ignore[import]

    model_name = os.environ.get("GEMINI_STT_MODEL", "gemini-2.0-flash")
    client = _get_gemini_client()

    lang_hint = f" The audio is in {language} language." if language else ""
    prompt = (
        "Transcribe the following audio clip verbatim."
        + lang_hint
        + " Output only the transcript text, no commentary."
    )

    audio_part = gtypes.Part.from_bytes(data=data, mime_type=mime_type)

    max_retries = 4
    delay = 2.0
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[audio_part, prompt],
            )
            text = (response.text or "").strip()

            # Log token/cost metadata when available
            if hasattr(response, "usage_metadata") and response.usage_metadata:
                um = response.usage_metadata
                logger.info(
                    "Gemini STT usage: prompt_tokens=%s output_tokens=%s total=%s",
                    getattr(um, "prompt_token_count", "?"),
                    getattr(um, "candidates_token_count", "?"),
                    getattr(um, "total_token_count", "?"),
                )

            return text, None, None, None

        except (_TransientSTTError, _PermanentSTTError):
            # Already classified by a nested call — re-raise as-is.
            raise
        except Exception as exc:
            exc_str = str(exc)
            is_rate_limit = "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str
            is_server_err = any(c in exc_str for c in ("500", "503", "502"))
            is_retryable = is_rate_limit or is_server_err
            if attempt < max_retries and is_retryable:
                logger.warning(
                    "Gemini STT attempt %d/%d failed (%s), retrying in %.1fs",
                    attempt + 1, max_retries, exc_str[:120], delay,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            # Retries exhausted or non-retryable — classify for the consumer.
            if is_retryable:
                # Exhausted retries on 429/5xx → still transient (Kafka redeliver)
                raise _TransientSTTError(str(exc)) from exc
            else:
                # 4xx (not 429), model not found, etc. → permanent → DLQ
                raise _PermanentSTTError(str(exc)) from exc


# ---------------------------------------------------------------------------
# Provider: faster-whisper (fallback)
# ---------------------------------------------------------------------------

def _get_whisper_model():
    """Return a cached faster-whisper model. Loaded once per worker process."""
    if not hasattr(_get_whisper_model, "_model"):
        from faster_whisper import WhisperModel

        model_size = os.environ.get("WHISPER_MODEL_SIZE", "base")
        device = os.environ.get("WHISPER_DEVICE", "cpu")
        compute_type = os.environ.get("WHISPER_COMPUTE_TYPE", "int8")

        logger.info(
            "Loading faster-whisper model size=%s device=%s compute_type=%s",
            model_size, device, compute_type,
        )
        _get_whisper_model._model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
        )
        logger.info("faster-whisper model loaded")
    return _get_whisper_model._model


def _transcribe_bytes_whisper(
    data: bytes, language: str | None = None
) -> tuple[str, float | None, float | None, list[dict] | None]:
    """Run faster-whisper on raw audio bytes.

    Returns (text, start_time, end_time, word_timestamps).
    """
    model = _get_whisper_model()

    with tempfile.NamedTemporaryFile(suffix=".opus", delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name

    try:
        kwargs: dict[str, Any] = {"beam_size": 5, "word_timestamps": True}
        if language:
            kwargs["language"] = language

        segments, _info = model.transcribe(tmp_path, **kwargs)
        segments_list = list(segments)
        text = " ".join(seg.text.strip() for seg in segments_list).strip()

        if not segments_list:
            return text, None, None, None

        seg_start = segments_list[0].start
        seg_end = segments_list[-1].end

        words: list[dict] = []
        for seg in segments_list:
            if seg.words:
                for w in seg.words:
                    words.append({"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3)})

        return text, round(seg_start, 3), round(seg_end, 3), words if words else None
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Provider-agnostic transcription entry point
# ---------------------------------------------------------------------------

def _transcribe_bytes(
    data: bytes, language: str | None = None
) -> tuple[str, float | None, float | None, list[dict] | None]:
    """Dispatch to Gemini or whisper based on STT_PROVIDER env var."""
    provider = os.environ.get("STT_PROVIDER", "gemini").lower()
    if provider == "whisper":
        return _transcribe_bytes_whisper(data, language=language)
    # Default: gemini
    return _transcribe_bytes_gemini(data, language=language)


# ---------------------------------------------------------------------------
# Full-session merge + transcribe (session-end path)
# ---------------------------------------------------------------------------

def _merge_chunks_with_ffmpeg(parts: list[pathlib.Path], out_path: pathlib.Path) -> None:
    """Concatenate WebM/Opus chunk files into one WebM via ffmpeg concat demuxer.

    Each MediaRecorder timeslice produces a self-contained WebM segment with
    its own EBML header. Naive byte concatenation does NOT yield a valid file.
    The concat demuxer stitches them with `-c copy` (no re-encode), preserving
    Opus quality and finishing in milliseconds.
    """
    if not parts:
        raise _PermanentSTTError("no chunks to merge")

    listing = out_path.with_suffix(".concat.txt")
    with open(listing, "w") as fh:
        for p in parts:
            # ffmpeg concat list format: `file '<path>'` — single quotes are
            # literal; absolute paths avoid -safe 0 hassles.
            fh.write(f"file '{p.as_posix()}'\n")

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(listing),
        "-c", "copy",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    except FileNotFoundError as exc:
        raise _PermanentSTTError("ffmpeg not installed in worker image") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.decode("utf-8", errors="ignore") if exc.stderr else ""
        logger.warning("ffmpeg concat -c copy failed (%s) — retrying with re-encode", stderr[:200])
        # Fallback: re-encode to libopus. Handles edge cases where chunks have
        # slightly mismatched codec params after MediaRecorder hiccups.
        cmd_reencode = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(listing),
            "-c:a", "libopus",
            "-b:a", "32k",
            str(out_path),
        ]
        try:
            subprocess.run(cmd_reencode, check=True, capture_output=True, timeout=300)
        except subprocess.CalledProcessError as exc2:
            stderr2 = exc2.stderr.decode("utf-8", errors="ignore") if exc2.stderr else ""
            raise _PermanentSTTError(f"ffmpeg merge failed: {stderr2[:400]}") from exc2


def _transcribe_file_gemini(
    path: pathlib.Path,
    language: str | None = "uz",
    mime_type: str = "audio/webm",
) -> str:
    """Transcribe a full audio file via Gemini.

    Uses the inline-bytes path when under GEMINI_INLINE_AUDIO_MAX_BYTES, falls
    back to the Files API otherwise (long meetings produce files >20 MB).

    Retries on 429/5xx with exponential backoff.
    """
    from google.genai import types as gtypes  # type: ignore[import]
    from app.shared.core.config import settings

    model_name = os.environ.get("GEMINI_STT_MODEL", "gemini-2.0-flash")
    client = _get_gemini_client()

    lang_hint = f" The audio is in {language} language." if language else ""
    prompt = (
        "Transcribe the following meeting audio verbatim."
        + lang_hint
        + " Preserve speaker turns as separate paragraphs when audible."
        " Output only the transcript text, no commentary, no timestamps."
    )

    size = path.stat().st_size
    use_files_api = size > settings.GEMINI_INLINE_AUDIO_MAX_BYTES
    logger.info(
        "Gemini full-file STT: path=%s size=%d use_files_api=%s mime=%s",
        path, size, use_files_api, mime_type,
    )

    if use_files_api:
        # Upload via Files API. The SDK polls until the file is ACTIVE.
        uploaded = client.files.upload(
            file=str(path),
            config=gtypes.UploadFileConfig(mime_type=mime_type),
        )
        # Wait for processing if needed.
        deadline = time.time() + 120
        while getattr(uploaded, "state", None) and str(uploaded.state).endswith("PROCESSING"):
            if time.time() > deadline:
                raise _TransientSTTError("Gemini Files API upload still PROCESSING after 120s")
            time.sleep(2)
            uploaded = client.files.get(name=uploaded.name)
        contents: list = [uploaded, prompt]
    else:
        data = path.read_bytes()
        audio_part = gtypes.Part.from_bytes(data=data, mime_type=mime_type)
        contents = [audio_part, prompt]

    max_retries = 4
    delay = 2.0
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
            )
            text = (response.text or "").strip()

            if hasattr(response, "usage_metadata") and response.usage_metadata:
                um = response.usage_metadata
                logger.info(
                    "Gemini full-file STT usage: prompt=%s output=%s total=%s",
                    getattr(um, "prompt_token_count", "?"),
                    getattr(um, "candidates_token_count", "?"),
                    getattr(um, "total_token_count", "?"),
                )
            return text
        except Exception as exc:
            exc_str = str(exc)
            is_rate_limit = "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str
            is_server_err = any(c in exc_str for c in ("500", "503", "502"))
            is_retryable = is_rate_limit or is_server_err
            if attempt < max_retries and is_retryable:
                logger.warning(
                    "Gemini full-file STT attempt %d/%d failed (%s), retrying in %.1fs",
                    attempt + 1, max_retries, exc_str[:160], delay,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            if is_retryable:
                raise _TransientSTTError(str(exc)) from exc
            raise _PermanentSTTError(str(exc)) from exc


# ---------------------------------------------------------------------------
# MinIO fetch
# ---------------------------------------------------------------------------

def _fetch_chunk_bytes(minio_key: str) -> bytes:
    """Download audio chunk bytes from MinIO."""
    from app.domains.audio.storage import _audio_client, AUDIO_BUCKET
    client = _audio_client()
    response = client.get_object(AUDIO_BUCKET, minio_key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


# ---------------------------------------------------------------------------
# Async core — chunk transcription
# ---------------------------------------------------------------------------

async def _publish_to_dlq(original_payload: dict, error: str) -> None:
    """Publish a failed chunk message to the dead-letter queue."""
    from app.shared.kafka.producer import get_producer, Topics

    dlq_payload = dict(original_payload)
    dlq_payload["__error"] = error
    dlq_payload["__ts"] = time.time()
    session_id = original_payload.get("session_id", "")
    chunk_id = original_payload.get("chunk_id", "unknown")
    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_RAW_CHUNKS_DLQ,
            value=dlq_payload,
            key=session_id,
        )
        logger.warning(
            "Chunk routed to DLQ: session=%s chunk=%s error=%s",
            session_id, chunk_id, error[:200],
        )
    except Exception as dlq_exc:
        logger.error(
            "DLQ publish failed session=%s chunk=%s: %s — original error: %s",
            session_id, chunk_id, dlq_exc, error[:200],
        )


async def _handle_chunk_message(msg_value: dict) -> str:
    """Process one audio.raw.chunks Kafka message.

    Returns:
        "ok"        — message handled successfully; caller should commit offset.
        "dlq"       — permanent failure, routed to DLQ; caller should commit offset.

    Raises:
        _TransientSTTError  — transient failure; caller must NOT commit offset.
        Any other exception — unexpected error; caller must NOT commit offset.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings
    from app.domains.audio.models import AudioTranscript, AudioChunk, AudioChunkStatus
    from sqlalchemy import select

    # Short-circuit when partials are disabled — chunks still get persisted by
    # the API ingest path; we just skip the STT call. Session-end full-file
    # STT will produce the canonical transcript.
    if not settings.STT_PARTIALS_ENABLED:
        logger.debug(
            "STT_PARTIALS_ENABLED=false — skipping chunk session=%s seq=%s",
            msg_value.get("session_id"), msg_value.get("sequence"),
        )
        return "ok"

    # --- Validate required fields (permanent failure on malformed payload) ---
    missing = [f for f in ("session_id", "chunk_id", "sequence", "minio_key") if f not in msg_value]
    if missing:
        err = f"Malformed payload — missing fields: {missing}"
        logger.error("STT chunk: %s payload=%r", err, msg_value)
        await _publish_to_dlq(msg_value, err)
        return "dlq"

    session_id: str = msg_value["session_id"]
    chunk_id: str = msg_value["chunk_id"]
    sequence: int = msg_value["sequence"]
    minio_key: str = msg_value["minio_key"]
    user_id: str = msg_value.get("user_id", "")

    provider = os.environ.get("STT_PROVIDER", "gemini")
    logger.info(
        "STT chunk: session=%s chunk=%s seq=%d key=%s provider=%s",
        session_id, chunk_id, sequence, minio_key, provider,
    )

    # 1. Fetch audio from MinIO
    try:
        audio_bytes = _fetch_chunk_bytes(minio_key)
    except Exception as exc:
        exc_str = str(exc)
        # MinIO "NoSuchKey" or HTTP 404 on the object → permanent failure
        is_not_found = any(
            kw in exc_str for kw in ("NoSuchKey", "NoSuchObject", "404", "does not exist")
        )
        if is_not_found:
            logger.error("MinIO key not found key=%s: %s → DLQ", minio_key, exc)
            await _publish_to_dlq(msg_value, f"MinIO 404: {exc_str}")
            return "dlq"
        # Other MinIO errors (network, permissions) → transient
        logger.error("MinIO fetch transient error key=%s: %s → no commit", minio_key, exc)
        raise _TransientSTTError(f"MinIO transient: {exc_str}") from exc

    # 2. Transcribe
    stt_language: str | None = os.environ.get("STT_LANGUAGE") or os.environ.get("WHISPER_LANGUAGE") or None
    try:
        text, seg_start, seg_end, word_ts = _transcribe_bytes(audio_bytes, language=stt_language)
    except _PermanentSTTError as exc:
        logger.error(
            "Transcription permanent failure session=%s chunk=%s: %s → DLQ",
            session_id, chunk_id, exc,
        )
        await _publish_to_dlq(msg_value, str(exc))
        return "dlq"
    except _TransientSTTError:
        # Re-raise so consumer skips commit
        raise
    except Exception as exc:
        # Unexpected error from whisper or unclassified → treat as transient
        logger.error(
            "Transcription unexpected error session=%s chunk=%s: %s → no commit",
            session_id, chunk_id, exc,
        )
        raise _TransientSTTError(str(exc)) from exc

    if not text:
        logger.debug("Empty transcript for chunk=%s — skipping (commit ok)", chunk_id)
        return "ok"

    logger.info(
        "Transcribed chunk=%s seq=%d text_len=%d preview=%r words=%s",
        chunk_id, sequence, len(text), text[:80],
        len(word_ts) if word_ts else 0,
    )

    # 3. Persist partial transcript
    import uuid as uuid_mod
    async with AsyncSessionLocal() as db:
        transcript = AudioTranscript(
            session_id=uuid_mod.UUID(session_id),
            text=text,
            is_final=False,
            chunk_sequence=sequence,
            start_time=seg_start,
            end_time=seg_end,
            word_timestamps=word_ts,
        )
        db.add(transcript)
        await db.commit()
        await db.refresh(transcript)
        transcript_id = str(transcript.id)

    # 4. Publish partial to Kafka
    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_TRANSCRIPTS_PARTIAL,
            value={
                "session_id": session_id,
                "chunk_id": chunk_id,
                "transcript_id": transcript_id,
                "sequence": sequence,
                "text": text,
                "user_id": user_id,
                "start_time": seg_start,
                "end_time": seg_end,
            },
            key=session_id,
        )
    except Exception as exc:
        logger.error(
            "Kafka partial publish failed session=%s chunk=%s: %s",
            session_id, chunk_id, exc,
        )
        # Kafka publish failure is transient — don't commit so message redelivers
        raise _TransientSTTError(f"Kafka partial publish: {exc}") from exc

    return "ok"


async def _consume_chunks_loop() -> None:
    """Blocking Kafka consumer loop for audio.raw.chunks.

    Manual commit policy: offset is committed only after _handle_chunk_message
    returns "ok" or "dlq" (both represent resolved outcomes).  On transient
    failure (_TransientSTTError) or any unexpected exception, offset is NOT
    committed — Kafka will redeliver the message on the next poll.
    """
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "audio.raw.chunks",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="stt-chunk-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    logger.info("STT chunk consumer started — listening on audio.raw.chunks (manual commit)")
    try:
        async for msg in consumer:
            try:
                result = await _handle_chunk_message(msg.value)
                # "ok" or "dlq" → both are resolved outcomes, commit offset
                await consumer.commit()
            except _TransientSTTError as exc:
                logger.warning(
                    "Transient STT error — offset NOT committed, Kafka will redeliver: %s", exc
                )
            except Exception as exc:
                logger.exception(
                    "Unhandled error in chunk handler — offset NOT committed: %s", exc
                )
    finally:
        await consumer.stop()
        logger.info("STT chunk consumer stopped")


# ---------------------------------------------------------------------------
# Async core — session finalisation
# ---------------------------------------------------------------------------

def _finalise_via_full_file(session_id: str) -> tuple[str, int, int]:
    """Download every chunk, merge with ffmpeg, transcribe whole file via Gemini.

    Returns (text, chunk_count, merged_bytes).

    Raises:
        _PermanentSTTError — no chunks in MinIO, ffmpeg failed, Gemini 4xx (non-429).
        _TransientSTTError — Gemini 429/5xx/network.
    """
    from app.domains.audio import storage as audio_storage
    from app.shared.core.config import settings

    stt_language: str | None = (
        os.environ.get("STT_LANGUAGE")
        or os.environ.get("WHISPER_LANGUAGE")
        or settings.STT_LANGUAGE
        or None
    )

    with tempfile.TemporaryDirectory(prefix=f"sttmerge-{session_id}-") as workdir:
        wd = pathlib.Path(workdir)
        parts = audio_storage.download_session_chunks(session_id, wd / "parts")
        if not parts:
            raise _PermanentSTTError(f"no chunks in MinIO for session={session_id}")

        merged = wd / "session.webm"
        _merge_chunks_with_ffmpeg(parts, merged)
        size = merged.stat().st_size
        logger.info(
            "Merged %d chunks → %s (%d bytes) for session=%s",
            len(parts), merged, size, session_id,
        )

        text = _transcribe_file_gemini(
            merged, language=stt_language, mime_type="audio/webm"
        )
        return text, len(parts), size


async def _handle_session_end(msg_value: dict) -> None:
    """Finalise a recording session.

    Default path (STT_FULL_FILE_AT_END=true): merge every chunk into one
    audio file via ffmpeg and submit it to Gemini in a single call. The
    returned transcript is persisted as the final AudioTranscript.

    Legacy path (STT_FULL_FILE_AT_END=false): concatenate the per-chunk
    partial transcripts that the chunk consumer produced.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings
    from app.domains.audio.models import (
        AudioTranscript,
        AudioSession,
        AudioSessionStatus,
    )
    from sqlalchemy import select
    import uuid as uuid_mod

    session_id: str = msg_value["session_id"]
    user_id: str = msg_value.get("user_id", "")

    full_file_mode = settings.STT_FULL_FILE_AT_END
    logger.info(
        "STT finalise: session=%s mode=%s",
        session_id, "full_file" if full_file_mode else "merge_partials",
    )

    final_text: str = ""
    partial_count: int = 0
    merged_bytes: int = 0

    if full_file_mode:
        try:
            final_text, partial_count, merged_bytes = await asyncio.to_thread(
                _finalise_via_full_file, session_id
            )
        except _PermanentSTTError as exc:
            logger.error(
                "Full-file STT permanent failure session=%s: %s — marking session ERROR",
                session_id, exc,
            )
            async with AsyncSessionLocal() as db:
                session_result = await db.execute(
                    select(AudioSession).where(
                        AudioSession.id == uuid_mod.UUID(session_id)
                    )
                )
                session = session_result.scalar_one_or_none()
                if session:
                    session.status = AudioSessionStatus.ERROR
                    await db.commit()
            return
        # _TransientSTTError bubbles → consumer skips commit → Kafka redelivers.
    else:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(AudioTranscript)
                .where(
                    AudioTranscript.session_id == uuid_mod.UUID(session_id),
                    AudioTranscript.is_final == False,  # noqa: E712
                )
                .order_by(AudioTranscript.chunk_sequence.asc().nullslast(),
                          AudioTranscript.created_at.asc())
            )
            partials = result.scalars().all()
            partial_count = len(partials)
            final_text = " ".join(p.text.strip() for p in partials if p.text).strip()

            if not partials:
                # Legacy parity: no partials → mark DONE only, no empty publish.
                logger.warning("No partial transcripts for session=%s", session_id)
                session_result = await db.execute(
                    select(AudioSession).where(
                        AudioSession.id == uuid_mod.UUID(session_id)
                    )
                )
                session = session_result.scalar_one_or_none()
                if session:
                    session.status = AudioSessionStatus.DONE
                    await db.commit()
                return

    if not final_text:
        logger.warning(
            "Empty final transcript for session=%s (partials=%d bytes=%d)",
            session_id, partial_count, merged_bytes,
        )

    async with AsyncSessionLocal() as db:
        final_transcript = AudioTranscript(
            session_id=uuid_mod.UUID(session_id),
            text=final_text,
            is_final=True,
        )
        db.add(final_transcript)

        session_result = await db.execute(
            select(AudioSession).where(
                AudioSession.id == uuid_mod.UUID(session_id)
            )
        )
        session = session_result.scalar_one_or_none()
        if session:
            session.status = AudioSessionStatus.DONE

        await db.commit()
        await db.refresh(final_transcript)
        final_id = str(final_transcript.id)

    logger.info(
        "Final transcript stored session=%s transcript=%s text_len=%d partials=%d merged_bytes=%d",
        session_id, final_id, len(final_text), partial_count, merged_bytes,
    )

    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_TRANSCRIPTS_FINAL,
            value={
                "session_id": session_id,
                "transcript_id": final_id,
                "text": final_text,
                "partial_count": partial_count,
                "user_id": user_id,
            },
            key=session_id,
        )
        logger.info(
            "Final transcript published session=%s transcript=%s", session_id, final_id
        )
    except Exception as exc:
        logger.error(
            "Kafka final publish failed session=%s: %s", session_id, exc
        )


async def _consume_sessions_loop() -> None:
    """Blocking Kafka consumer loop for ai.analysis.requests (session end signal).

    Manual commit policy for parity with _consume_chunks_loop: offset is
    committed only after _handle_session_end completes without exception.
    On any exception, offset is NOT committed — Kafka redelivers the message.
    """
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "ai.analysis.requests",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="stt-session-finalizer",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    logger.info("STT session consumer started — listening on ai.analysis.requests (manual commit)")
    try:
        async for msg in consumer:
            try:
                await _handle_session_end(msg.value)
                await consumer.commit()
            except Exception as exc:
                logger.exception(
                    "Unhandled error in session handler — offset NOT committed: %s", exc
                )
    finally:
        await consumer.stop()
        logger.info("STT session consumer stopped")


# ---------------------------------------------------------------------------
# Celery task entrypoints
# ---------------------------------------------------------------------------

@shared_task(
    name="app.celery.tasks.stt_worker.transcribe_chunk_consumer",
    bind=True,
    max_retries=0,
    acks_late=False,
)
def transcribe_chunk_consumer(self):
    """Long-running Celery task: Kafka consumer for audio.raw.chunks → STT."""
    logger.info("Starting STT chunk consumer task (provider=%s)",
                os.environ.get("STT_PROVIDER", "gemini"))
    _run(_consume_chunks_loop())


@shared_task(
    name="app.celery.tasks.stt_worker.finalize_session_consumer",
    bind=True,
    max_retries=0,
    acks_late=False,
)
def finalize_session_consumer(self):
    """Long-running Celery task: Kafka consumer for ai.analysis.requests → merge + final."""
    logger.info("Starting STT session finaliser task")
    _run(_consume_sessions_loop())
