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
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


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
):
    from app.db.session import AsyncSessionLocal
    from app.services import push as push_svc

    async with AsyncSessionLocal() as db:
        return await push_svc.send_to_user(
            db,
            user_id=user_id,
            event_type=event_type,
            title=title,
            body=body,
            data=data,
            skip_quiet_hours=bypass_quiet_hours,
        )
