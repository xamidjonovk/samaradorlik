"""Telegram fan-out of platform notification events (samaradorlik-0z6.6).

Registers a second handler on the shared notification publisher, alongside the
in-app/push consumer. Emitting domains stay untouched: anything already
publishing a `NotificationEvent` reaches Telegram automatically once its
event_type is listed in `TELEGRAM_EVENTS`.

Every platform notification is mirrored. The earlier build routed only four
categories and left users watching two inboxes to be sure they had seen
everything; Telegram is now the primary surface, so the allowlist enumerates
every event type the domains emit. It stays an *allowlist* rather than becoming
"send everything": a brand-new event type reaching users before anyone has
written its Uzbek headline would arrive as a raw title, so opting in is a
deliberate one-line step.

Where the event carries a `task_id`, the task is loaded once and used for both
halves of the message: the card body (status, priority, deadline) and an inline
keyboard built from the task's real current state, so the buttons can never
offer an illegal transition.
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.models import NotificationChannel
from app.shared.notifications import publisher
from app.shared.notifications.events import NotificationEvent

logger = logging.getLogger(__name__)

#: event_type values mirrored to Telegram — every type the domains emit today.
#: Deliberately an allowlist: a new platform event stays off Telegram until
#: someone opts it in here (and gives it a headline in `format`).
TELEGRAM_EVENTS: frozenset[str] = frozenset({
    # assignment & lifecycle
    "task.assigned",
    "task.status_changed",
    "task.completed",
    "task.cancelled",
    # "task.escalated" ATAYLAB yo'q. U har bir topshiriq uchun alohida
    # «📢 Eskalatsiya» xabari bo'lib ketardi va skanerning har bir aylanishida
    # takrorlanib, rahbarga tinimsiz bitta xabar kelaverardi. O'rniga kuniga
    # BITTA yig'ma ro'yxat bor — `celery/tasks/overdue_digest.py`, ish kunlari
    # ertalab 08:00. Ilova ichidagi bildirishnoma va push o'zgarmadi.
    "task.reassignment_locked",
    "task.dependent_cancelled",
    "task.unlocked",
    "task.executor_removal_requested",
    "task.executor_removal_decided",
    # deadlines
    #
    # 48h/24h/2h/1h/30m ATAYLAB Telegramda yo'q. Ular har bir topshiriq uchun
    # alohida yuborilardi: uchta topshiriqli xodim kuniga o'n beshtagacha
    # xabar olardi va natijada hammasini o'qimay qo'yardi. Telegramda ular
    # o'rniga kuniga BITTA yig'ma xabar bor — `daily_digest.py`, ish kunlari
    # ertalab 09:00 (Toshkent). Ilova ichidagi bildirishnoma va push
    # o'zgarmadi: kim batafsil kuzatmoqchi bo'lsa, o'sha yerda hammasi turibdi.
    "task.deadline_missed",
    "task.daily_digest",
    "task.at_risk_unstarted",
    "task.estimate_exceeds_deadline",
    # review & approval
    "task.needs_review",
    "task.approval_rejected",
    "task.approval_level_decided",
    # collaboration
    "task.response_created",
    "task.response_irrelevant",
    "task.comment_created",
    # blockers
    "task.auto_blocker",
    "blocker.created",
    "blocker.resolved",
    # deadline change requests
    "deadline_request.submitted",
    "deadline_request.decided",
    # dashboard files — assignment and the 2h pre-deadline nag share one key
    "dashboard.item_due",
    # reporting & announcements
    "report.ready",
    "kpi.weekly",
    "manual.broadcast",
    # Muammoli vaziyat va AI Hokimlik: always exact user IDs. Sensitive
    # question text stays behind the authenticated mini-app deep-link.
    "problem.information_requested",
    "problem.request_reminder",
    "problem.sent_to_leader",
    "problem.escalated_to_next_leader",
    "problem.message",
    "problem.resolved",
    "ai_command.message",
    "ai_command.information_requested",
})


#: Tinch soatlar (quiet hours) bu hodisalarni USHLAB QOLMAYDI.
#:
#: `sender.send_to_user` tinch soatda xabarni kechiktirmaydi — butunlay
#: tashlab yuboradi. Yangi topshiriq uchun bu «xabar umuman kelmadi» degani:
#: kechqurun berilgan topshiriqdan ijrochi faqat ertasi kuni xabar topardi.
#: Topshiriq berilishi — kutib turadigan ma'lumot emas, shuning uchun u shu
#: ro'yxatda. Qolgan hamma hodisa tinch soat qoidasiga bo'ysunadi.
ALWAYS_DELIVER: frozenset[str] = frozenset({"task.assigned", "dashboard.item_due"})


async def _channel_enabled(
    db: AsyncSession, user_id: uuid.UUID, notif_type: str
) -> bool:
    """Honour an explicit TELEGRAM opt-out in notification_preferences.

    Absent row means enabled, matching how the other channels treat a missing
    preference (opt-out, not opt-in).
    """
    from app.domains.notifications.models import (
        NotificationPreference,
        NotificationType,
    )

    try:
        pref = await db.get(
            NotificationPreference,
            (user_id, NotificationType(notif_type), NotificationChannel.TELEGRAM),
        )
    except ValueError:
        # Unknown notif_type — not a reason to drop the message.
        return True
    return True if pref is None else bool(pref.enabled)


async def _event_task(db: AsyncSession, event: NotificationEvent):
    """The Task this event refers to, or None when it names none / it is gone."""
    raw_task_id = (event.data or {}).get("task_id")
    if not raw_task_id:
        return None
    try:
        task_id = uuid.UUID(str(raw_task_id))
    except (ValueError, TypeError):
        return None

    # Imported lazily: `actions` pulls in the tasks API, and importing it at
    # module scope would create an import cycle through the domains.
    from app.domains.telegram import actions

    return await actions.load_task(db, task_id)


async def _handle(db: AsyncSession, event: NotificationEvent) -> None:
    """Mirror one event to Telegram. Never raises into the emitting request."""
    if event.event_type not in TELEGRAM_EVENTS:
        return
    # Tezkor ovozli topshiriq Telegramga caption + audio bilan alohida
    # yuboriladi. Shu event ilova/push uchun qoladi, lekin Telegramda ikkinchi
    # matn kartochkasini takrorlamaydi.
    if (event.data or {}).get("skip_telegram"):
        return

    try:
        if not await _channel_enabled(db, event.user_id, event.notif_type):
            return

        task = await _event_task(db, event)

        from app.domains.telegram import keyboards, sender

        markup = keyboards.build_task_keyboard(task) if task is not None else None
        if markup is None:
            # No task, or a task with no legal action left: still give the user
            # one tap into the web UI rather than a dead-end message. A
            # dashboard item names the page that actually answers it, so the
            # tap lands on the upload form instead of the home screen.
            if (event.data or {}).get("kind") == "dashboard_item":
                app_button = keyboards.miniapp_button(
                    "📊 Faylni yuklash", "/dashboard-files"
                )
            else:
                app_button = keyboards.miniapp_button("🌐 Tizimda ko‘rish", (event.data or {}).get("url"))
            if app_button:
                markup = {"inline_keyboard": [[app_button]]}

        await sender.send_to_user(
            db,
            user_id=event.user_id,
            event_type=event.event_type,
            title=event.title,
            body=event.body,
            reply_markup=markup,
            task=task,
            skip_quiet_hours=event.event_type in ALWAYS_DELIVER,
        )
    except Exception:  # noqa: BLE001 — delivery must not fail the caller's txn
        logger.warning(
            "telegram fan-out failed user=%s event=%s",
            event.user_id,
            event.event_type,
            exc_info=True,
        )


def install() -> None:
    """Register the Telegram fan-out handler with the shared publisher."""
    publisher.register_handler(_handle)
