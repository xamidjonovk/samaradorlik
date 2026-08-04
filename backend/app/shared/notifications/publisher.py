"""Tiny in-process registry: domains emit, notifications domain consumes."""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.notifications.events import NotificationEvent

logger = logging.getLogger(__name__)

NotificationHandler = Callable[[AsyncSession, NotificationEvent], Awaitable[None]]

_handlers: list[NotificationHandler] = []


def register_handler(handler: NotificationHandler) -> None:
    """Attach a consumer. Idempotent on identity so re-imports are safe."""
    if handler not in _handlers:
        _handlers.append(handler)


def reset_handlers() -> None:
    """Test hook — clear registered handlers."""
    _handlers.clear()


async def publish(db: AsyncSession, event: NotificationEvent) -> None:
    """Dispatch the event to every registered consumer in registration order.

    No-op when no consumer is registered (e.g. unit tests that do not wire
    notifications). Handler exceptions are not swallowed — the request
    handler that emitted the event sees them, matching the prior inline
    db.add + kafka publish behavior.
    """
    if not _handlers:
        logger.debug(
            "notification publish ignored (no handler) event=%s user=%s",
            event.event_type,
            event.user_id,
        )
        return

    # Har bir consumer ISHGA TUSHADI, keyin birinchi xato qayta koʻtariladi.
    # Ilgari birinchi xato qolganlarini to'sib qo'yardi: Kafka yoki Celery
    # broker bir lahzaga yiqilsa, undan keyin turgan Telegram fan-out umuman
    # ishlamasdi va xodim yangi topshiriq haqida xabar olmay qolardi. Chaqiruvchi
    # baribir xatoni ko'radi — faqat endi u boshqa kanallarni o'chirmaydi.
    first_error: BaseException | None = None
    for handler in _handlers:
        try:
            await handler(db, event)
        except Exception as exc:  # noqa: BLE001 — birinchisi pastda qayta ko'tariladi
            logger.warning(
                "notification handler failed handler=%s event=%s user=%s",
                getattr(handler, "__module__", handler),
                event.event_type,
                event.user_id,
                exc_info=True,
            )
            if first_error is None:
                first_error = exc
    if first_error is not None:
        raise first_error
