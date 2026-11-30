"""Finalize-worker Kafka consumer — audio.session.finalize → Gemini batch STT.

Projects: projects-2per

Consumes audio.session.finalize messages produced by:
  - PATCH /audio/sessions/{id}/end  (manual stop, BATCH_STT_ENABLED=true)
  - WS heartbeat grace timer expiry  (projects-xqyx)

For each message:
  1. Download all chunks for session (MinIO)
  2. ffmpeg concat + re-encode opus 16kbps mono
  3. gemini_client.transcribe_meeting → diarized utterances
  4. UPSERT audio_transcripts row with utterances JSONB
  5. Set audio_sessions.status = DONE (or ERROR on permanent failure)
  6. Publish to audio.transcripts.final

Offset commit policy (manual):
  - Exact partition offset committed after finalize_session() succeeds.
  - On _TransientSTTError the consumer seeks back to the failed offset.
  - Committed on _PermanentSTTError after session is marked ERROR (dlq-like).
"""
from __future__ import annotations

import asyncio
import json
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


def _message_partition(msg):
    from aiokafka.structs import TopicPartition

    return TopicPartition(msg.topic, msg.partition)


async def _commit_message(consumer, msg) -> None:
    """Commit only the successfully handled record's partition and offset."""
    from aiokafka.structs import OffsetAndMetadata

    await consumer.commit(
        {_message_partition(msg): OffsetAndMetadata(msg.offset + 1, "")}
    )


def _seek_message_for_retry(consumer, msg) -> None:
    consumer.seek(_message_partition(msg), msg.offset)


def _run(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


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
                await _commit_message(consumer, msg)
                logger.info("Finalize worker committed offset session=%s", session_id)

            except _PermanentSTTError as exc:
                # Session already marked ERROR by finalize_session; commit to avoid loop.
                logger.error(
                    "Permanent failure session=%s: %s — committing offset (session=ERROR)",
                    session_id, exc,
                )
                await _commit_message(consumer, msg)

            except _TransientSTTError as exc:
                logger.warning(
                    "Transient failure session=%s: %s — seeking current offset for retry",
                    session_id, exc,
                )
                _seek_message_for_retry(consumer, msg)
                await asyncio.sleep(
                    max(1.0, float(exc.retry_after_seconds or 2.0))
                )

            except Exception as exc:
                logger.exception(
                    "Unhandled error in finalize handler session=%s: %s — retrying current offset",
                    session_id, exc,
                )
                _seek_message_for_retry(consumer, msg)
                await asyncio.sleep(5)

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
