"""Celery wrappers for FCM fanout (projects-07i).

Runs `services.push.send_to_user` inside a fresh event loop so it can be
called as a Celery task. Autoretry on transient FCM 5xx only — hard errors
(InvalidArgument, Unregistered) are already handled token-by-token inside
`send_to_user`, so the whole batch should not be retried for those.
"""
from __future__ import annotations

import logging
import uuid

from celery import shared_task
from celery.exceptions import Ignore
from app.shared.celery.asyncio_runner import run_async

logger = logging.getLogger(__name__)


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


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
            return await push_svc.send_to_user(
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
    finally:
        await engine.dispose()
