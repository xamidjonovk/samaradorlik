"""FCM sender service (projects-07i).

send_to_user: lookup NotificationPolicy for event_type, skip if disabled, honor
quiet hours (delayed via Celery eta), multicast to all active device_tokens,
apply policy fields (priority / ttl / android channel / APNs interruption
level), and soft-delete tokens FCM reports as unregistered / invalid.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.device_token import DeviceToken, DevicePlatform
from app.models.notification_policy import (
    IOSInterruptionLevel,
    NotificationPolicy,
    PushPriority,
)
from app.models.notification_send_log import (
    NotificationSendLog,
    NotificationSendOutcome,
    NotificationSendSource,
)
from app.models.user_notification_prefs import UserNotificationPrefs

logger = logging.getLogger(__name__)

_TZ = ZoneInfo("Asia/Tashkent")
_firebase_ready: bool | None = None


def _ensure_firebase() -> bool:
    """Init firebase-admin once from FIREBASE_CREDENTIALS_JSON. Idempotent.

    Returns False when credentials are absent (local/dev) — callers should
    treat this as a no-op send.
    """
    global _firebase_ready
    if _firebase_ready is not None:
        return _firebase_ready

    if not settings.FIREBASE_CREDENTIALS_JSON:
        _firebase_ready = False
        return False

    try:
        import os

        import firebase_admin
        from firebase_admin import credentials

        raw = settings.FIREBASE_CREDENTIALS_JSON.strip()
        if raw.startswith("{"):
            cert = credentials.Certificate(json.loads(raw))
        elif os.path.isfile(raw):
            cert = credentials.Certificate(raw)
        else:
            logger.error(
                "FIREBASE_CREDENTIALS_JSON is neither JSON content nor an "
                "existing file path: %r",
                raw[:120],
            )
            _firebase_ready = False
            return False

        if not firebase_admin._apps:
            firebase_admin.initialize_app(cert)
        _firebase_ready = True
    except Exception as e:
        logger.error("firebase-admin init failed: %s", e)
        _firebase_ready = False
    return _firebase_ready


def _in_quiet_hours(now_hour: int, start: int, end: int) -> bool:
    """Inclusive-start / exclusive-end, with wrap (22→7 covers 22,23,0..6)."""
    if start == end:
        return False
    if start < end:
        return start <= now_hour < end
    return now_hour >= start or now_hour < end


def _quiet_hours_delay(now: datetime, start: int, end: int) -> timedelta:
    """Seconds until the quiet-hours window ends (end hour, :00, local time)."""
    local = now.astimezone(_TZ)
    target = local.replace(hour=end, minute=0, second=0, microsecond=0)
    if target <= local:
        target = target + timedelta(days=1)
    return target - local


async def _load_user_prefs(
    db: AsyncSession, user_id: uuid.UUID
) -> UserNotificationPrefs | None:
    return await db.get(UserNotificationPrefs, user_id)


async def _load_policy(db: AsyncSession, event_type: str) -> NotificationPolicy | None:
    res = await db.execute(
        select(NotificationPolicy).where(NotificationPolicy.event_type == event_type)
    )
    return res.scalar_one_or_none()


async def _active_tokens(db: AsyncSession, user_id: uuid.UUID) -> list[DeviceToken]:
    res = await db.execute(
        select(DeviceToken).where(
            DeviceToken.user_id == user_id,
            DeviceToken.revoked_at.is_(None),
        )
    )
    return list(res.scalars().all())


async def _revoke_token(db: AsyncSession, token_id: uuid.UUID) -> None:
    dev = await db.get(DeviceToken, token_id)
    if dev and dev.revoked_at is None:
        dev.revoked_at = datetime.now(timezone.utc)


def _android_sound_stem(filename: str) -> str:
    """Strip extension for Android FCM payload (res/raw lookup uses stem only)."""
    return filename.rsplit(".", 1)[0] if "." in filename else filename


def _build_message(policy: NotificationPolicy, title: str, body: str, data: dict):
    """Build a firebase_admin.messaging.MulticastMessage with policy applied."""
    from firebase_admin import messaging

    priority_map = {
        PushPriority.HIGH: "high",
        PushPriority.NORMAL: "normal",
        PushPriority.LOW: "normal",  # FCM only supports high/normal
    }
    sound_file = settings.PUSH_SOUND_FILENAME
    android = messaging.AndroidConfig(
        priority=priority_map[policy.priority],
        ttl=timedelta(seconds=policy.ttl_seconds),
        notification=messaging.AndroidNotification(
            title=title,
            body=body,
            channel_id=policy.android_channel_id,
            # Bundled via expo-notifications plugin → res/raw/<stem>.wav.
            # FCM only uses this on pre-Oreo; Oreo+ takes sound from channel.
            sound=_android_sound_stem(sound_file),
        ),
    )

    apns_priority = "10" if policy.priority == PushPriority.HIGH else "5"
    aps = messaging.Aps(
        alert=messaging.ApsAlert(title=title, body=body),
        sound=sound_file,
        mutable_content=True,
    )
    apns = messaging.APNSConfig(
        headers={
            "apns-push-type": "alert",
            "apns-priority": apns_priority,
            "apns-expiration": str(int(policy.ttl_seconds)),
        },
        payload=messaging.APNSPayload(
            aps=aps,
            **{"interruption-level": policy.ios_interruption_level.value},
        ),
    )

    # Stringify data — FCM requires string values
    str_data = {k: str(v) for k, v in (data or {}).items()}
    str_data["event_type"] = policy.event_type

    return messaging.MulticastMessage(
        tokens=[],  # caller fills in
        data=str_data,
        notification=messaging.Notification(title=title, body=body),
        android=android,
        apns=apns,
    )


def _is_unregistered(exc) -> bool:
    """True if FCM error means the token is dead and should be revoked."""
    from firebase_admin import messaging, exceptions as fb_exceptions

    if isinstance(exc, messaging.UnregisteredError):
        return True
    code = getattr(exc, "code", None)
    if code in ("UNREGISTERED", "INVALID_ARGUMENT", "NOT_FOUND"):
        return True
    if isinstance(exc, fb_exceptions.InvalidArgumentError):
        return True
    return False


async def _write_send_log(
    db: AsyncSession,
    *,
    event_type: str,
    source: NotificationSendSource,
    sender_id: uuid.UUID | None,
    recipient_user_id: uuid.UUID,
    recipient_count: int = 0,
    success_count: int = 0,
    failed_count: int = 0,
    revoked_count: int = 0,
    outcome: NotificationSendOutcome,
    skip_reason: str | None = None,
    delayed_seconds: int | None = None,
    error_summary: str | None = None,
) -> None:
    """Persist one audit row per send_to_user call.

    Best-effort: log failures here must not break send. Caller commits.
    """
    try:
        db.add(
            NotificationSendLog(
                event_type=event_type,
                source=source,
                sender_id=sender_id,
                recipient_user_id=recipient_user_id,
                recipient_count=recipient_count,
                success_count=success_count,
                failed_count=failed_count,
                revoked_count=revoked_count,
                outcome=outcome,
                skip_reason=skip_reason,
                delayed_seconds=delayed_seconds,
                error_summary=(error_summary or None) and error_summary[:512],
            )
        )
        await db.commit()
    except Exception:
        logger.exception(
            "notification_send_log write failed user=%s event=%s",
            recipient_user_id,
            event_type,
        )
        await db.rollback()


async def send_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    event_type: str,
    title: str,
    body: str,
    data: dict | None = None,
    skip_quiet_hours: bool = False,
    source: NotificationSendSource = NotificationSendSource.SYSTEM,
    sender_id: uuid.UUID | None = None,
) -> dict:
    """Multicast a push to every active device token of `user_id`.

    Returns a small result dict so callers/Celery can log outcome:
        {"skipped": bool, "reason"?: str, "delayed_seconds"?: int,
         "sent": int, "failed": int, "revoked": int}
    """
    data = data or {}

    policy = await _load_policy(db, event_type)
    if policy is None:
        # Unknown event_type — deliver with defaults rather than drop silently.
        # Transient instance: set each attr explicitly since SQLAlchemy column
        # defaults only fire on flush.
        policy = NotificationPolicy(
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

    if not policy.enabled:
        await _write_send_log(
            db,
            event_type=event_type,
            source=source,
            sender_id=sender_id,
            recipient_user_id=user_id,
            outcome=NotificationSendOutcome.SKIPPED,
            skip_reason="policy_disabled",
        )
        return {"skipped": True, "reason": "policy_disabled"}

    prefs = await _load_user_prefs(db, user_id)
    if prefs is not None and event_type in (prefs.muted_events or []):
        await _write_send_log(
            db,
            event_type=event_type,
            source=source,
            sender_id=sender_id,
            recipient_user_id=user_id,
            outcome=NotificationSendOutcome.SKIPPED,
            skip_reason="user_muted",
        )
        return {"skipped": True, "reason": "user_muted"}

    now = datetime.now(timezone.utc)
    if not skip_quiet_hours:
        local_hour = now.astimezone(_TZ).hour
        # Collect currently-active quiet windows from policy + user prefs.
        # Each active window contributes its own delay (time until its end);
        # we wait until the LATEST of them so neither side wakes the user.
        candidates: list[timedelta] = []
        if (
            policy.quiet_hours_respect
            and policy.quiet_hours_start is not None
            and policy.quiet_hours_end is not None
            and _in_quiet_hours(
                local_hour, policy.quiet_hours_start, policy.quiet_hours_end
            )
        ):
            candidates.append(
                _quiet_hours_delay(now, policy.quiet_hours_start, policy.quiet_hours_end)
            )
        if (
            prefs is not None
            and prefs.quiet_start is not None
            and prefs.quiet_end is not None
            and _in_quiet_hours(local_hour, prefs.quiet_start, prefs.quiet_end)
        ):
            candidates.append(
                _quiet_hours_delay(now, prefs.quiet_start, prefs.quiet_end)
            )
        if candidates:
            delay = max(candidates)
            from app.celery.tasks.push import send_push_task

            send_push_task.apply_async(
                kwargs={
                    "user_id": str(user_id),
                    "event_type": event_type,
                    "title": title,
                    "body": body,
                    "data": data,
                    "_bypass_quiet_hours": True,
                    "source": source.value,
                    "sender_id": str(sender_id) if sender_id else None,
                },
                eta=now + delay,
            )
            delayed_s = int(delay.total_seconds())
            await _write_send_log(
                db,
                event_type=event_type,
                source=source,
                sender_id=sender_id,
                recipient_user_id=user_id,
                outcome=NotificationSendOutcome.SKIPPED,
                skip_reason="quiet_hours",
                delayed_seconds=delayed_s,
            )
            return {
                "skipped": True,
                "reason": "quiet_hours",
                "delayed_seconds": delayed_s,
            }

    tokens = await _active_tokens(db, user_id)
    if not tokens:
        await _write_send_log(
            db,
            event_type=event_type,
            source=source,
            sender_id=sender_id,
            recipient_user_id=user_id,
            outcome=NotificationSendOutcome.NO_DEVICES,
            skip_reason="no_devices",
        )
        return {"skipped": True, "reason": "no_devices"}

    if not _ensure_firebase():
        logger.info("FCM not configured; skipping send to user=%s event=%s", user_id, event_type)
        await _write_send_log(
            db,
            event_type=event_type,
            source=source,
            sender_id=sender_id,
            recipient_user_id=user_id,
            recipient_count=len(tokens),
            outcome=NotificationSendOutcome.SKIPPED,
            skip_reason="fcm_not_configured",
        )
        return {"skipped": True, "reason": "fcm_not_configured"}

    from firebase_admin import messaging

    msg = _build_message(policy, title, body, data)
    msg.tokens = [t.fcm_token for t in tokens]

    ios_count = sum(1 for t in tokens if t.platform == DevicePlatform.IOS)
    android_count = len(tokens) - ios_count
    logger.info(
        "FCM multicast user=%s event=%s android=%d ios=%d sound=%s",
        user_id,
        event_type,
        android_count,
        ios_count,
        settings.PUSH_SOUND_FILENAME,
    )

    try:
        batch = messaging.send_each_for_multicast(msg)
    except Exception as exc:
        logger.exception("FCM multicast failed user=%s event=%s", user_id, event_type)
        await _write_send_log(
            db,
            event_type=event_type,
            source=source,
            sender_id=sender_id,
            recipient_user_id=user_id,
            recipient_count=len(tokens),
            failed_count=len(tokens),
            outcome=NotificationSendOutcome.FAILED,
            error_summary=str(exc),
        )
        raise

    sent = 0
    failed = 0
    revoked = 0
    last_err: str | None = None
    for tok, resp in zip(tokens, batch.responses):
        if resp.success:
            sent += 1
            continue
        failed += 1
        exc = resp.exception
        if exc is not None:
            last_err = f"{type(exc).__name__}: {exc}"
        logger.warning(
            "FCM send failure user=%s token=%s err=%s", user_id, tok.id, exc
        )
        if exc is not None and _is_unregistered(exc):
            await _revoke_token(db, tok.id)
            revoked += 1

    if revoked:
        await db.commit()

    if failed == 0:
        outcome = NotificationSendOutcome.SENT
    elif sent > 0:
        outcome = NotificationSendOutcome.PARTIAL
    else:
        outcome = NotificationSendOutcome.FAILED

    await _write_send_log(
        db,
        event_type=event_type,
        source=source,
        sender_id=sender_id,
        recipient_user_id=user_id,
        recipient_count=len(tokens),
        success_count=sent,
        failed_count=failed,
        revoked_count=revoked,
        outcome=outcome,
        error_summary=last_err,
    )

    return {"skipped": False, "sent": sent, "failed": failed, "revoked": revoked}


def enqueue_push(
    *,
    user_id: uuid.UUID | str,
    event_type: str,
    title: str,
    body: str,
    data: dict | None = None,
    source: NotificationSendSource | str = NotificationSendSource.SYSTEM,
    sender_id: uuid.UUID | str | None = None,
) -> None:
    """Fire-and-forget hook from notification-creating code paths.

    Imports the Celery task lazily so importers don't pull celery at request
    time (circular avoidance + keeps hot path thin).
    """
    from app.celery.tasks.push import send_push_task

    src_value = source.value if isinstance(source, NotificationSendSource) else str(source)
    send_push_task.delay(
        user_id=str(user_id),
        event_type=event_type,
        title=title,
        body=body,
        data=data or {},
        source=src_value,
        sender_id=str(sender_id) if sender_id else None,
    )
