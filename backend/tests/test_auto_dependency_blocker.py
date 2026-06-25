"""Auto DEPENDENCY_OVERDUE blocker on subtask deadline expiry (projects-zin / TASK_FLOW.md §6)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.celery.tasks import deadline_check
from app.domains.audit.models import AuditLog
from app.domains.blockers import service as blocker_svc
from app.domains.blockers.models import Blocker, BlockerStatus, BlockerType
from app.domains.tasks import flags as flag_svc
from app.shared import task_flow
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskDependency,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    creator = uuid.uuid4()
    exec_user = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"adb_c_{creator.hex[:6]}", id=creator, email=f"adb_c_{creator.hex[:6]}@t.test",
                 full_name="ADBcreator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, is_active=True),
            User(username=f"adb_e_{exec_user.hex[:6]}", id=exec_user, email=f"adb_e_{exec_user.hex[:6]}@t.test",
                 full_name="ADBexec", hashed_password="x", role=Role.XODIM, is_active=True),
        ])
        await db.commit()
    yield {"creator": creator, "exec": exec_user}
    async with AsyncSessionLocal() as db:
        uids = [creator, exec_user]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator))
        for (tid,) in rows.all():
            await db.execute(delete(Blocker).where(Blocker.task_id == tid))
            await db.execute(delete(Blocker).where(Blocker.source_task_id == tid))
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(delete(TaskDependency).where(TaskDependency.task_id == tid))
            await db.execute(delete(TaskDependency).where(TaskDependency.depends_on_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.commit()


async def _mk_pair(actors, *, parent_status=TaskStatus.IN_PROGRESS, dependent_status=TaskStatus.LOCKED, parent_deadline=None, dependent_deadline=None):
    parent_id = uuid.uuid4()
    dep_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=parent_id, title="parent",
            creator_id=actors["creator"],
            deadline=parent_deadline,
            status=parent_status,
        ))
        db.add(Task(
            id=dep_id, title="dependent",
            creator_id=actors["creator"],
            deadline=dependent_deadline,
            status=dependent_status,
        ))
        await db.flush()
        db.add(TaskDependency(task_id=dep_id, depends_on_id=parent_id))
        db.add(TaskAssignee(task_id=dep_id, user_id=actors["exec"], status=dependent_status))
        await db.commit()
    return parent_id, dep_id


# --- scanner creates auto blocker ------------------------------------------


async def test_scanner_creates_auto_blocker_on_dependent(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish_blocker_created",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(actors, parent_deadline=past)

    await deadline_check._do_check_overdue()

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Blocker).where(Blocker.task_id == dep_id)
        )
        blockers = rows.scalars().all()
        assert len(blockers) == 1
        b = blockers[0]
        assert b.type == BlockerType.DEPENDENCY_OVERDUE
        assert b.status == BlockerStatus.ACKNOWLEDGED
        assert b.reporter_id is None
        assert b.source_task_id == parent_id

        dep = await db.get(Task, dep_id)
        assert dep.deadline_paused_at is not None
        assert await flag_svc.has_flag(db, dep_id, TaskFlagType.BLOCKED) is True


async def test_scanner_idempotent_no_duplicate_auto_blocker(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish_blocker_created",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(actors, parent_deadline=past)

    await deadline_check._do_check_overdue()
    await deadline_check._do_check_overdue()

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Blocker).where(
                Blocker.task_id == dep_id,
                Blocker.source_task_id == parent_id,
            )
        )
        assert len(rows.scalars().all()) == 1


async def test_scanner_skips_terminal_dependent(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish_blocker_created",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(
        actors, parent_deadline=past, dependent_status=TaskStatus.CANCELLED
    )

    await deadline_check._do_check_overdue()

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Blocker).where(Blocker.source_task_id == parent_id)
        )
        assert rows.scalars().all() == []


# --- resolution on parent COMPLETED ----------------------------------------


async def test_parent_completed_resolves_auto_blocker(actors):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(actors, parent_deadline=past)

    async with AsyncSessionLocal() as db:
        parent = await db.get(Task, parent_id)
        await blocker_svc.auto_block_dependents_for_overdue_parent(db, parent)
        await db.commit()

    async with AsyncSessionLocal() as db:
        await task_flow.resolve_dependency_blockers_for(
            db, parent_id, resolver_id=actors["creator"]
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Blocker).where(Blocker.source_task_id == parent_id)
        )
        blockers = rows.scalars().all()
        assert len(blockers) == 1
        assert blockers[0].status == BlockerStatus.RESOLVED
        assert blockers[0].resolved_at is not None

        dep = await db.get(Task, dep_id)
        assert dep.deadline_paused_at is None
        assert await flag_svc.has_flag(db, dep_id, TaskFlagType.BLOCKED) is False


async def test_resolve_keeps_blocked_flag_when_other_blocker_active(actors):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(actors, parent_deadline=past)

    # Auto-blocker first
    async with AsyncSessionLocal() as db:
        parent = await db.get(Task, parent_id)
        await blocker_svc.auto_block_dependents_for_overdue_parent(db, parent)
        # plus a manual blocker (still pausing)
        manual = Blocker(
            task_id=dep_id, reporter_id=actors["exec"],
            type=BlockerType.TECHNICAL, description="manual",
            status=BlockerStatus.OPEN,
            paused_at=datetime.now(timezone.utc),
        )
        db.add(manual)
        await db.commit()

    # Resolve auto blocker only
    async with AsyncSessionLocal() as db:
        await task_flow.resolve_dependency_blockers_for(
            db, parent_id, resolver_id=actors["creator"]
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        # BLOCKED flag must remain — manual is still pausing.
        assert await flag_svc.has_flag(db, dep_id, TaskFlagType.BLOCKED) is True


# --- helper-level idempotency for auto creation ----------------------------


async def test_auto_block_helper_skips_when_already_blocked(actors):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    parent_id, dep_id = await _mk_pair(actors, parent_deadline=past)

    async with AsyncSessionLocal() as db:
        parent = await db.get(Task, parent_id)
        first = await blocker_svc.auto_block_dependents_for_overdue_parent(db, parent)
        await db.commit()
        assert len(first) == 1

    async with AsyncSessionLocal() as db:
        parent = await db.get(Task, parent_id)
        again = await blocker_svc.auto_block_dependents_for_overdue_parent(db, parent)
        await db.commit()
        assert again == []
