# -*- coding: utf-8 -*-
"""Real-time nudges for the `Ko'rib chiqish` badge.

Reuses the WebSocket registry every other domain uses
(`app.shared.kafka.ws_client.broadcast_to_user`) and the generic client-side
`WsEvent = {event, data}` envelope, so no new transport, no new event plumbing
and no polling loop is introduced.

The payload carries no count: the badge asks the server for the authoritative
number. These events only say "something changed, refetch now", which keeps
two open tabs consistent without either of them trusting a pushed integer.

Failure here is always swallowed by the caller — a missed nudge costs a few
seconds of staleness; it must never break a submission or a routing.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User
from app.shared.core.rbac import ROLE_PERMISSIONS, Permission, Role
from app.shared.kafka.ws_client import broadcast_to_user

logger = logging.getLogger(__name__)

DRAFT_CREATED = "assistant.draft.created"
DRAFT_CHANGED = "assistant.draft.changed"
DRAFT_ROUTED = "assistant.draft.routed"


def _reviewer_roles() -> list[Role]:
    """Roles that statically carry `candidate:read`.

    A per-user permission lookup would mean walking every account on each
    submission. The badge value itself is server-computed and every client
    also refetches on window focus, so a user holding the permission through
    a bespoke grant still sees a correct count within one refresh — they just
    miss the instant nudge.
    """
    # Role members, not their string values — `User.role` is a native SQLAlchemy
    # Enum column, so it compares against the enum, not against raw text.
    return [
        role
        for role, perms in ROLE_PERMISSIONS.items()
        if Permission.CANDIDATE_READ in perms
    ]


async def notify_reviewers(db: AsyncSession, event: str, data: dict | None = None) -> None:
    """Tell every reviewer's open tab that the pending queue moved."""
    try:
        roles = _reviewer_roles()
        if not roles:
            return
        rows = (
            await db.execute(
                select(User.id).where(
                    User.role.in_(roles),
                    User.is_active == True,  # noqa: E712 — SQLAlchemy boolean column
                    User.deleted_at.is_(None),
                )
            )
        ).all()
        message = {"event": event, "data": data or {}}
        for (user_id,) in rows:
            await broadcast_to_user(str(user_id), message)
    except Exception:  # noqa: BLE001 — a missed nudge must never break the request
        logger.exception("assistant: reviewer notification failed for %s", event)
