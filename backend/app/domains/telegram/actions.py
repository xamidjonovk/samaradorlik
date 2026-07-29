"""Bot → backend action layer (samaradorlik-0z6.2 .. 0z6.5).

Every Telegram action is executed by calling the *same* function the web API
routes to, with the resolved Telegram user passed as `current_user`. Those
handlers are plain async functions whose FastAPI `Depends(...)` defaults are
only bound when FastAPI itself invokes them — calling them directly with
explicit `db=` / `current_user=` arguments runs the identical body, so every
permission check, STATUS_TRANSITIONS guard, audit-log write, notification
fan-out and Kafka publish happens exactly once and exactly as on the web.

Reimplementing any of that here would create a second, drifting copy of the
task rules and turn the bot into an RBAC bypass surface. The spec forbids
both, so this module deliberately contains no business logic — it translates
`HTTPException` into `ActionError`, which the bot renders as a reply.
"""
from __future__ import annotations

import logging
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import STATUS_TRANSITIONS, Task, TaskStatus
from app.domains.tasks.schemas import (
    TaskApprovalAction,
    TaskResponseCreate,
    TaskStatusUpdate,
)
from app.domains.users.models import User

logger = logging.getLogger(__name__)


class ActionError(Exception):
    """A backend rejection worth showing the user (403/404/400 and friends)."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _as_action_error(exc: HTTPException) -> ActionError:
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return ActionError(exc.status_code, detail)


async def load_task(db: AsyncSession, task_id: uuid.UUID) -> Task | None:
    """Fetch a task with the relations the bot's renderers touch."""
    result = await db.execute(
        select(Task)
        .options(selectinload(Task.assignees), selectinload(Task.creator))
        .where(Task.id == task_id)
    )
    return result.scalar_one_or_none()


def allowed_status_targets(task: Task) -> list[TaskStatus]:
    """Transitions the bot offers as buttons.

    Sourced from STATUS_TRANSITIONS so the buttons can never drift from the
    state machine. Narrowed to the two executor moves in scope — CANCELLED is
    a manager action that belongs on the web UI, not a one-tap bot button.
    """
    offered = {TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW}
    return [s for s in STATUS_TRANSITIONS.get(task.status, []) if s in offered]


async def move_status(
    db: AsyncSession,
    *,
    user: User,
    task_id: uuid.UUID,
    target: TaskStatus,
) -> Task:
    """ASSIGNED→IN_PROGRESS / IN_PROGRESS→IN_REVIEW as `user`.

    Delegates wholly to the web handler, including its multi-executor
    short-circuit (pushing to review while peers are unfinished self-completes
    the caller and leaves the task IN_PROGRESS — not an error).
    """
    try:
        await tasks_api.update_status(
            task_id=task_id,
            body=TaskStatusUpdate(status=target),
            db=db,
            current_user=user,
        )
    except HTTPException as exc:
        raise _as_action_error(exc) from exc

    task = await load_task(db, task_id)
    if task is None:  # pragma: no cover — handler would have raised 404
        raise ActionError(404, "Topshiriq topilmadi")
    return task


async def submit_response(
    db: AsyncSession,
    *,
    user: User,
    task_id: uuid.UUID,
    comment: str | None,
    attachment_ids: list[uuid.UUID],
) -> uuid.UUID:
    """Create a TaskResponse as `user`; returns the new response id.

    Reuses the web handler, so relevance analysis (samaradorlik-6fo) is
    enqueued and the ancestor-chain notifications fire exactly as they do for
    a web submission.
    """
    try:
        body = TaskResponseCreate(comment=comment, attachment_ids=attachment_ids)
    except ValueError as exc:
        # Empty submissions are rejected by the schema validator, not the route.
        raise ActionError(400, str(exc)) from exc

    try:
        out = await tasks_api.create_task_response(
            task_id=task_id, body=body, db=db, current_user=user
        )
    except HTTPException as exc:
        raise _as_action_error(exc) from exc
    return out.id


async def approve(
    db: AsyncSession, *, user: User, task_id: uuid.UUID, reason: str | None = None
) -> None:
    """Record an APPROVED decision as `user` (reviewer perms enforced within)."""
    try:
        await tasks_api.approve_task(
            task_id=task_id,
            body=TaskApprovalAction(reason=reason),
            db=db,
            current_user=user,
        )
    except HTTPException as exc:
        raise _as_action_error(exc) from exc


async def reject(
    db: AsyncSession, *, user: User, task_id: uuid.UUID, reason: str
) -> None:
    """Record a REJECTED decision as `user`; reverts the task to IN_PROGRESS."""
    try:
        await tasks_api.reject_task(
            task_id=task_id,
            body=TaskApprovalAction(reason=reason),
            db=db,
            current_user=user,
        )
    except HTTPException as exc:
        raise _as_action_error(exc) from exc
