"""
Kafka consumer: calculates and applies penalty/bonus scores on task events.
Runs as background task in FastAPI lifespan.
"""
import json
import asyncio
import logging
from datetime import datetime, timezone

from aiokafka import AIOKafkaConsumer

from app.core.config import settings
from app.kafka.producer import Topics

logger = logging.getLogger(__name__)


async def run_score_consumer():
    consumer = AIOKafkaConsumer(
        Topics.TASK_STATUS_CHANGED,
        Topics.TASK_OVERDUE,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=f"{settings.KAFKA_CONSUMER_GROUP}-score",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
    )

    await consumer.start()
    logger.info("Score calc consumer started")

    try:
        async for msg in consumer:
            data = msg.value
            try:
                if msg.topic == Topics.TASK_STATUS_CHANGED:
                    await _handle_status_changed(data)
                elif msg.topic == Topics.TASK_OVERDUE:
                    await _handle_overdue(data)
            except Exception as e:
                logger.error(f"Score consumer error on {msg.topic}: {e}")

    except asyncio.CancelledError:
        logger.info("Score consumer stopping")
    finally:
        await consumer.stop()


async def _handle_status_changed(data: dict):
    """Award +10 when task transitions to DONE."""
    if data.get("new_status") != "done":
        return

    task_id = data.get("task_id")
    if not task_id:
        return

    from app.db.session import AsyncSessionLocal
    from app.models.task import Task, TaskAssignee, TaskStatus
    from app.models.user import User
    from app.models.score import ScoreHistory
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        # Get all assignees of the task
        result = await db.execute(
            select(TaskAssignee).where(TaskAssignee.task_id == task_id)
        )
        assignees = result.scalars().all()

        for assignee in assignees:
            await _apply_score(
                db=db,
                user_id=str(assignee.user_id),
                task_id=task_id,
                delta=settings.SCORE_ON_TIME,
                reason="O'z vaqtida bajarildi",
            )

        await db.commit()


async def _handle_overdue(data: dict):
    """Apply penalty based on how many days overdue."""
    task_id = data.get("task_id")
    overdue_minutes = data.get("overdue_minutes", 0)
    assignee_ids = data.get("assignee_ids", [])

    if not assignee_ids:
        return

    overdue_days = overdue_minutes / (60 * 24)

    if overdue_days <= 3:
        delta = settings.SCORE_LATE_1_3
        reason = "1–3 kun kechikdi"
    elif overdue_days <= 7:
        delta = settings.SCORE_LATE_3_7
        reason = "3–7 kun kechikdi"
    else:
        delta = settings.SCORE_LATE_7_PLUS
        reason = "7+ kun kechikdi"

    from app.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        for user_id in assignee_ids:
            await _apply_score(db=db, user_id=user_id, task_id=task_id, delta=delta, reason=reason)
        await db.commit()


async def _apply_score(db, user_id: str, task_id: str, delta: int, reason: str):
    from app.models.user import User
    from app.models.score import ScoreHistory
    from sqlalchemy import select

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        return

    user.score = max(0, user.score + delta)  # floor at 0

    db.add(ScoreHistory(
        user_id=user.id,
        task_id=task_id,
        delta=delta,
        reason=reason,
        score_after=user.score,
    ))
