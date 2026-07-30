"""Telegram fan-out of platform notification events (samaradorlik-0z6.6).

Registers a second handler on the shared notification publisher, alongside the
in-app/push consumer. Emitting domains stay untouched: anything already
publishing a `NotificationEvent` reaches Telegram automatically once its
event_type is listed in `TELEGRAM_EVENTS`.

Only actionable, time-sensitive events are routed. Telegram is a chat surface,
so mirroring every in-app notification there would be spam; the list matches
the spec's four categories — assigned, deadline, at-risk (samaradorlik-hpj)
and irrelevant-response (samaradorlik-6fo).

Where the event carries a `task_id`, the message gets an inline keyboard so
the user can act on it without leaving the chat — the buttons are built by the
bot module from the task's real current state, so they can never offer an
illegal transition.
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.models import NotificationChannel
from app.shared.notifications import publisher
from app.shared.notifications.events import NotificationEvent

logger = logging.getLogger(__name__)

#: event_type values mirrored to Telegram. Deliberately a allowlist — a new
#: platform event stays off Telegram until someone opts it in here.
TELEGRAM_EVENTS: frozenset[str] = frozenset({
    "task.assigned",
    "task.deadline_48h",
    "task.deadline_24h",
    "task.deadline_2h",
    "task.deadline_1h",
    "task.deadline_30m",
    "task.deadline_missed",
    "task.at_risk_unstarted",
    "task.estimate_exceeds_deadline",
    "task.review_requested",
    "task.response_irrelevant",
})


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


async def _build_markup(db: AsyncSession, event: NotificationEvent) -> dict | None:
    """Inline keyboard for the task this event refers to, when there is one."""
    raw_task_id = (event.data or {}).get("task_id")
    if not raw_task_id:
        return None
    try:
        task_id = uuid.UUID(str(raw_task_id))
    except (ValueError, TypeError):
        return None

    # Imported lazily: the bot module pulls in the tasks API, and importing it
    # at module scope would create an import cycle through the domains.
    from app.domains.telegram import actions, bot

    task = await actions.load_task(db, task_id)
    if task is None:
        return None
    return bot.build_task_keyboard(task)


async def _handle(db: AsyncSession, event: NotificationEvent) -> None:
    """Mirror one event to Telegram. Never raises into the emitting request."""
    if event.event_type not in TELEGRAM_EVENTS:
        return

    try:
        if not await _channel_enabled(db, event.user_id, event.notif_type):
            return

        markup = await _build_markup(db, event)

        from app.domains.telegram import sender

        await sender.send_to_user(
            db,
            user_id=event.user_id,
            event_type=event.event_type,
            title=event.title,
            body=event.body,
            reply_markup=markup,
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
