"""Tasks bounded context — Kafka producers + consumers.

Producers: thin wrappers that publish task lifecycle events on the shared Kafka
client. Consumers: (a) score_calc — awards / deducts user score on task
COMPLETED and TASK_OVERDUE events; (b) dashboard fan-out — broadcasts task,
blocker, and score events to connected WebSocket dashboard clients via the
shared ws_client registry. Blocker topics are still consumed here pending a
future split into blockers/events.py.
"""
from __future__ import annotations

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer

from app.shared.core.config import settings
from app.shared.kafka.producer import Topics, publish
from app.shared.kafka.ws_client import (
    broadcast_to_dept,
    broadcast_to_task,
    broadcast_to_user,
)

logger = logging.getLogger(__name__)

# Score handler bitta xabarda bir nechta ijrochi uchun DB yozishi mumkin.
# Default 500 ta xabar ketma-ket ishlansa Kafka max_poll_interval dan oshib,
# consumer guruhdan chiqarilar va commitlar bekor bo'lar edi.
_SCORE_MAX_POLL_RECORDS = 10
_SCORE_MAX_POLL_INTERVAL_MS = 900_000


# ---- producers -------------------------------------------------------------


async def publish_task_created(
    task_id: str,
    creator_id: str,
    dept_id: str | None,
    assignee_ids: list[str],
):
    await publish(
        Topics.TASK_CREATED,
        {
            "task_id": task_id,
            "creator_id": creator_id,
            "dept_id": dept_id,
            "assignee_ids": assignee_ids,
        },
        key=task_id,
    )


async def publish_task_cancelled(
    task_id: str,
    cancelled_by: str,
    reason: str,
    dept_id: str | None,
    creator_id: str,
    assignee_ids: list[str],
):
    await publish(
        Topics.TASK_CANCELLED,
        {
            "task_id": task_id,
            "cancelled_by": cancelled_by,
            "reason": reason,
            "dept_id": dept_id,
            "creator_id": creator_id,
            "assignee_ids": assignee_ids,
        },
        key=task_id,
    )


async def publish_task_status_changed(
    task_id: str,
    old_status: str,
    new_status: str,
    changed_by: str,
    dept_id: str | None,
):
    await publish(
        Topics.TASK_STATUS_CHANGED,
        {
            "task_id": task_id,
            "old_status": old_status,
            "new_status": new_status,
            "changed_by": changed_by,
            "dept_id": dept_id,
        },
        key=task_id,
    )


async def publish_task_response_created(
    task_id: str,
    response_id: str,
    author_id: str,
    dept_id: str | None,
    root_task_id: str,
    root_creator_id: str,
):
    """projects-xldl: lifecycle event for executor work submission.

    `creator_id` is the ROOT-task creator so the dashboard fan-out routes the
    WS broadcast to whoever started the chain. Per-ancestor in-app/push
    delivery is handled by the notifier (one row per chain creator).
    """
    await publish(
        Topics.TASK_RESPONSE_CREATED,
        {
            "task_id": task_id,
            "response_id": response_id,
            "author_id": author_id,
            "dept_id": dept_id,
            "root_task_id": root_task_id,
            "creator_id": root_creator_id,
        },
        key=root_task_id,
    )


async def publish_task_comment_created(
    task_id: str,
    comment_id: str,
    author_id: str,
    dept_id: str | None,
    creator_id: str,
):
    """projects-2jnn.2: lifecycle event for free-form task comment.

    Per-recipient in-app/push delivery is handled by the notifier (one row
    per distinct participant). Kafka event drives the per-task WS channel
    fan-out in run_dashboard_consumer (projects-2jnn.3).
    """
    await publish(
        Topics.TASK_COMMENT_CREATED,
        {
            "task_id": task_id,
            "comment_id": comment_id,
            "author_id": author_id,
            "dept_id": dept_id,
            "creator_id": creator_id,
        },
        key=task_id,
    )


async def publish_task_comment_updated(
    task_id: str,
    comment_id: str,
    author_id: str,
):
    """projects-2jnn.3: edit event placeholder.

    TaskComment is append-only in v1 — no caller exists yet. Topic + helper
    reserved so when edit lands the WS channel already routes it.
    """
    await publish(
        Topics.TASK_COMMENT_UPDATED,
        {
            "task_id": task_id,
            "comment_id": comment_id,
            "author_id": author_id,
        },
        key=task_id,
    )


async def publish_task_comment_deleted(
    task_id: str,
    comment_id: str,
    deleted_by: str,
):
    """projects-2jnn.3: delete event placeholder. See note on _updated."""
    await publish(
        Topics.TASK_COMMENT_DELETED,
        {
            "task_id": task_id,
            "comment_id": comment_id,
            "deleted_by": deleted_by,
        },
        key=task_id,
    )


# ---- score_calc consumer ---------------------------------------------------


async def run_score_consumer():
    consumer = AIOKafkaConsumer(
        Topics.TASK_STATUS_CHANGED,
        Topics.TASK_OVERDUE,
        Topics.TASK_CANCELLED,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=f"{settings.KAFKA_CONSUMER_GROUP}-score",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
        max_poll_records=_SCORE_MAX_POLL_RECORDS,
        max_poll_interval_ms=_SCORE_MAX_POLL_INTERVAL_MS,
    )

    await consumer.start()
    logger.info(
        "Score calc consumer started (max_poll_records=%s, max_poll_interval_ms=%s)",
        _SCORE_MAX_POLL_RECORDS,
        _SCORE_MAX_POLL_INTERVAL_MS,
    )

    try:
        async for msg in consumer:
            data = msg.value
            try:
                if msg.topic == Topics.TASK_STATUS_CHANGED:
                    await _handle_status_changed(data)
                elif msg.topic == Topics.TASK_OVERDUE:
                    await _handle_overdue(data)
                elif msg.topic == Topics.TASK_CANCELLED:
                    await _handle_cancelled(data)
            except Exception as e:
                logger.error(f"Score consumer error on {msg.topic}: {e}")

    except asyncio.CancelledError:
        logger.info("Score consumer stopping")
    finally:
        await consumer.stop()


async def _handle_status_changed(data: dict):
    """Award +10 when task transitions to COMPLETED."""
    if data.get("new_status") != "completed":
        return

    task_id = data.get("task_id")
    if not task_id:
        return

    from sqlalchemy import select

    from app.domains.tasks.models import TaskAssignee
    from app.shared.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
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
    """Apply overdue penalty per TASK_FLOW.md §13.

    Neutral when a valid blocker (acknowledged/resolved with paused_minutes>0)
    covered the overdue window — no penalty applied. No penalty transfer on
    reassignment: only executors whose `assigned_at < deadline` are penalized,
    so a user added after the deadline doesn't inherit prior delay.
    """
    task_id = data.get("task_id")
    overdue_minutes = data.get("overdue_minutes", 0)
    if not task_id:
        return

    from sqlalchemy import select

    from app.domains.tasks.models import Task, TaskAssignee
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.task_flow import task_has_valid_paused_blocker

    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if not task or not task.deadline:
            return

        if await task_has_valid_paused_blocker(db, task_id):
            logger.info(f"Skip overdue penalty task={task_id} — valid blocker")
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

        result = await db.execute(
            select(TaskAssignee).where(
                TaskAssignee.task_id == task_id,
                TaskAssignee.assigned_at < task.deadline,
            )
        )
        assignees = result.scalars().all()
        for a in assignees:
            await _apply_score(
                db=db,
                user_id=str(a.user_id),
                task_id=task_id,
                delta=delta,
                reason=reason,
            )
        await db.commit()


async def _handle_cancelled(data: dict):
    """Apply cancellation delta per TASK_FLOW.md §13 (tracked: negative/neutral).

    Defaults to neutral (delta=0) — still writes a ScoreHistory row so the
    cancellation is auditable in scoring history.
    """
    task_id = data.get("task_id")
    assignee_ids = data.get("assignee_ids", [])
    if not task_id or not assignee_ids:
        return

    delta = settings.SCORE_CANCELLED
    reason = "Topshiriq bekor qilindi" if delta != 0 else "Topshiriq bekor qilindi (neytral)"

    from app.shared.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        for user_id in assignee_ids:
            await _apply_score(
                db=db, user_id=user_id, task_id=task_id, delta=delta, reason=reason
            )
        await db.commit()


async def _apply_score(db, user_id: str, task_id: str, delta: int, reason: str):
    from sqlalchemy import select

    from app.domains.users.models import ScoreHistory, User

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


# ---- dashboard fan-out consumer -------------------------------------------


async def run_dashboard_consumer():
    """Consume task/blocker/score events and push to connected WS clients.

    Blocker topics are co-resident here pending a per-domain split; the WS
    broadcast primitives live in app.shared.kafka.ws_client so any domain
    can publish without depending on tasks.
    """
    topics = [
        Topics.TASK_STATUS_CHANGED,
        Topics.TASK_OVERDUE,
        Topics.TASK_CANCELLED,
        Topics.BLOCKER_CREATED,
        Topics.BLOCKER_RESOLVED,
        Topics.TASK_CREATED,
        Topics.TASK_RESPONSE_CREATED,
        Topics.TASK_COMMENT_CREATED,
        Topics.TASK_COMMENT_UPDATED,
        Topics.TASK_COMMENT_DELETED,
        Topics.SCORE_UPDATE,
        # Audio transcript fan-out (projects-u0qb; partial removed in projects-2t3l)
        Topics.AUDIO_TRANSCRIPTS_FINAL,
        Topics.AI_TASK_COMMANDS,
    ]

    comment_topics = {
        Topics.TASK_COMMENT_CREATED,
        Topics.TASK_COMMENT_UPDATED,
        Topics.TASK_COMMENT_DELETED,
    }

    # Audio transcript topics: route to the session owner (user_id in payload)
    audio_topics = {
        Topics.AUDIO_TRANSCRIPTS_FINAL,
        Topics.AI_TASK_COMMANDS,
    }

    consumer = AIOKafkaConsumer(
        *topics,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=f"{settings.KAFKA_CONSUMER_GROUP}-dashboard",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
    )

    await consumer.start()
    logger.info("Dashboard WS consumer started")

    try:
        async for msg in consumer:
            event = {
                "event": msg.topic,
                "data": msg.value,
            }

            if msg.topic in comment_topics:
                task_id = msg.value.get("task_id")
                if task_id:
                    await broadcast_to_task(task_id, event)
                continue

            # Audio transcript events: route directly to session owner
            if msg.topic in audio_topics:
                user_id = msg.value.get("user_id")
                if user_id:
                    await broadcast_to_user(user_id, event)
                continue

            dept_id = msg.value.get("dept_id")

            if dept_id:
                await broadcast_to_dept(dept_id, event)

            for uid in msg.value.get("assignee_ids", []):
                await broadcast_to_user(uid, event)

            creator_id = msg.value.get("creator_id")
            if creator_id:
                await broadcast_to_user(creator_id, event)

    except asyncio.CancelledError:
        logger.info("Dashboard WS consumer stopping")
    finally:
        await consumer.stop()
