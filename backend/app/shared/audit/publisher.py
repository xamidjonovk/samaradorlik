"""Tiny in-process registry: domains emit, audit domain consumes."""
from __future__ import annotations

import logging
from typing import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.audit.events import AuditEvent

logger = logging.getLogger(__name__)

AuditHandler = Callable[[AsyncSession, AuditEvent], Awaitable[None]]

_handlers: list[AuditHandler] = []


def register_handler(handler: AuditHandler) -> None:
    """Attach a consumer. Idempotent on identity so re-imports are safe."""
    if handler not in _handlers:
        _handlers.append(handler)


def reset_handlers() -> None:
    """Test hook — clear registered handlers."""
    _handlers.clear()


async def publish(db: AsyncSession, event: AuditEvent) -> None:
    """Dispatch the event to every registered consumer in registration order.

    No-op when no consumer is registered (e.g. unit tests that do not wire
    audit). Handler exceptions are not swallowed — the caller that emitted
    the event sees them, matching the prior inline `db.add(AuditLog(...))`
    behavior where a malformed row would surface at flush time.
    """
    if not _handlers:
        logger.debug(
            "audit publish ignored (no handler) action=%s entity=%s/%s",
            event.action,
            event.entity_type,
            event.entity_id,
        )
        return
    for handler in _handlers:
        await handler(db, event)
