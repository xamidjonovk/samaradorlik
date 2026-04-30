"""Celery task: scans for tasks past deadline and adds DELAYED sub-state flag.

TASK_FLOW.md §7 + §15: deadline expiry does NOT override Task.status. It
only adds the DELAYED flag and emits a TASK_OVERDUE event so notification
workers can fan out. IN_REVIEW + expired stays IN_REVIEW + DELAYED.
BLOCKED tasks (deadline_paused_at IS NOT NULL) are skipped — their clock
is paused. Already-DELAYED tasks are skipped to avoid notify-flood.

Runs every 15 minutes via Celery Beat.
"""
import asyncio
import logging
from datetime import datetime, timezone

from celery import shared_task
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


def _run_async(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@shared_task(name="app.celery.tasks.deadline_check.check_overdue_tasks", bind=True, max_retries=3)
def check_overdue_tasks(self):
    try:
        _run_async(_do_check_overdue())
    except Exception as exc:
        logger.error(f"check_overdue_tasks failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


_TERMINAL_STATUSES = None  # populated lazily inside async ctx so module imports stay cheap


async def _do_check_overdue():
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import Task, TaskFlagType, TaskStatus
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import Topics, publish

    now = datetime.now(timezone.utc)
    # LOCKED tasks are gated on a parent dep (TASK_FLOW.md §11) — no executor
    # can act on them, so flagging DELAYED would punish the wrong people.
    terminal = (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
        TaskStatus.LOCKED,
    )

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(
                and_(
                    Task.deadline.is_not(None),
                    Task.deadline < now,
                    Task.deadline_paused_at.is_(None),
                    Task.status.notin_(terminal),
                )
            )
        )
        tasks = result.scalars().all()

        flagged = 0
        for task in tasks:
            if await flag_svc.has_flag(db, task.id, TaskFlagType.DELAYED):
                continue
            await flag_svc.set_flag(
                db,
                task_id=task.id,
                flag_type=TaskFlagType.DELAYED,
                reason="Deadline expired (auto)",
            )
            flagged += 1

            assignee_ids = [str(a.user_id) for a in task.assignees]
            await publish(Topics.TASK_OVERDUE, {
                "task_id": str(task.id),
                "title": task.title,
                "dept_id": str(task.department_id) if task.department_id else None,
                "assignee_ids": assignee_ids,
                "creator_id": str(task.creator_id),
                "overdue_minutes": int((now - task.deadline).total_seconds() / 60),
                "flag": "delayed",
            })

        await db.commit()
        logger.info(f"Set DELAYED flag on {flagged} expired tasks")
