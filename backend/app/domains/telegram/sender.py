"""Telegram delivery channel (samaradorlik-0z6.1 / TGP2-1).

The FCM sender in `notifications.service.send_to_user` owns push delivery; this
is the sibling for `NotificationChannel.TELEGRAM`. It reuses the *same* policy
layer (admin `NotificationPolicy`, per-user mutes, quiet hours) so a user who
silenced an event type is silenced on every channel, not just push.

Differences from the FCM path, both deliberate:
  - recipients are resolved from `users.telegram_user_id`, so unlinked users
    are skipped rather than treated as an error;
  - quiet hours *skip* rather than defer. The push path re-enqueues through
    Celery with an eta; Telegram messages carry inline action buttons whose
    task state would likely be stale hours later, so a deferred send would
    surface buttons that no longer apply.

Send failures are swallowed and reported in the result dict: a notification
fan-out must never fail the transaction that produced it.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.policy import (
    collect_quiet_delays,
    default_policy,
    load_policy,
    load_user_prefs,
)
from app.domains.users.models import User
from app.shared.core.config import settings

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

#: Telegram rejects sendMessage bodies over 4096 UTF-16 code units.
MAX_MESSAGE_CHARS = 4096


async def _chat_id_for(db: AsyncSession, user_id: uuid.UUID) -> int | None:
    """Telegram chat id for `user_id`, or None when unlinked/inactive.

    For private chats the chat id equals the user id, which is what the
    linking handshake stored.
    """
    result = await db.execute(
        select(User.telegram_user_id).where(
            User.id == user_id,
            User.is_active == True,  # noqa: E712 — SQL boolean, not identity
            User.deleted_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def _post_message(
    chat_id: int, text: str, reply_markup: dict | None
) -> None:
    payload: dict[str, object] = {"chat_id": chat_id, "text": text}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            f"{API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage", json=payload
        )
        r.raise_for_status()


def _render(title: str, body: str) -> str:
    """One message from a notification's title+body, truncated to the API cap."""
    text = f"{title}\n\n{body}" if body else title
    if len(text) > MAX_MESSAGE_CHARS:
        text = text[: MAX_MESSAGE_CHARS - 1] + "…"
    return text


async def send_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    event_type: str,
    title: str,
    body: str,
    reply_markup: dict | None = None,
    skip_quiet_hours: bool = False,
) -> dict:
    """Deliver one notification to `user_id` over Telegram.

    Returns `{"skipped": bool, "reason"?: str, "sent"?: bool}` mirroring the
    FCM sender's shape so fan-out callers can treat both channels alike.
    """
    if not settings.TELEGRAM_BOT_TOKEN:
        return {"skipped": True, "reason": "telegram_not_configured"}

    policy = await load_policy(db, event_type) or default_policy(event_type)
    if not policy.enabled:
        return {"skipped": True, "reason": "policy_disabled"}

    prefs = await load_user_prefs(db, user_id)
    if prefs is not None and event_type in (prefs.muted_events or []):
        return {"skipped": True, "reason": "user_muted"}

    if not skip_quiet_hours:
        # Skip rather than defer — see module docstring.
        if collect_quiet_delays(datetime.now(timezone.utc), policy, prefs):
            return {"skipped": True, "reason": "quiet_hours"}

    chat_id = await _chat_id_for(db, user_id)
    if chat_id is None:
        return {"skipped": True, "reason": "not_linked"}

    try:
        await _post_message(chat_id, _render(title, body), reply_markup)
    except Exception as exc:  # noqa: BLE001 — delivery must not break callers
        logger.warning(
            "telegram send failed user=%s event=%s: %s", user_id, event_type, exc
        )
        return {"skipped": False, "sent": False, "error": str(exc)}

    return {"skipped": False, "sent": True}
