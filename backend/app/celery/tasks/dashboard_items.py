"""Celery task: warn the assignee 2h before an unfinished cycle closes.

Two notifications reach the employee per cycle, no more: one when the admin
creates the item (sent inline by dashboard_files/api.py) and one from here,
`PRE_DEADLINE_LEAD` before the period ends — and the second only if the cycle
still has no *approved* submission.

`next_notify_at` holds that warning instant. After it fires (or when the cycle
turns out to be answered already) it rolls to the same point in the next cycle,
so a finished item goes quiet without needing a flag column.

Runs every 15 minutes via Celery Beat: the warning should land close to the
2h mark, and an hourly tick would drift it by up to an hour.
"""
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


@shared_task(
    name="app.celery.tasks.dashboard_items.notify_pending_dashboard_items",
    bind=True,
    max_retries=3,
)
def notify_pending_dashboard_items(self):
    try:
        _run_async(_do_notify())
    except Exception as exc:  # noqa: BLE001
        logger.error(f"notify_pending_dashboard_items failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


async def _do_notify() -> int:
    """Returns the number of reminders sent — handy in tests and logs."""
    from datetime import datetime, timezone

    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.domains.dashboard_files import service as svc
    from app.domains.dashboard_files.models import DashboardItem
    from app.domains.notifications.service import enqueue_push
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import publish_notification

    now = datetime.now(timezone.utc)
    sent = 0

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DashboardItem)
            .options(selectinload(DashboardItem.submissions))
            .where(
                DashboardItem.is_active.is_(True),
                DashboardItem.next_notify_at.is_not(None),
                DashboardItem.next_notify_at <= now,
            )
        )
        items = list(result.scalars().unique().all())

        for item in items:
            # Roll to the warning point of the cycle after this one, whether or
            # not we notify: one reminder per cycle is the whole contract.
            next_at = svc.pre_deadline_notify_at(
                item.period, svc.next_cycle_start(item.period, now)
            )
            if svc.is_satisfied(item):
                item.next_notify_at = next_at
                continue

            title = f"Muddat yaqinlashmoqda: {item.title}"
            body = (
                "Davr tugashiga 2 soat qoldi. Excel faylni yuklab, "
                "xulosani tasdiqlang."
            )
            payload = {"item_id": str(item.id), "kind": "dashboard_item"}
            await publish_notification(
                user_id=str(item.assignee_id),
                notif_type="dashboard_item_due",
                title=title,
                body=body,
                data=payload,
                channels=["in_app", "push"],
            )
            # enqueue_push also produces the Telegram copy for scheduled events
            # (push.py::_mirror_to_telegram) — beat never passes through the
            # request-path publisher the create endpoint uses.
            enqueue_push(
                user_id=item.assignee_id,
                event_type="dashboard.item_due",
                title=title,
                body=body,
                data=payload,
                source="scheduled",
            )
            item.next_notify_at = next_at
            sent += 1

        await db.commit()

    logger.info("dashboard items: %s reminder(s) sent", sent)
    return sent
