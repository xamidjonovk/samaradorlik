"""Blocker domain service — state transitions for the blocker pause/resolve flow."""
from datetime import datetime, timezone

from app.domains.blockers.models import Blocker
from app.domains.tasks.models import Task, TaskStatus


def start_pause(blocker: Blocker, task: Task, *, now: datetime) -> None:
    """Mark task as blocked and pause its deadline at `now`."""
    blocker.paused_at = now
    task.status = TaskStatus.BLOCKER
    task.deadline_paused_at = now


def finish_resolve(blocker: Blocker, task: Task | None, resolver_id, *, now: datetime) -> int:
    """Close out the blocker, fold its paused span into the task, return paused minutes added."""
    blocker.resolver_id = resolver_id
    blocker.resolved_at = now
    paused = 0
    if blocker.paused_at:
        paused = int((now - blocker.paused_at).total_seconds() / 60)
        blocker.paused_minutes = paused
        if task is not None:
            task.total_paused_minutes += paused
            task.deadline_paused_at = None
            task.status = TaskStatus.IN_PROGRESS
    return paused


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
