"""Task creation from chat — a three-step draft (samaradorlik: bot menu).

The web form has a dozen fields; a chat cannot ask for a dozen fields without
becoming an interrogation. So the bot collects the three that have no safe
default — title, assignee, deadline — and lets the backend fill the rest from
`TaskCreate`'s own defaults (SIMPLE type, MEDIUM priority, no tags).

Like every other bot action, creation goes through `tasks_api.create_task` with
the resolved Telegram user as `current_user`. That is what keeps the TASK_CREATE
permission, the task-flow assignment policy, the workload warnings and the
assignment notification identical to a task created on the web — including the
Telegram notification the new assignee receives moments later.

The assignee list is `virtual_office.membership.assignable_members`, the same
set the Virtual Office screen offers, so the bot cannot propose someone the
policy would reject at submit time.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.permissions import service as perm_service
from app.domains.tasks import api as tasks_api
from app.domains.tasks.schemas import TaskCreate
from app.domains.telegram.actions import ActionError
from app.domains.users.models import User
from app.domains.virtual_office import membership
from app.shared.core.config import settings
from app.shared.core.rbac import Permission

logger = logging.getLogger(__name__)

#: Assignee buttons per draft. Enough for a department, small enough that the
#: keyboard stays scrollable rather than becoming a wall.
MAX_MEMBERS = 20

STEP_TITLE = "title"
STEP_ASSIGNEE = "assignee"
STEP_DEADLINE = "deadline"


@dataclass
class Draft:
    """One in-flight task, keyed by chat id in `bot._drafts`.

    Ephemeral by design, exactly like the other bot state: after a restart the
    user taps "➕ Yangi topshiriq" again. Nothing here is worth persisting —
    an abandoned draft has no effect on the platform.
    """

    step: str = STEP_TITLE
    title: str | None = None
    #: (user_id, full_name) snapshot taken when the keyboard was rendered. The
    #: buttons address members by list index, so the snapshot is what makes an
    #: index meaningful when the tap arrives.
    members: list[tuple[uuid.UUID, str]] = field(default_factory=list)
    assignee_id: uuid.UUID | None = None


async def can_create(db: AsyncSession, user: User) -> bool:
    """True when `user` holds TASK_CREATE — the gate on root-task creation.

    Used only to decide whether the menu shows the button; `create` re-runs the
    real check through the API handler regardless.
    """
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        return await perm_service.has_permission(
            user, Permission.TASK_CREATE, db=db, redis=redis
        )
    finally:
        try:
            await redis.aclose()
        except Exception:  # noqa: BLE001 — close failure must not block the flow
            logger.debug("redis close failed", exc_info=True)


async def assignable(db: AsyncSession, user: User) -> list[User]:
    members = await membership.assignable_members(db, user)
    return sorted(members, key=lambda m: (m.full_name or ""))[:MAX_MEMBERS]


def deadline_from_hours(hours: int, now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) + timedelta(hours=hours)


async def create(
    db: AsyncSession,
    *,
    user: User,
    title: str,
    assignee_id: uuid.UUID,
    deadline: datetime,
) -> uuid.UUID:
    """Create the task as `user`; returns the new task id.

    Translates the API handler's `HTTPException` into `ActionError` so the bot
    renders the backend's own refusal text (permission denied, locked assignee,
    task-flow violation) instead of a generic failure.
    """
    try:
        body = TaskCreate(title=title, assignee_ids=[assignee_id], deadline=deadline)
    except ValueError as exc:
        raise ActionError(422, str(exc)) from exc

    try:
        out = await tasks_api.create_task(body=body, db=db, current_user=user)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        raise ActionError(exc.status_code, detail) from exc
    return out.id
