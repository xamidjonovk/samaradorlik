"""Notification delivery policy resolution.

Pure decision layer: given an event_type + user, decide whether to send,
defer, or skip — without touching FCM. Service module composes these calls
around the actual delivery.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notifications.models import (
    IOSInterruptionLevel,
    NotificationPolicy,
    PushPriority,
    UserNotificationPrefs,
)


_TZ = ZoneInfo("Asia/Tashkent")


def default_policy(event_type: str) -> NotificationPolicy:
    """Transient instance with deliver-by-default settings.

    Used when an unknown event_type has no admin-defined policy row — we
    deliver rather than drop silently. Set each attr explicitly since
    SQLAlchemy column defaults only fire on flush.
    """
    return NotificationPolicy(
        event_type=event_type,
        enabled=True,
        priority=PushPriority.NORMAL,
        ttl_seconds=86400,
        android_channel_id=None,
        ios_interruption_level=IOSInterruptionLevel.ACTIVE,
        require_biometric_unlock=False,
        quiet_hours_start=None,
        quiet_hours_end=None,
        quiet_hours_respect=True,
    )


def in_quiet_hours(now_hour: int, start: int, end: int) -> bool:
    """Inclusive-start / exclusive-end, with wrap (22→7 covers 22,23,0..6)."""
    if start == end:
        return False
    if start < end:
        return start <= now_hour < end
    return now_hour >= start or now_hour < end


def quiet_hours_delay(now: datetime, start: int, end: int) -> timedelta:
    """Seconds until the quiet-hours window ends (end hour, :00, local time)."""
    local = now.astimezone(_TZ)
    target = local.replace(hour=end, minute=0, second=0, microsecond=0)
    if target <= local:
        target = target + timedelta(days=1)
    return target - local


async def load_user_prefs(
    db: AsyncSession, user_id: uuid.UUID
) -> UserNotificationPrefs | None:
    return await db.get(UserNotificationPrefs, user_id)


async def load_policy(db: AsyncSession, event_type: str) -> NotificationPolicy | None:
    res = await db.execute(
        select(NotificationPolicy).where(NotificationPolicy.event_type == event_type)
    )
    return res.scalar_one_or_none()


def collect_quiet_delays(
    now: datetime,
    policy: NotificationPolicy,
    prefs: UserNotificationPrefs | None,
) -> list[timedelta]:
    """Active quiet-hours windows (admin policy + user prefs) at `now`.

    Each active window contributes its own delay (time until its end). Caller
    waits until the LATEST so neither side wakes the user.
    """
    local_hour = now.astimezone(_TZ).hour
    candidates: list[timedelta] = []
    if (
        policy.quiet_hours_respect
        and policy.quiet_hours_start is not None
        and policy.quiet_hours_end is not None
        and in_quiet_hours(local_hour, policy.quiet_hours_start, policy.quiet_hours_end)
    ):
        candidates.append(
            quiet_hours_delay(now, policy.quiet_hours_start, policy.quiet_hours_end)
        )
    if (
        prefs is not None
        and prefs.quiet_start is not None
        and prefs.quiet_end is not None
        and in_quiet_hours(local_hour, prefs.quiet_start, prefs.quiet_end)
    ):
        candidates.append(
            quiet_hours_delay(now, prefs.quiet_start, prefs.quiet_end)
        )
    return candidates
