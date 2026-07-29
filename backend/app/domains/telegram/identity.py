"""Telegram → platform user resolution (samaradorlik-0z6.1 / TGP2-1).

Phase 1 bound `users.telegram_user_id` during the linking handshake. Phase 2
turns Telegram into a task surface, so every inbound bot action must first
answer "which platform user is this?" before any service call runs.

The resolved `User` is the same ORM row the web request path loads via
`get_current_user`, which is what lets the bot reuse the existing permission
checks and service functions verbatim instead of re-implementing RBAC.

Deliberately narrow: resolution only. Permission evaluation lives in
`permissions.py` so this module stays free of RBAC imports.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User

logger = logging.getLogger(__name__)


class NotLinked(Exception):
    """No active platform user owns this Telegram account.

    The bot renders this as a prompt to run the linking flow rather than an
    error, so it carries the offending id for logging only.
    """

    def __init__(self, telegram_user_id: int) -> None:
        super().__init__(f"Telegram user {telegram_user_id} is not linked")
        self.telegram_user_id = telegram_user_id


async def resolve_telegram_user(db: AsyncSession, telegram_user_id: int) -> User:
    """Return the active platform `User` bound to `telegram_user_id`.

    Mirrors the filters `get_current_user` applies (active, not soft-deleted),
    so a deactivated account cannot keep acting through Telegram after losing
    web access. Raises `NotLinked` when there is no such user.
    """
    result = await db.execute(
        select(User).where(
            User.telegram_user_id == telegram_user_id,
            User.is_active == True,  # noqa: E712 — SQL boolean, not identity
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise NotLinked(telegram_user_id)
    return user


async def find_telegram_user(db: AsyncSession, telegram_user_id: int) -> User | None:
    """Non-raising variant for callers that treat "unlinked" as a normal case."""
    try:
        return await resolve_telegram_user(db, telegram_user_id)
    except NotLinked:
        return None
