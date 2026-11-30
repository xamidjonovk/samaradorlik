"""STT Celery worker — OpenAI (primary) / faster-whisper (fallback) pipeline.

Provider selection
------------------
Set ``STT_PROVIDER=openai`` (default) to use OpenAI transcription for Uzbek.
Set ``STT_PROVIDER=whisper`` to revert to the original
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
- OpenAI audio is sent to the Transcriptions API with retry on 429/5xx.

Offset commit policy (manual commit — enable_auto_commit=False)
---------------------------------------------------------------
Offsets are committed ONLY after a message is fully handled (DB persisted +
Kafka partial published, or routed to DLQ).  On any unhandled exception or
transient failure (429, 5xx, network), the offset is NOT committed so Kafka
redelivers the message.

Failure classification for audio.raw.chunks:
  Permanent (→ DLQ + commit):
    - MinIO key not found (NoSuchKey / 404)
    - OpenAI 4xx response that is not 429
    - Empty / malformed payload (missing required fields)
  Transient (→ raise, no commit, let Kafka redeliver):
    - OpenAI 429 / 5xx / network error
    - Any unexpected exception in the handler

DLQ topic: audio.raw.chunks.dlq
  Payload: original message value + {"__error": str, "__ts": epoch}
"""
from __future__ import annotations

import asyncio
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

    Examples: OpenAI 429, 5xx, network timeout.
    """


class _PermanentSTTError(Exception):
    """Permanent failure — route to DLQ and commit offset.

    Examples: MinIO key not found, OpenAI 4xx (non-429), malformed payload.
    """


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


# ---------------------------------------------------------------------------
# Provider: OpenAI
# ---------------------------------------------------------------------------

def _transcribe_bytes_openai(
    data: bytes,
    language: str | None = "uz",
    mime_type: str = "audio/webm",
) -> tuple[str, None, None, None]:
    """Transcribe audio bytes with OpenAI and preserve the legacy tuple API."""
    from app.shared.openai_client import OpenAIAPIError, transcribe_audio

    prompt = (
        f"Audio language hint: {language}. Transcribe verbatim."
        if language
        else "Transcribe verbatim."
    )
    delay = 2.0
    for attempt in range(5):
        try:
            response = transcribe_audio(
                data,
                filename="chunk.webm",
                mime_type=mime_type,
                prompt=prompt,
            )
            return str(response.get("text") or "").strip(), None, None, None
        except OpenAIAPIError as exc:
            if exc.retryable and attempt < 4:
                logger.warning(
                    "OpenAI STT attempt %d/5 failed; retrying in %.1fs: %s",
                    attempt + 1, delay, exc,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            error_type = _TransientSTTError if exc.retryable else _PermanentSTTError
            raise error_type(str(exc)) from exc

    raise _TransientSTTError("OpenAI STT retries exhausted")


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
    """Dispatch to OpenAI or whisper based on STT_PROVIDER."""
    provider = os.environ.get("STT_PROVIDER", "openai").lower()
    if provider == "whisper":
        return _transcribe_bytes_whisper(data, language=language)
    if provider == "gemini":
        logger.warning("STT_PROVIDER=gemini is deprecated; routing to OpenAI")
    return _transcribe_bytes_openai(data, language=language)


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


def _transcribe_file_openai(
    path: pathlib.Path,
    language: str | None = "uz",
    mime_type: str = "audio/webm",
) -> str:
    """Transcribe a complete merged file with OpenAI."""
    from app.shared.openai_client import OpenAIAPIError, transcribe_audio

    prompt = (
        f"Audio language hint: {language}. Transcribe verbatim."
        if language
        else "Transcribe verbatim."
    )
    delay = 2.0
    for attempt in range(5):
        try:
            response = transcribe_audio(
                path.read_bytes(),
                filename=path.name,
                mime_type=mime_type,
                prompt=prompt,
            )
            return str(response.get("text") or "").strip()
        except OpenAIAPIError as exc:
            if exc.retryable and attempt < 4:
                logger.warning(
                    "OpenAI full-file STT attempt %d/5 failed; retrying in %.1fs: %s",
                    attempt + 1, delay, exc,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            error_type = _TransientSTTError if exc.retryable else _PermanentSTTError
            raise error_type(str(exc)) from exc

    raise _TransientSTTError("OpenAI full-file STT retries exhausted")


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
# NOTE (projects-2t3l): _handle_chunk_message, _consume_chunks_loop, and
# _publish_to_dlq have been removed as part of the batch STT migration.
# The per-chunk live-transcript path is fully replaced by the finalize-worker.
# The session finalisation path below is kept for BATCH_STT_ENABLED=false.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Async core — session finalisation (legacy path: BATCH_STT_ENABLED=false)
# ---------------------------------------------------------------------------

def _finalise_via_full_file(session_id: str) -> tuple[str, int, int]:
    """Download every chunk, merge with ffmpeg, and transcribe with OpenAI.

    Returns (text, chunk_count, merged_bytes).

    Raises:
        _PermanentSTTError — no chunks, ffmpeg failure, or OpenAI 4xx.
        _TransientSTTError — OpenAI 429/5xx/network.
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

        text = _transcribe_file_openai(
            merged, language=stt_language, mime_type="audio/webm"
        )
        return text, len(parts), size


async def _handle_session_end(msg_value: dict) -> None:
    """Finalise a recording session.

    Default path (STT_FULL_FILE_AT_END=true): merge every chunk into one
    audio file via ffmpeg and submit it to OpenAI in a single call. The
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
        # Legacy merge_partials path (STT_FULL_FILE_AT_END=false).
        # chunk_sequence / is_final columns dropped (projects-ma43);
        # query by creation order instead.
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(AudioTranscript)
                .where(AudioTranscript.session_id == uuid_mod.UUID(session_id))
                .order_by(AudioTranscript.created_at.asc())
            )
            partials = result.scalars().all()
            partial_count = len(partials)
            final_text = " ".join(p.text.strip() for p in partials if p.text).strip()

            if not partials:
                # Legacy parity: no rows → mark DONE only, no empty publish.
                logger.warning("No transcript rows for session=%s", session_id)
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
    name="app.celery.tasks.stt_worker.finalize_session_consumer",
    bind=True,
    max_retries=0,
    acks_late=False,
)
def finalize_session_consumer(self):
    """Long-running Celery task: Kafka consumer for ai.analysis.requests → merge + final."""
    logger.info("Starting STT session finaliser task")
    _run(_consume_sessions_loop())
