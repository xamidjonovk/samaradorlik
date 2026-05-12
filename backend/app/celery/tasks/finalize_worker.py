"""Finalize-worker Kafka consumer — audio.session.finalize → Gemini batch STT.

Projects: projects-2per

Consumes audio.session.finalize messages produced by:
  - PATCH /audio/sessions/{id}/end  (manual stop, GEMINI_BATCH_ENABLED=true)
  - WS heartbeat grace timer expiry  (projects-xqyx)

For each message:
  1. Download all chunks for session (MinIO)
  2. ffmpeg concat + re-encode opus 16kbps mono
  3. gemini_client.transcribe_meeting → diarized utterances
  4. UPSERT audio_transcripts row with utterances JSONB
  5. Set audio_sessions.status = DONE (or ERROR on permanent failure)
  6. Publish to audio.transcripts.final

Offset commit policy (manual):
  - Committed after finalize_session() returns without exception.
  - NOT committed on _TransientSTTError — Kafka redelivers.
  - Committed on _PermanentSTTError after session is marked ERROR (dlq-like).
"""
from __future__ import annotations

import asyncio
import json
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


def _run(coro):
    """Run a coroutine in a fresh event loop (Celery task context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def _consume_finalize_loop() -> None:
    """Blocking Kafka consumer loop for audio.session.finalize."""
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings
    from app.domains.audio.finalize import finalize_session, _PermanentSTTError, _TransientSTTError

    consumer = AIOKafkaConsumer(
        "audio.session.finalize",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="finalize-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    logger.info("Finalize worker consumer started — listening on audio.session.finalize")

    try:
        async for msg in consumer:
            payload = msg.value
            session_id = payload.get("session_id", "")
            user_id = payload.get("user_id", "")
            trigger = payload.get("trigger", "unknown")

            logger.info(
                "Finalize worker: session=%s trigger=%s", session_id, trigger
            )

            try:
                await finalize_session(session_id=session_id, user_id=user_id)
                await consumer.commit()
                logger.info("Finalize worker committed offset session=%s", session_id)

            except _PermanentSTTError as exc:
                # Session already marked ERROR by finalize_session; commit to avoid loop.
                logger.error(
                    "Permanent failure session=%s: %s — committing offset (session=ERROR)",
                    session_id, exc,
                )
                await consumer.commit()

            except _TransientSTTError as exc:
                logger.warning(
                    "Transient failure session=%s: %s — NOT committing, Kafka will redeliver",
                    session_id, exc,
                )
                # Do NOT commit — Kafka redelivers on next poll.

            except Exception as exc:
                logger.exception(
                    "Unhandled error in finalize handler session=%s: %s — NOT committing",
                    session_id, exc,
                )
                # Treat all unexpected exceptions as transient — no commit.

    finally:
        await consumer.stop()
        logger.info("Finalize worker consumer stopped")


@shared_task(
    name="app.celery.tasks.finalize_worker.run_finalize_consumer",
    bind=True,
    max_retries=0,
    acks_late=False,
)
def run_finalize_consumer(self):
    """Long-running Celery task: audio.session.finalize → Gemini batch STT."""
    logger.info("Starting finalize worker consumer")
    _run(_consume_finalize_loop())
