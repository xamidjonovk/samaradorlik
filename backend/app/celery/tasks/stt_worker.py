"""STT Celery worker — faster-whisper transcription pipeline.

Consumption model
-----------------
Two Celery tasks, each acting as a Kafka consumer loop:

  transcribe_chunk_consumer()
    Consumes audio.raw.chunks
    For each message:
      1. Fetch raw audio bytes from MinIO (minio_key)
      2. Write to a temp file (faster-whisper needs a path or file-like object)
      3. Run faster-whisper transcription
      4. Persist AudioTranscript(is_final=False) to DB
      5. Publish to audio.transcripts.partial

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
- faster-whisper is CPU-friendly; no GPU required for the base/small model.
- Both consumers run with celery -A app.celery.app worker --queues stt
  so they do not compete with the main Celery workers for Redis connections.
- Consumer loops are intentionally blocking (Kafka poll inside an async loop
  wrapped by asyncio.run) — Celery tasks that never return are fine because
  we run them in dedicated workers with concurrency=1.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import tempfile
from typing import Any

from celery import shared_task

logger = logging.getLogger(__name__)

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


def _get_whisper_model():
    """Return a cached faster-whisper model.  Loaded once per worker process."""
    import os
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


def _transcribe_bytes(
    data: bytes, language: str | None = None
) -> tuple[str, float | None, float | None, list[dict] | None]:
    """Run faster-whisper on raw audio bytes.

    Returns (text, start_time, end_time, word_timestamps).
    word_timestamps is a list of {word, start, end} dicts when available,
    or None if word_timestamps is disabled.
    start_time / end_time are the segment boundaries in seconds from the
    beginning of this chunk (not the session).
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

        # Collect word-level timestamps from all segments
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
# Async core — chunk transcription
# ---------------------------------------------------------------------------

async def _handle_chunk_message(msg_value: dict) -> None:
    """Process one audio.raw.chunks Kafka message."""
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import get_producer, Topics
    from app.domains.audio.models import AudioTranscript, AudioChunk, AudioChunkStatus
    from sqlalchemy import select

    session_id: str = msg_value["session_id"]
    chunk_id: str = msg_value["chunk_id"]
    sequence: int = msg_value["sequence"]
    minio_key: str = msg_value["minio_key"]
    user_id: str = msg_value.get("user_id", "")

    logger.info(
        "STT chunk: session=%s chunk=%s seq=%d key=%s",
        session_id, chunk_id, sequence, minio_key,
    )

    # 1. Fetch audio from MinIO
    try:
        audio_bytes = _fetch_chunk_bytes(minio_key)
    except Exception as exc:
        logger.error("MinIO fetch failed key=%s: %s", minio_key, exc)
        return

    # 2. Transcribe — with word timestamps
    # Read language from env each call so it can be changed without restart.
    # Default "uz" (Uzbek) — prevents whisper auto-detect defaulting to
    # Russian or Turkish which it commonly does for Uzbek speech.
    stt_language: str | None = os.environ.get("WHISPER_LANGUAGE") or None
    try:
        text, seg_start, seg_end, word_ts = _transcribe_bytes(audio_bytes, language=stt_language)
    except Exception as exc:
        logger.error(
            "Transcription failed session=%s chunk=%s: %s", session_id, chunk_id, exc
        )
        return

    if not text:
        logger.debug("Empty transcript for chunk=%s — skipping", chunk_id)
        return

    logger.info(
        "Transcribed chunk=%s seq=%d text_len=%d preview=%r words=%s",
        chunk_id, sequence, len(text), text[:80],
        len(word_ts) if word_ts else 0,
    )

    # 3. Persist partial transcript with timing metadata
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
        # Not fatal — partial transcript already in DB


async def _consume_chunks_loop() -> None:
    """Blocking Kafka consumer loop for audio.raw.chunks."""
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "audio.raw.chunks",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="stt-chunk-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    logger.info("STT chunk consumer started — listening on audio.raw.chunks")
    try:
        async for msg in consumer:
            try:
                await _handle_chunk_message(msg.value)
            except Exception as exc:
                logger.exception("Unhandled error in chunk handler: %s", exc)
    finally:
        await consumer.stop()
        logger.info("STT chunk consumer stopped")


# ---------------------------------------------------------------------------
# Async core — session finalisation
# ---------------------------------------------------------------------------

async def _handle_session_end(msg_value: dict) -> None:
    """Merge all partial transcripts for a session and publish final transcript."""
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import get_producer, Topics
    from app.domains.audio.models import (
        AudioTranscript,
        AudioSession,
        AudioSessionStatus,
    )
    from sqlalchemy import select
    import uuid as uuid_mod

    session_id: str = msg_value["session_id"]
    user_id: str = msg_value.get("user_id", "")

    logger.info("STT finalise: session=%s", session_id)

    async with AsyncSessionLocal() as db:
        # Load all partial transcripts ordered by creation time
        result = await db.execute(
            select(AudioTranscript)
            .where(
                AudioTranscript.session_id == uuid_mod.UUID(session_id),
                AudioTranscript.is_final == False,  # noqa: E712
            )
            .order_by(AudioTranscript.created_at)
        )
        partials = result.scalars().all()

        if not partials:
            logger.warning(
                "No partial transcripts found for session=%s", session_id
            )
            # Still mark session DONE
            await db.execute(
                select(AudioSession).where(
                    AudioSession.id == uuid_mod.UUID(session_id)
                )
            )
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

        merged_text = " ".join(p.text.strip() for p in partials if p.text).strip()
        logger.info(
            "Merging %d partials into final transcript session=%s text_len=%d",
            len(partials), session_id, len(merged_text),
        )

        # Persist final transcript
        final_transcript = AudioTranscript(
            session_id=uuid_mod.UUID(session_id),
            text=merged_text,
            is_final=True,
        )
        db.add(final_transcript)

        # Mark session as DONE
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

    # Publish final to Kafka
    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_TRANSCRIPTS_FINAL,
            value={
                "session_id": session_id,
                "transcript_id": final_id,
                "text": merged_text,
                "partial_count": len(partials),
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
    """Blocking Kafka consumer loop for ai.analysis.requests (session end signal)."""
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "ai.analysis.requests",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="stt-session-finalizer",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    logger.info("STT session consumer started — listening on ai.analysis.requests")
    try:
        async for msg in consumer:
            try:
                await _handle_session_end(msg.value)
            except Exception as exc:
                logger.exception("Unhandled error in session handler: %s", exc)
    finally:
        await consumer.stop()
        logger.info("STT session consumer stopped")


# ---------------------------------------------------------------------------
# Celery task entrypoints
# ---------------------------------------------------------------------------

@shared_task(
    name="app.celery.tasks.stt_worker.transcribe_chunk_consumer",
    bind=True,
    max_retries=0,        # Long-running loop — never auto-retry
    acks_late=False,
)
def transcribe_chunk_consumer(self):
    """Long-running Celery task: Kafka consumer for audio.raw.chunks → faster-whisper."""
    logger.info("Starting STT chunk consumer task")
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
