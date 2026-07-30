"""Celery task: scans for tasks past deadline and adds DELAYED sub-state flag.

TASK_FLOW.md §7 + §15: deadline expiry does NOT override Task.status. It
only adds the DELAYED flag and emits a TASK_OVERDUE event so notification
workers can fan out. IN_REVIEW + expired stays IN_REVIEW + DELAYED.
BLOCKED tasks (deadline_paused_at IS NOT NULL) are skipped — their clock
is paused. Already-DELAYED tasks are skipped to avoid notify-flood.

Runs every 15 minutes via Celery Beat.
"""
import logging
from datetime import datetime, timezone

from celery import shared_task
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload
from app.shared.celery.asyncio_runner import run_async

logger = logging.getLogger(__name__)


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


@shared_task(name="app.celery.tasks.deadline_check.check_overdue_tasks", bind=True, max_retries=3)
def check_overdue_tasks(self):
    try:
        _run_async(_do_check_overdue())
    except Exception as exc:
        logger.error(f"check_overdue_tasks failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


_TERMINAL_STATUSES = None  # populated lazily inside async ctx so module imports stay cheap


async def _do_check_overdue():
    import uuid as _uuid

    from app.domains.audit.models import AuditLog
    from app.domains.blockers import service as blocker_svc
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationSendSource,
        NotificationType,
    )
    from app.domains.notifications.service import enqueue_push
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import (
        Task,
        TaskAssignee as _TaskAssignee,
        TaskFlagType,
        TaskStatus,
    )
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import (
        Topics,
        publish,
        publish_blocker_created,
        publish_notification,
    )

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
            overdue_minutes = int((now - task.deadline).total_seconds() / 60)
            db.add(AuditLog(
                entity_type="task",
                entity_id=str(task.id),
                action="flag_delayed_auto",
                new_data={
                    "flag": TaskFlagType.DELAYED.value,
                    "trigger": "deadline_expired",
                    "overdue_minutes": overdue_minutes,
                },
                user_id=None,
            ))
            await publish(Topics.TASK_OVERDUE, {
                "task_id": str(task.id),
                "title": task.title,
                "dept_id": str(task.department_id) if task.department_id else None,
                "assignee_ids": assignee_ids,
                "creator_id": str(task.creator_id),
                "overdue_minutes": overdue_minutes,
                "flag": "delayed",
            })

            # TASK_FLOW.md §7: notify all (assignees + creator) on deadline expiry.
            recipients = {a.user_id for a in task.assignees}
            recipients.add(task.creator_id)
            title = f"Muddat o'tdi: {task.title}"
            body = f"Topshiriq muddati {overdue_minutes} daqiqa oldin tugagan."[:240]
            data = {
                "task_id": str(task.id),
                "flag": "delayed",
                "overdue_minutes": overdue_minutes,
            }
            for uid in recipients:
                notif_id = _uuid.uuid4()
                db.add(Notification(
                    id=notif_id,
                    user_id=uid,
                    type=NotificationType.DEADLINE_MISSED,
                    title=title,
                    body=body,
                    data=data,
                    channel=NotificationChannel.IN_APP,
                ))
                await publish_notification(
                    user_id=str(uid),
                    notif_type=NotificationType.DEADLINE_MISSED.value,
                    title=title,
                    body=body,
                    data=data,
                    channels=["push", "in_app"],
                )
                enqueue_push(
                    user_id=uid,
                    event_type="task.deadline_missed",
                    title=title,
                    body=body,
                    data={**data, "id": str(notif_id)},
                    source=NotificationSendSource.SYSTEM,
                )

            # TASK_FLOW.md §6: auto-blocker on dependents whose parent slipped.
            new_blockers = await blocker_svc.auto_block_dependents_for_overdue_parent(
                db, task, now=now
            )
            for b in new_blockers:
                await publish_blocker_created(
                    blocker_id=str(b.id),
                    task_id=str(b.task_id),
                    reporter_id="system",
                    dept_id=None,
                )
                # TASK_FLOW.md §6 + §11: notify the dependent task's chain.
                dep_task = await db.get(Task, b.task_id)
                if dep_task is None:
                    continue
                dep_assignee_rows = await db.execute(
                    select(_TaskAssignee.user_id).where(
                        _TaskAssignee.task_id == b.task_id
                    )
                )
                dep_recipients = {uid for (uid,) in dep_assignee_rows.all()}
                dep_recipients.add(dep_task.creator_id)
                ab_title = f"Avto-blocker: {dep_task.title}"
                ab_body = (
                    f"Bog'liq topshiriq muddati o'tdi: {task.title}"
                )[:240]
                ab_data = {
                    "task_id": str(dep_task.id),
                    "blocker_id": str(b.id),
                    "source_task_id": str(task.id),
                    "type": "dependency_overdue",
                }
                for uid in dep_recipients:
                    nid = _uuid.uuid4()
                    db.add(Notification(
                        id=nid,
                        user_id=uid,
                        type=NotificationType.AUTO_BLOCKER,
                        title=ab_title,
                        body=ab_body,
                        data=ab_data,
                        channel=NotificationChannel.IN_APP,
                    ))
                    await publish_notification(
                        user_id=str(uid),
                        notif_type=NotificationType.AUTO_BLOCKER.value,
                        title=ab_title,
                        body=ab_body,
                        data=ab_data,
                        channels=["push", "in_app"],
                    )
                    enqueue_push(
                        user_id=uid,
                        event_type="task.auto_blocker",
                        title=ab_title,
                        body=ab_body,
                        data={**ab_data, "id": str(nid)},
                        source=NotificationSendSource.SYSTEM,
                    )

        await db.commit()
        logger.info(f"Set DELAYED flag on {flagged} expired tasks")
