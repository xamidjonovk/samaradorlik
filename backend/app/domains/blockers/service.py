"""Blocker domain service — pause/resolve mechanics.

Per TASK_FLOW.md §2.2 + §6 the task-level "blocked" condition rides on the
BLOCKED TaskFlag (set by the API caller alongside `start_pause`), NOT on
Task.status — the canonical state machine never enters/exits BLOCKED. This
helper only manages the deadline-pause clock.
"""
from datetime import datetime, timezone

from app.domains.blockers.models import Blocker
from app.domains.tasks.models import Task


def start_pause(blocker: Blocker, task: Task, *, now: datetime) -> None:
    """Pause the task's deadline clock at `now`."""
    blocker.paused_at = now
    task.deadline_paused_at = now


def finish_resolve(blocker: Blocker, task: Task | None, resolver_id, *, now: datetime) -> int:
    """Close the blocker, fold paused span into the task, return paused minutes."""
    blocker.resolver_id = resolver_id
    blocker.resolved_at = now
    paused = 0
    if blocker.paused_at:
        paused = int((now - blocker.paused_at).total_seconds() / 60)
        blocker.paused_minutes = paused
        if task is not None:
            task.total_paused_minutes += paused
            task.deadline_paused_at = None
    return paused


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
