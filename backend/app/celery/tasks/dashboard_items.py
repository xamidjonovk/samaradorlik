"""Telegram-only 19:00/21:00 reminders for recurring dashboard uploads."""
import logging
from datetime import timedelta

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
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.telegram import sender as telegram_sender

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
            .with_for_update(skip_locked=True)
        )
        items = list(result.scalars().unique().all())

        for item in items:
            due_at = item.cycle_due_at or svc.next_due_at(
                item.period, now, item.deadline_schedule
            )
            pre_deadline = due_at - timedelta(hours=1)
            post_deadline = due_at + timedelta(hours=1)
            if now >= post_deadline:
                has_upload = svc.has_upload_for_occurrence(item, due_at)
                if not has_upload:
                    title = f"Hisobot muddati o'tdi: {item.title}"
                    body = "Excel fayl hali yuklanmagan. Iltimos, darhol yuklang."
                item.cycle_due_at = svc.next_due_at(
                    item.period, due_at, item.deadline_schedule
                )
                item.next_notify_at = item.cycle_due_at - timedelta(hours=1)
            else:
                has_upload = svc.has_upload_for_occurrence(item, due_at)
                # A delayed worker must not turn the 19:00 heads-up into a
                # misleading "yaqinlashmoqda" message after the deadline.
                if not has_upload and now < due_at:
                    title = f"Muddat yaqinlashmoqda: {item.title}"
                    local_due = due_at.astimezone(svc.TASHKENT).strftime("%H:%M")
                    body = f"Hisobot muddati {local_due} da. Excel faylni yuklang."
                item.cycle_due_at = due_at
                item.next_notify_at = post_deadline
            should_send = not has_upload and (now >= post_deadline or now < due_at)
            if should_send:
                await telegram_sender.send_to_user(
                    db, user_id=item.assignee_id, event_type="dashboard.item_due",
                    title=title, body=body, reply_markup=None, task=None,
                    skip_quiet_hours=True,
                )
                sent += 1

        await db.commit()

    logger.info("dashboard items: %s reminder(s) sent", sent)
    return sent
