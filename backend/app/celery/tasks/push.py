"""Celery wrappers for FCM fanout (projects-07i).

Runs `services.push.send_to_user` inside a fresh event loop so it can be
called as a Celery task. Autoretry on transient FCM 5xx only — hard errors
(InvalidArgument, Unregistered) are already handled token-by-token inside
`send_to_user`, so the whole batch should not be retried for those.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

from celery import shared_task
from celery.exceptions import Ignore

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


def _retryable_exceptions() -> tuple:
    """Collect firebase-admin exception classes considered transient.

    Imported lazily so workers without firebase-admin credentials can still
    load this module at startup.
    """
    try:
        from firebase_admin import exceptions as fb_exc

        return (
            fb_exc.InternalError,
            fb_exc.UnavailableError,
            fb_exc.DeadlineExceededError,
        )
    except Exception:
        return tuple()


@shared_task(
    name="app.celery.tasks.push.send_push_task",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=3,
)
def send_push_task(
    self,
    user_id: str,
    event_type: str,
    title: str,
    body: str,
    data: dict | None = None,
    _bypass_quiet_hours: bool = False,
    source: str | None = None,
    sender_id: str | None = None,
    _telegram_mirrored: bool = False,
):
    try:
        return _run_async(
            _do_send(
                user_id=uuid.UUID(user_id),
                event_type=event_type,
                title=title,
                body=body,
                data=data or {},
                bypass_quiet_hours=_bypass_quiet_hours,
                source=source,
                sender_id=uuid.UUID(sender_id) if sender_id else None,
                telegram_mirrored=_telegram_mirrored,
            )
        )
    except Exception as exc:
        # Only retry transient FCM errors; treat everything else as terminal
        # so we don't loop on misconfig, bad payloads, etc.
        if isinstance(exc, _retryable_exceptions()):
            raise
        logger.exception(
            "send_push_task terminal failure user=%s event=%s", user_id, event_type
        )
        raise Ignore()


async def _do_send(
    *,
    user_id: uuid.UUID,
    event_type: str,
    title: str,
    body: str,
    data: dict,
    bypass_quiet_hours: bool,
    source: str | None,
    sender_id: uuid.UUID | None,
    telegram_mirrored: bool = False,
):
    # Celery prefork + fresh asyncio loop per task means the module-level
    # engine's asyncpg pool is pinned to the wrong loop. Build a task-local
    # engine with NullPool so each invocation owns its connection lifecycle.
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.shared.core.config import settings
    from app.domains.notifications.models import NotificationSendSource
    from app.domains.notifications import service as push_svc

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        src = NotificationSendSource.SYSTEM
        if source:
            try:
                src = NotificationSendSource(source)
            except ValueError:
                src = NotificationSendSource.SYSTEM
        async with Session() as db:
            result = await push_svc.send_to_user(
                db,
                user_id=user_id,
                event_type=event_type,
                title=title,
                body=body,
                data=data,
                skip_quiet_hours=bypass_quiet_hours,
                source=src,
                sender_id=sender_id,
            )
            if not telegram_mirrored:
                await _mirror_to_telegram(
                    db,
                    user_id=user_id,
                    event_type=event_type,
                    title=title,
                    body=body,
                    data=data,
                    sender_id=sender_id,
                    source=src.value,
                )
            return result
    finally:
        await engine.dispose()


async def _mirror_to_telegram(
    db,
    *,
    user_id: uuid.UUID,
    event_type: str,
    title: str,
    body: str,
    data: dict,
    sender_id: uuid.UUID | None,
    source: str,
) -> None:
    """Also deliver this notification over Telegram.

    Request-path notifications reach Telegram through
    `shared.notifications.publisher`, which the telegram domain subscribes to
    on import. Scheduled ones do not: Celery beat calls `enqueue_push`, which
    lands here and historically ended at FCM — so the deadline reminders (48h,
    24h, 2h, 1h, 30m) were the one family of notifications that never appeared
    in the chat. This closes that gap at the single point both paths share.

    The Telegram consumer re-applies policy, per-user mutes, quiet hours and
    the channel toggle itself, so nothing is duplicated here — and it swallows
    its own failures, so a Telegram outage cannot fail the push task.

    `notif_type` is derived from the event key (`task.deadline_2h` →
    `deadline_2h`) because the push contract carries only `event_type`; the
    consumer treats an unrecognised value as "not opted out", which is the same
    default a missing preference row gets.
    """
    from app.domains.telegram import consumer as tg_consumer
    from app.shared.notifications.events import NotificationEvent

    try:
        await tg_consumer._handle(
            db,
            NotificationEvent(
                user_id=user_id,
                notif_type=event_type.split(".", 1)[-1],
                event_type=event_type,
                title=title,
                body=body,
                data=data or {},
                sender_id=sender_id,
                source=source,
            ),
        )
    except Exception:  # noqa: BLE001 — mirroring must never fail the push task
        logger.warning(
            "telegram mirror failed user=%s event=%s", user_id, event_type, exc_info=True
        )
