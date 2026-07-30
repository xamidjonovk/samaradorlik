"""Celery task: effort-estimate slack watchdog — samaradorlik-hpj.3 (EW-3).

Two passes, one tick, beside deadline_check / escalation_check:

1. Slack scan. For every assignee who sized their task but has not started
   it, compute

       slack = (deadline - now) - estimate_upper_bound_hours

   and when `slack <= WATCHDOG_SLACK_BUFFER_HOURS`, tell them to start now
   and raise the AT_RISK_UNSTARTED flag. The flag doubles as the dedup key
   (same trick escalation_check uses): once it is active the task is skipped,
   so a slow-burning task nags once, not every tick.

2. Re-nag. Assignees whose `reviewed_at` is still NULL get the review-wizard
   prompt again, at most once per WIZARD_RENAG_INTERVAL_HOURS. The interval
   is enforced against the last TASK_REVIEW_REQUESTED notification we sent
   that user for that task, so a beat that runs hourly does not spam.

Skips, per spec:
  - task has no deadline           → nothing to compute
  - assignee already started/done  → not a "start now" candidate
  - terminal / LOCKED task         → out of scope
  - deadline paused (BLOCKED)      → clock is not running

Runs every ESTIMATE_WATCHDOG_SCAN_INTERVAL_MIN minutes via Celery Beat.
"""
import logging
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
    name="app.celery.tasks.estimate_watchdog.check_estimate_slack",
    bind=True,
    max_retries=3,
)
def check_estimate_slack(self):
    try:
        return _run_async(_do_check_estimate_slack())
    except Exception as exc:
        logger.error(f"check_estimate_slack failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


# Assignee-level states that mean "this executor is no longer un-started".
# BLOCKED is included: the executor did engage, they are stuck on something
# else, and the blocker flow — not this watchdog — owns that case.
def _unstarted_assignee_states():
    from app.domains.tasks.models import TaskStatus

    return (
        TaskStatus.CREATED,
        TaskStatus.ASSIGNED,
        TaskStatus.LOCKED,
    )


def _slack_hours(deadline: datetime, now: datetime, upper_bound: float) -> float:
    """(deadline - now) - estimate_upper_bound, in hours.

    Naive deadlines are read as UTC — same normalisation the task API uses.
    """
    dl = deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)
    remaining = (dl - now).total_seconds() / 3600
    return remaining - upper_bound


async def _do_check_estimate_slack() -> dict:
    from app.domains.audit.models import AuditLog
    from app.domains.tasks import flags as flag_svc
    from app.domains.tasks.models import (
        Task,
        TaskAssignee,
        TaskFlagType,
        TaskStatus,
        effort_upper_bound_hours,
    )
    from app.shared.core.config import settings
    from app.shared.db.session import AsyncSessionLocal

    now = datetime.now(timezone.utc)
    terminal = (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
        TaskStatus.LOCKED,
    )
    unstarted = _unstarted_assignee_states()
    at_risk = 0
    renagged = 0

    async with AsyncSessionLocal() as db:
        # One query feeds both passes: every live assignment on a non-terminal,
        # non-paused task. The estimate/reviewed_at split happens in Python so
        # the two passes stay readable and share the loaded rows.
        rows = await db.execute(
            select(TaskAssignee)
            .join(Task, Task.id == TaskAssignee.task_id)
            .options(selectinload(TaskAssignee.task))
            .where(
                and_(
                    Task.status.notin_(terminal),
                    Task.deadline_paused_at.is_(None),
                    TaskAssignee.status.in_(unstarted),
                )
            )
        )
        assignees = list(rows.scalars().all())

        for a in assignees:
            task = a.task
            if task is None:
                continue

            # --- pass 1: slack scan (needs both an estimate and a deadline)
            upper_bound = effort_upper_bound_hours(a.effort_estimate)
            if upper_bound is not None and task.deadline is not None:
                slack = _slack_hours(task.deadline, now, upper_bound)
                if slack <= settings.WATCHDOG_SLACK_BUFFER_HOURS:
                    # Flag existence is the dedup key — no spam across ticks.
                    if not await flag_svc.has_flag(
                        db, task.id, TaskFlagType.AT_RISK_UNSTARTED
                    ):
                        await flag_svc.set_flag(
                            db,
                            task_id=task.id,
                            flag_type=TaskFlagType.AT_RISK_UNSTARTED,
                            reason=(
                                f"Auto: qolgan vaqt baholashdan kam "
                                f"(estimate {a.effort_estimate.value}, "
                                f"slack {slack:.1f}h)"
                            ),
                        )
                        db.add(AuditLog(
                            entity_type="task",
                            entity_id=str(task.id),
                            action="flag_at_risk_unstarted_auto",
                            new_data={
                                "flag": TaskFlagType.AT_RISK_UNSTARTED.value,
                                "user_id": str(a.user_id),
                                "estimate": a.effort_estimate.value,
                                "estimate_upper_bound_hours": upper_bound,
                                "slack_hours": round(slack, 2),
                            },
                            user_id=None,
                        ))
                        await _notify_start_now(
                            db, task=task, assignee=a, slack_hours=slack
                        )
                        at_risk += 1

            # --- pass 2: re-nag anyone who never finished the wizard
            if a.reviewed_at is None:
                if await _should_renag(db, task_id=task.id, user_id=a.user_id, now=now):
                    await _notify_review_renag(db, task=task, assignee=a)
                    renagged += 1

        await db.commit()

    logger.info(
        "Estimate watchdog: at_risk=%s renagged=%s scanned=%s",
        at_risk,
        renagged,
        len(assignees),
    )
    return {"at_risk": at_risk, "renagged": renagged, "scanned": len(assignees)}


async def _should_renag(db, *, task_id, user_id, now: datetime) -> bool:
    """True when the last wizard prompt for this (task, user) is old enough.

    Keyed off the persisted in-app Notification row rather than a column on
    the assignee, so the cadence survives a redeploy and stays consistent with
    what the user actually saw in their feed.
    """
    from app.domains.notifications.models import Notification, NotificationType
    from app.shared.core.config import settings

    cutoff = now - timedelta(hours=settings.WIZARD_RENAG_INTERVAL_HOURS)
    rows = await db.execute(
        select(Notification.created_at)
        .where(
            Notification.user_id == user_id,
            Notification.type == NotificationType.TASK_REVIEW_REQUESTED,
            Notification.data["task_id"].astext == str(task_id),
        )
        .order_by(Notification.created_at.desc())
        .limit(1)
    )
    last = rows.scalar_one_or_none()
    if last is None:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return last <= cutoff


async def _notify_start_now(db, *, task, assignee, slack_hours: float) -> None:
    """Tell the executor the estimate no longer fits the remaining time."""
    from app.shared.notifications import NotificationEvent, publisher as notifier

    title = f"Hoziroq boshlang: {task.title}"
    body = (
        f"Sizning baholashingiz ({assignee.effort_estimate.value}) qolgan "
        "vaqtga zo'rg'a sig'adi. Kechikmaslik uchun hoziroq boshlang."
    )[:240]
    await notifier.publish(
        db,
        NotificationEvent(
            user_id=assignee.user_id,
            notif_type="task_at_risk_unstarted",
            event_type="task.at_risk_unstarted",
            title=title,
            body=body,
            data={
                "task_id": str(task.id),
                "estimate": assignee.effort_estimate.value,
                "slack_hours": round(slack_hours, 2),
                "deadline": task.deadline.isoformat() if task.deadline else None,
                "flag": "at_risk_unstarted",
            },
        ),
    )


async def _notify_review_renag(db, *, task, assignee) -> None:
    """Re-send the review-wizard prompt until reviewed_at is set."""
    from app.shared.notifications import NotificationEvent, publisher as notifier

    title = f"Topshiriqni baholang: {task.title}"
    body = (
        "Bajarish muddatini baholang, muhimlik va deadline bilan tanishing."
    )[:240]
    await notifier.publish(
        db,
        NotificationEvent(
            user_id=assignee.user_id,
            notif_type="task_review_requested",
            event_type="task.review_requested",
            title=title,
            body=body,
            data={
                "task_id": str(task.id),
                "priority": task.priority.value,
                "deadline": task.deadline.isoformat() if task.deadline else None,
                "renag": True,
            },
        ),
    )
