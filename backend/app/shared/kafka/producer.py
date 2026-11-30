import json
import logging
from typing import Any
from aiokafka import AIOKafkaProducer

from app.shared.core.config import settings

logger = logging.getLogger(__name__)

_producer: AIOKafkaProducer | None = None


async def get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        await _producer.start()
    return _producer


async def stop_producer():
    global _producer
    if _producer:
        await _producer.stop()
        _producer = None


async def publish(topic: str, value: dict[str, Any], key: str | None = None):
    try:
        producer = await get_producer()
        await producer.send_and_wait(topic, value=value, key=key)
    except Exception as e:
        logger.error(f"Kafka publish failed topic={topic}: {e}")
        # Don't raise — Kafka failure must not break API responses


# Topic constants
class Topics:
    TASK_CREATED = "task.created"
    TASK_STATUS_CHANGED = "task.status_changed"
    TASK_DEADLINE_APPROACHING = "task.deadline.approaching"
    TASK_OVERDUE = "task.overdue"
    TASK_CANCELLED = "task.cancelled"
    TASK_RESPONSE_CREATED = "task.response_created"
    TASK_COMMENT_CREATED = "task.comment_created"
    TASK_COMMENT_UPDATED = "task.comment_updated"
    TASK_COMMENT_DELETED = "task.comment_deleted"
    BLOCKER_CREATED = "blocker.created"
    BLOCKER_RESOLVED = "blocker.resolved"
    NOTIFICATION_DISPATCH = "notification.dispatch"
    REPORT_GENERATE = "report.generate"
    SCORE_UPDATE = "score.update"

    # Audio pipeline topics
    AUDIO_RAW_CHUNKS = "audio.raw.chunks"
    AUDIO_RAW_CHUNKS_DLQ = "audio.raw.chunks.dlq"
    AUDIO_TRANSCRIPTION_JOBS = "audio.transcription.jobs"
    AUDIO_TRANSCRIPTS_PARTIAL = "audio.transcripts.partial"
    AUDIO_TRANSCRIPTS_FINAL = "audio.transcripts.final"
    AI_ANALYSIS_REQUESTS = "ai.analysis.requests"
    AI_TASK_COMMANDS = "ai.task.commands"
    AI_COUNCIL_COMMANDS = "ai.council.commands"
    # Gemini batch flow (projects-lvbo)
    AUDIO_SESSION_FINALIZE = "audio.session.finalize"


# Convenience helpers

async def publish_task_created(task_id: str, creator_id: str, dept_id: str | None, assignee_ids: list[str]):
    await publish(Topics.TASK_CREATED, {
        "task_id": task_id,
        "creator_id": creator_id,
        "dept_id": dept_id,
        "assignee_ids": assignee_ids,
    }, key=task_id)


async def publish_task_status_changed(task_id: str, old_status: str, new_status: str, changed_by: str, dept_id: str | None):
    await publish(Topics.TASK_STATUS_CHANGED, {
        "task_id": task_id,
        "old_status": old_status,
        "new_status": new_status,
        "changed_by": changed_by,
        "dept_id": dept_id,
    }, key=task_id)


async def publish_blocker_created(blocker_id: str, task_id: str, reporter_id: str, dept_id: str | None):
    await publish(Topics.BLOCKER_CREATED, {
        "blocker_id": blocker_id,
        "task_id": task_id,
        "reporter_id": reporter_id,
        "dept_id": dept_id,
    }, key=task_id)


async def publish_blocker_resolved(blocker_id: str, task_id: str, resolver_id: str):
    await publish(Topics.BLOCKER_RESOLVED, {
        "blocker_id": blocker_id,
        "task_id": task_id,
        "resolver_id": resolver_id,
    }, key=task_id)


async def publish_notification(user_id: str, notif_type: str, title: str, body: str, data: dict, channels: list[str]):
    await publish(Topics.NOTIFICATION_DISPATCH, {
        "user_id": user_id,
        "type": notif_type,
        "title": title,
        "body": body,
        "data": data,
        "channels": channels,
    }, key=user_id)


async def publish_score_update(user_id: str, task_id: str, delta: int, reason: str):
    await publish(Topics.SCORE_UPDATE, {
        "user_id": user_id,
        "task_id": task_id,
        "delta": delta,
        "reason": reason,
    }, key=user_id)
