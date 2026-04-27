"""
Celery task: scans for overdue tasks and emits Kafka events.
Runs every 15 minutes via Celery Beat.
"""
import asyncio
import logging
from datetime import datetime, timezone

from celery import shared_task
from sqlalchemy import select, and_

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run async code from sync Celery task."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@shared_task(name="app.celery.tasks.deadline_check.check_overdue_tasks", bind=True, max_retries=3)
def check_overdue_tasks(self):
    """
    Find tasks that passed deadline but are still in_progress/assigned.
    Update status to overdue and publish Kafka event.
    """
    try:
        _run_async(_do_check_overdue())
    except Exception as exc:
        logger.error(f"check_overdue_tasks failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


async def _do_check_overdue():
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.tasks.models import Task, TaskStatus
    from app.shared.kafka.producer import publish_task_status_changed, publish

    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task).where(
                and_(
                    Task.deadline < now,
                    Task.deadline_paused_at.is_(None),  # not paused by blocker
                    Task.status.in_([TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]),
                )
            )
        )
        tasks = result.scalars().all()

        for task in tasks:
            old_status = task.status
            task.status = TaskStatus.OVERDUE
            await db.flush()

            await publish_task_status_changed(
                task_id=str(task.id),
                old_status=old_status.value,
                new_status=TaskStatus.OVERDUE.value,
                changed_by="system",
                dept_id=str(task.department_id) if task.department_id else None,
            )

            # Publish overdue event for notification dispatch
            from app.shared.kafka.producer import Topics
            assignee_ids = [str(a.user_id) for a in task.assignees]
            await publish(Topics.TASK_OVERDUE, {
                "task_id": str(task.id),
                "title": task.title,
                "dept_id": str(task.department_id) if task.department_id else None,
                "assignee_ids": assignee_ids,
                "creator_id": str(task.creator_id),
                "overdue_minutes": int((now - task.deadline).total_seconds() / 60),
            })

        await db.commit()
        logger.info(f"Marked {len(tasks)} tasks as overdue")
