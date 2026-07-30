"""
Celery tasks: deadline reminders and weekly digest.
"""
import logging
from datetime import datetime, timezone, timedelta

from celery import shared_task
from app.shared.celery.asyncio_runner import run_async

logger = logging.getLogger(__name__)

# Maps hours_before → (notif_type, channels).
# event_type is always "task.<notif_type>".
# 48h uses push+email only (per original spec); all shorter windows add sms.
_REMINDER_META: dict[float, tuple[str, list[str]]] = {
    48:  ("deadline_48h", ["push", "email"]),
    24:  ("deadline_24h", ["push", "email", "sms"]),
    2:   ("deadline_2h",  ["push", "email", "sms"]),
    1:   ("deadline_1h",  ["push", "email", "sms"]),
    0.5: ("deadline_30m", ["push", "email", "sms"]),
}


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


@shared_task(name="app.celery.tasks.notifications.send_deadline_reminders")
def send_deadline_reminders(hours_before: float, window_half_hours: float = 0.5):
    _run_async(_do_deadline_reminders(hours_before, window_half_hours))


async def _do_deadline_reminders(hours_before: float, window_half_hours: float = 0.5):
    """Send deadline reminders for tasks whose deadline falls inside the window.

    Args:
        hours_before: Key into _REMINDER_META (48, 24, 2, 1, or 0.5).
        window_half_hours: Half-width of the selection window in hours.
            Default 0.5 reproduces the original ±30-min behaviour used by the
            48h and 24h beat entries. New short-interval entries pass a smaller
            value so consecutive ticks produce non-overlapping windows.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.tasks.models import Task, TaskStatus
    from app.shared.kafka.producer import publish_notification
    from sqlalchemy import select, and_
    from sqlalchemy.orm import selectinload

    notif_type, channels = _REMINDER_META[hours_before]
    event_type = f"task.{notif_type}"

    now = datetime.now(timezone.utc)
    window_start = now + timedelta(hours=hours_before - window_half_hours)
    window_end = now + timedelta(hours=hours_before + window_half_hours)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(
                and_(
                    Task.deadline >= window_start,
                    Task.deadline < window_end,
                    Task.status.in_([TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS]),
                )
            )
        )
        tasks = result.scalars().all()

        from app.domains.notifications.service import enqueue_push

        for task in tasks:
            for assignee in task.assignees:
                title = f"Deadline yaqinlashmoqda: {task.title}"
                body = f"Topshiriq {hours_before} soatdan keyin tugaydi."
                reminder_data = {"task_id": str(task.id)}
                await publish_notification(
                    user_id=str(assignee.user_id),
                    notif_type=notif_type,
                    title=title,
                    body=body,
                    data=reminder_data,
                    channels=channels,
                )
                enqueue_push(
                    user_id=assignee.user_id,
                    event_type=event_type,
                    title=title,
                    body=body,
                    data=reminder_data,
                    source="scheduled",
                )

    logger.info(f"Sent {hours_before}h reminders for {len(tasks)} tasks")


@shared_task(name="app.celery.tasks.notifications.send_weekly_digest")
def send_weekly_digest():
    _run_async(_do_weekly_digest())


async def _do_weekly_digest():
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.users.models import User
    from app.domains.tasks.models import Task, TaskStatus
    from app.shared.core.rbac import Role
    from app.shared.kafka.producer import publish_notification
    from sqlalchemy import select, func
    from datetime import timedelta

    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)

    async with AsyncSessionLocal() as db:
        # Get all Rahbar users
        result = await db.execute(
            select(User).where(User.role == Role.RAHBAR, User.is_active == True)
        )
        managers = result.scalars().all()

        from app.domains.notifications.service import enqueue_push

        for manager in managers:
            title = "Haftalik samaradorlik xulosasi"
            body = "O'tgan haftaning topshiriqlar xulosasi tayyor."
            digest_data = {"week_start": week_ago.isoformat(), "week_end": now.isoformat()}
            await publish_notification(
                user_id=str(manager.id),
                notif_type="weekly_digest",
                title=title,
                body=body,
                data=digest_data,
                channels=["email"],
            )
            enqueue_push(
                user_id=manager.id,
                event_type="kpi.weekly",
                title=title,
                body=body,
                data=digest_data,
                source="scheduled",
            )

    logger.info(f"Sent weekly digest to {len(managers)} managers")
