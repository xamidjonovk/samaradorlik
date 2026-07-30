"""Celery task: TASK_FLOW.md §10 escalation engine.

Scans tasks whose deadline elapsed > ESCALATION_THRESHOLD_HOURS ago, sets
the ESCALATED sub-state flag (idempotent — flag service de-dupes), and
fans out notifications up the hierarchy: department head + every Rahbar /
SuperAdmin. After flag-set, evaluates each affected assignee for the
repeat-offender threshold and locks `assignment_locked` if hit.

LOCKED / terminal tasks and BLOCKED-paused tasks are skipped — same logic
as deadline_check (they aren't the executor's fault). Already-ESCALATED
tasks are skipped to avoid re-notifying.

Runs every ESCALATION_SCAN_INTERVAL_MIN minutes via Celery Beat.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from celery import shared_task
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload
from app.shared.celery.asyncio_runner import run_async

logger = logging.getLogger(__name__)


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


@shared_task(
    name="app.celery.tasks.escalation_check.check_escalations",
    bind=True,
    max_retries=3,
)
def check_escalations(self):
    try:
        _run_async(_do_check_escalations())
    except Exception as exc:
        logger.error(f"check_escalations failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


async def _do_check_escalations():
    from app.domains.audit.models import AuditLog
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationType,
    )
    from app.domains.tasks import escalation as esc_svc
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import Task, TaskFlagType, TaskStatus
    from app.domains.users.models import User
    from app.shared.core.config import settings
    from app.shared.core.rbac import Role
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import publish_notification

    now = datetime.now(timezone.utc)
    threshold = now - timedelta(hours=settings.ESCALATION_THRESHOLD_HOURS)
    terminal = (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
        TaskStatus.LOCKED,
    )

    async with AsyncSessionLocal() as db:
        # Cache senior roles once — same recipient list for every escalation
        # this tick, no point re-querying per task.
        senior_rows = await db.execute(
            select(User).where(
                User.role.in_((Role.RAHBAR, Role.SUPER_ADMIN)),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        senior_users: list[User] = list(senior_rows.scalars().all())

        result = await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(
                and_(
                    Task.deadline.is_not(None),
                    Task.deadline < threshold,
                    Task.deadline_paused_at.is_(None),
                    Task.status.notin_(terminal),
                )
            )
        )
        tasks = result.scalars().all()

        escalated = 0
        affected_user_ids: set[uuid.UUID] = set()

        for task in tasks:
            if await flag_svc.has_flag(db, task.id, TaskFlagType.ESCALATED):
                continue

            await flag_svc.set_flag(
                db,
                task_id=task.id,
                flag_type=TaskFlagType.ESCALATED,
                reason=(
                    f"Auto-escalated: deadline passed > "
                    f"{settings.ESCALATION_THRESHOLD_HOURS}h ago"
                ),
            )
            db.add(AuditLog(
                entity_type="task",
                entity_id=str(task.id),
                action="flag_escalated_auto",
                new_data={
                    "flag": TaskFlagType.ESCALATED.value,
                    "trigger": "deadline_threshold_exceeded",
                    "threshold_hours": settings.ESCALATION_THRESHOLD_HOURS,
                },
                user_id=None,
            ))
            escalated += 1
            for a in task.assignees:
                affected_user_ids.add(a.user_id)

            await _notify_hierarchy(
                db=db,
                task=task,
                senior_users=senior_users,
                now=now,
            )

        # Repeat-offender pass — must run AFTER flag insertion above so the
        # newly-set ESCALATED flags are counted in the active total.
        if affected_user_ids:
            await db.flush()
            for uid in affected_user_ids:
                user = await db.get(User, uid)
                if user is None or user.assignment_locked:
                    continue
                count = await esc_svc.count_active_escalations(db, uid)
                if count < settings.ESCALATION_REPEAT_LIMIT:
                    continue
                changed = await esc_svc.lock_user_assignments(
                    db,
                    user,
                    reason=(
                        f"Auto-locked: {count} active escalated tasks "
                        f"(limit {settings.ESCALATION_REPEAT_LIMIT})"
                    ),
                    now=now,
                )
                if changed:
                    db.add(AuditLog(
                        entity_type="user",
                        entity_id=str(user.id),
                        action="assignment_locked",
                        new_data={
                            "trigger": "repeat_escalations",
                            "active_escalated_count": count,
                            "limit": settings.ESCALATION_REPEAT_LIMIT,
                        },
                        user_id=None,
                    ))
                    await _notify_user_locked(
                        db=db,
                        user=user,
                        senior_users=senior_users,
                        active_count=count,
                    )

        await db.commit()
        logger.info(
            "Escalation pass: flagged=%s users_evaluated=%s",
            escalated,
            len(affected_user_ids),
        )


async def _notify_hierarchy(
    *,
    db,
    task,
    senior_users: list,
    now: datetime,
) -> None:
    """Fan out TASK_ESCALATED to dept head (if any) + every senior user.

    Spec §10: "Notify Bolim boshlighi → Rahbar at each escalation step."
    We dedupe by user_id so a Rahbar who is also somehow filed as the dept
    head doesn't get two rows.
    """
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationSendSource,
        NotificationType,
    )
    from app.domains.notifications.service import enqueue_push
    from app.domains.users.models import User
    from app.shared.core.rbac import Role
    from app.shared.kafka.producer import publish_notification

    recipients: dict[uuid.UUID, User] = {u.id: u for u in senior_users}

    if task.department_id is not None:
        head_rows = await db.execute(
            select(User).where(
                User.role == Role.BOLIM_BOSHLIGHI,
                User.department_id == task.department_id,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        for head in head_rows.scalars().all():
            recipients.setdefault(head.id, head)

    if not recipients:
        return

    title = f"Eskalatsiya: {task.title}"
    body = "Topshiriq muddati o'tib ketdi va eskalatsiya qilindi."[:240]
    data = {
        "task_id": str(task.id),
        "deadline": task.deadline.isoformat() if task.deadline else None,
        "flag": "escalated",
    }
    for uid in recipients:
        nid = uuid.uuid4()
        db.add(
            Notification(
                id=nid,
                user_id=uid,
                type=NotificationType.TASK_ESCALATED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_ESCALATED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.escalated",
            title=title,
            body=body,
            data={**data, "id": str(nid)},
            source=NotificationSendSource.SYSTEM,
        )


async def _notify_user_locked(
    *,
    db,
    user,
    senior_users: list,
    active_count: int,
) -> None:
    """Tell the offender + every senior the assignment lock fired."""
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationSendSource,
        NotificationType,
    )
    from app.domains.notifications.service import enqueue_push
    from app.shared.kafka.producer import publish_notification

    recipients: dict[uuid.UUID, object] = {user.id: user}
    for s in senior_users:
        recipients.setdefault(s.id, s)

    title = "Yangi topshiriqlar bloklandi"
    body = (
        f"{user.full_name} foydalanuvchisida {active_count} ta eskalatsiya "
        f"qilingan topshiriq bor. Yangi topshiriq berish bloklangan."
    )[:240]
    data = {
        "user_id": str(user.id),
        "active_escalated": active_count,
    }
    for uid in recipients:
        nid = uuid.uuid4()
        db.add(
            Notification(
                id=nid,
                user_id=uid,
                type=NotificationType.TASK_REASSIGNMENT_LOCKED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_REASSIGNMENT_LOCKED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type="task.reassignment_locked",
            title=title,
            body=body,
            data={**data, "id": str(nid)},
            source=NotificationSendSource.SYSTEM,
        )
