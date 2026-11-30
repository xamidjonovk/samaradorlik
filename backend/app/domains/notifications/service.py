"""FCM sender service.

send_to_user: lookup NotificationPolicy for event_type, skip if disabled,
honor quiet hours (delayed via Celery eta), multicast to all active
device_tokens, apply policy fields (priority / ttl / android channel / APNs
interruption level), and soft-delete tokens FCM reports as unregistered /
invalid. Each return path persists a NotificationSendLog row.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.core.config import settings
from app.domains.notifications.models import (
    DevicePlatform,
    DeviceToken,
    NotificationPolicy,
    NotificationSendLog,
    NotificationSendOutcome,
    NotificationSendSource,
    PushPriority,
)
from app.domains.notifications.policy import (
    collect_quiet_delays,
    default_policy,
    load_policy,
    load_user_prefs,
)

logger = logging.getLogger(__name__)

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
    # Android: data-only payload. With a notification block set, FCM auto-
    # displays the tray entry AND skips onMessageReceived when the app is
    # backgrounded/swipe-killed — the in-app cache write never runs and the
    # bell badge stays frozen until the next foreground fetch. Data-only +
    # priority=high forces FCM to wake the app for every delivery so the
    # client owns both the Room write and the tray post (single source of
    # truth, no double-displays). Title/body/channel are forwarded inside
    # `str_data` below.
    android = messaging.AndroidConfig(
        priority=priority_map[policy.priority],
        ttl=timedelta(seconds=policy.ttl_seconds),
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
    # Forward render fields inside data so the Android client can build the
    # tray notification itself (matches the data-only AndroidConfig above).
    # Falls through to the existing Kotlin lookup:
    #   message.notification?.title ?: data["title"]
    str_data.setdefault("title", title)
    str_data.setdefault("body", body)
    if policy.android_channel_id:
        str_data.setdefault("android_channel_id", policy.android_channel_id)
    str_data.setdefault("android_sound", _android_sound_stem(sound_file))

    # iOS keeps the apns.alert path so the system continues to render
    # natively there — Android-side the top-level notification block is
    # intentionally dropped for the same reason as AndroidConfig.notification.
    return messaging.MulticastMessage(
        tokens=[],  # caller fills in
        data=str_data,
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

    policy = await load_policy(db, event_type)
    if policy is None:
        # Unknown event_type — deliver with defaults rather than drop silently.
        policy = default_policy(event_type)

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

    prefs = await load_user_prefs(db, user_id)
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
        candidates = collect_quiet_delays(now, policy, prefs)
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
    telegram_mirrored: bool = False,
) -> None:
    """Fire-and-forget hook from notification-creating code paths.

    Imports the Celery task lazily so importers don't pull celery at request
    time (circular avoidance + keeps hot path thin).

    `telegram_mirrored` says "this event already reached Telegram". Only the
    shared-publisher bridge sets it, because the telegram domain subscribes to
    that publisher directly; every other caller (scheduled reminders,
    escalation and overdue sweeps, broadcasts) reaches the push task without
    passing through the publisher, so the push task is where their Telegram
    copy is produced. Getting this wrong is visible: a False here on the
    publisher path means every user receives each notification twice.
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
        _telegram_mirrored=telegram_mirrored,
    )
