"""Task sub-state flag service (projects-fyl / TASK_FLOW.md §2.2)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete

import app.main as app_main  # noqa: F401  — register ORM
from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import (
    Task,
    TaskFlag,
    TaskFlagType,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def task_and_user():
    user_id = uuid.uuid4()
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=user_id,
                username=f"flag_{user_id.hex[:6]}",
                email=f"flag_{user_id.hex[:6]}@t.test",
                full_name="Flag User",
                hashed_password="x",
                role=Role.RAHBAR,
                score=0,
            )
        )
        db.add(
            Task(
                id=task_id,
                title="flag test",
                type=TaskType.SIMPLE,
                priority=TaskPriority.MEDIUM,
                status=TaskStatus.IN_PROGRESS,
                creator_id=user_id,
            )
        )
        await db.commit()
    yield task_id, user_id
    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskFlag).where(TaskFlag.task_id == task_id))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()


async def test_set_then_has_then_clear(task_and_user):
    task_id, user_id = task_and_user
    async with AsyncSessionLocal() as db:
        f = await flag_svc.set_flag(
            db,
            task_id=task_id,
            flag_type=TaskFlagType.DELAYED,
            set_by=user_id,
            reason="deadline missed",
        )
        await db.commit()
        assert f.id is not None
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is True
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.BLOCKED) is False

        cleared = await flag_svc.clear_flag(
            db, task_id=task_id, flag_type=TaskFlagType.DELAYED, resolved_by=user_id
        )
        await db.commit()
        assert cleared is True
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is False


async def test_set_is_idempotent(task_and_user):
    task_id, user_id = task_and_user
    async with AsyncSessionLocal() as db:
        a = await flag_svc.set_flag(
            db, task_id=task_id, flag_type=TaskFlagType.BLOCKED, set_by=user_id
        )
        await db.commit()
        b = await flag_svc.set_flag(
            db,
            task_id=task_id,
            flag_type=TaskFlagType.BLOCKED,
            set_by=user_id,
            reason="late reason",
        )
        await db.commit()
        assert a.id == b.id
        assert b.reason == "late reason"  # filled in on second call


async def test_multiple_flags_coexist(task_and_user):
    task_id, user_id = task_and_user
    async with AsyncSessionLocal() as db:
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.DELAYED)
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.BLOCKED)
        await flag_svc.set_flag(
            db, task_id=task_id, flag_type=TaskFlagType.ESCALATED
        )
        await db.commit()
        active = set(await flag_svc.get_active_flags(db, task_id))
        assert active == {
            TaskFlagType.DELAYED,
            TaskFlagType.BLOCKED,
            TaskFlagType.ESCALATED,
        }


async def test_clear_when_not_set_returns_false(task_and_user):
    task_id, _ = task_and_user
    async with AsyncSessionLocal() as db:
        ok = await flag_svc.clear_flag(
            db, task_id=task_id, flag_type=TaskFlagType.ESCALATED
        )
        assert ok is False


async def test_resolved_flag_then_re_set_creates_new_row(task_and_user):
    """Once cleared, setting again must succeed (partial unique allows it)."""
    task_id, user_id = task_and_user
    async with AsyncSessionLocal() as db:
        first = await flag_svc.set_flag(
            db, task_id=task_id, flag_type=TaskFlagType.DELAYED, set_by=user_id
        )
        await db.commit()
        await flag_svc.clear_flag(
            db, task_id=task_id, flag_type=TaskFlagType.DELAYED, resolved_by=user_id
        )
        await db.commit()
        second = await flag_svc.set_flag(
            db, task_id=task_id, flag_type=TaskFlagType.DELAYED, set_by=user_id
        )
        await db.commit()
        assert second.id != first.id
