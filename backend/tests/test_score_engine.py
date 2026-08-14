"""Score engine alignment with TASK_FLOW.md §13 (projects-8pq).

Cases verified:
- Valid blocker → neutral (no penalty even when overdue)
- Reassignment → no penalty transfer (executors added after deadline excluded)
- Cancelled → tracked ScoreHistory (default neutral, configurable)
- On-time completion → positive (regression)
- Late penalty buckets still applied when no valid blocker
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.blockers.models import Blocker, BlockerStatus, BlockerType
from app.domains.tasks import events as task_events
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
from app.domains.users.models import ScoreHistory, User
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


async def test_score_consumer_limits_poll_batch_and_allows_long_processing(monkeypatch):
    """Sekin score yozuvlari consumer guruhini rebalance qilmasligi kerak."""
    captured: dict = {}

    class FakeConsumer:
        def __init__(self, *_topics, **kwargs):
            captured.update(kwargs)

        async def start(self):
            return None

        async def stop(self):
            return None

        def __aiter__(self):
            return self

        async def __anext__(self):
            raise StopAsyncIteration

    monkeypatch.setattr(task_events, "AIOKafkaConsumer", FakeConsumer)

    await task_events.run_score_consumer()

    assert captured["max_poll_records"] == task_events._SCORE_MAX_POLL_RECORDS
    assert captured["max_poll_interval_ms"] == task_events._SCORE_MAX_POLL_INTERVAL_MS


async def _mk_user(role=Role.XODIM) -> uuid.UUID:
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(User(username=f"sc_{uid.hex[:8]}", id=uid, email=f"sc_{uid.hex[:8]}@t.test",
            full_name=f"SC {uid.hex[:6]}", hashed_password="x",
            role=role, score=0, is_active=True,
        ))
        await db.commit()
    return uid


async def _mk_task(*, creator_id, deadline, assignees: list[tuple[uuid.UUID, datetime]]) -> uuid.UUID:
    """assignees: list of (user_id, assigned_at)."""
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=tid, title="score-test",
            creator_id=creator_id, deadline=deadline,
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        for uid, at in assignees:
            db.add(TaskAssignee(
                task_id=tid, user_id=uid,
                assigned_at=at, status=TaskStatus.IN_PROGRESS,
            ))
        await db.commit()
    return tid


async def _cleanup(*user_ids: uuid.UUID, task_ids: list[uuid.UUID] | None = None):
    async with AsyncSessionLocal() as db:
        for tid in (task_ids or []):
            await db.execute(delete(Blocker).where(Blocker.task_id == tid))
            await db.execute(delete(ScoreHistory).where(ScoreHistory.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(ScoreHistory).where(ScoreHistory.user_id.in_(user_ids)))
        await db.execute(delete(User).where(User.id.in_(user_ids)))
        await db.commit()


async def _score(uid: uuid.UUID) -> int:
    async with AsyncSessionLocal() as db:
        u = await db.get(User, uid)
        return u.score


async def _history_count(uid: uuid.UUID, task_id: uuid.UUID) -> int:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ScoreHistory).where(
                ScoreHistory.user_id == uid,
                ScoreHistory.task_id == task_id,
            )
        )
        return len(rows.scalars().all())


# --- overdue: valid blocker = neutral ---------------------------------------


async def test_overdue_skipped_when_valid_blocker_acknowledged():
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) - timedelta(days=2)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, deadline - timedelta(days=1))],
    )
    async with AsyncSessionLocal() as db:
        db.add(Blocker(
            task_id=tid, reporter_id=exec_user,
            type=BlockerType.TECHNICAL, description="srv down",
            status=BlockerStatus.ACKNOWLEDGED, paused_minutes=180,
        ))
        await db.commit()

    await task_events._handle_overdue({
        "task_id": str(tid),
        "overdue_minutes": 2 * 24 * 60,
        "assignee_ids": [str(exec_user)],
    })

    assert await _score(exec_user) == 0
    assert await _history_count(exec_user, tid) == 0
    await _cleanup(creator, exec_user, task_ids=[tid])


async def test_overdue_open_blocker_does_not_count_as_valid():
    """OPEN blocker (just claimed, not acknowledged) doesn't grant neutral."""
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) - timedelta(days=1)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, deadline - timedelta(days=1))],
    )
    async with AsyncSessionLocal() as db:
        db.add(Blocker(
            task_id=tid, reporter_id=exec_user,
            type=BlockerType.TECHNICAL, description="claim",
            status=BlockerStatus.OPEN, paused_minutes=0,
        ))
        await db.commit()

    await task_events._handle_overdue({
        "task_id": str(tid),
        "overdue_minutes": 24 * 60,
        "assignee_ids": [str(exec_user)],
    })

    assert await _score(exec_user) == max(0, settings.SCORE_LATE_1_3)
    assert await _history_count(exec_user, tid) == 1
    await _cleanup(creator, exec_user, task_ids=[tid])


# --- overdue: no penalty transfer on reassignment ---------------------------


async def test_overdue_skips_executor_added_after_deadline():
    """New executor reassigned after deadline shouldn't inherit penalty."""
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    old_exec = await _mk_user()
    new_exec = await _mk_user()
    deadline = datetime.now(timezone.utc) - timedelta(days=2)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[
            (old_exec, deadline - timedelta(days=2)),  # before deadline
            (new_exec, deadline + timedelta(hours=6)),  # AFTER deadline
        ],
    )

    await task_events._handle_overdue({
        "task_id": str(tid),
        "overdue_minutes": 2 * 24 * 60,
        "assignee_ids": [str(old_exec), str(new_exec)],
    })

    assert await _history_count(old_exec, tid) == 1
    assert await _history_count(new_exec, tid) == 0
    await _cleanup(creator, old_exec, new_exec, task_ids=[tid])


async def test_overdue_late_buckets():
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) - timedelta(days=10)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, deadline - timedelta(days=1))],
    )

    await task_events._handle_overdue({
        "task_id": str(tid),
        "overdue_minutes": 10 * 24 * 60,
        "assignee_ids": [str(exec_user)],
    })

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ScoreHistory).where(ScoreHistory.task_id == tid)
        )
        hist = rows.scalars().all()
    assert len(hist) == 1
    assert hist[0].delta == settings.SCORE_LATE_7_PLUS
    await _cleanup(creator, exec_user, task_ids=[tid])


# --- cancellation: tracked, default neutral ---------------------------------


async def test_cancelled_writes_neutral_history_row():
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) + timedelta(days=3)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, datetime.now(timezone.utc))],
    )

    await task_events._handle_cancelled({
        "task_id": str(tid),
        "assignee_ids": [str(exec_user)],
    })

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ScoreHistory).where(ScoreHistory.task_id == tid)
        )
        hist = rows.scalars().all()
    assert len(hist) == 1
    assert hist[0].delta == settings.SCORE_CANCELLED  # default 0
    assert "bekor" in hist[0].reason.lower()
    await _cleanup(creator, exec_user, task_ids=[tid])


async def test_cancelled_with_negative_delta(monkeypatch):
    monkeypatch.setattr(settings, "SCORE_CANCELLED", -3)
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) + timedelta(days=3)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, datetime.now(timezone.utc))],
    )

    await task_events._handle_cancelled({
        "task_id": str(tid),
        "assignee_ids": [str(exec_user)],
    })

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ScoreHistory).where(ScoreHistory.task_id == tid)
        )
        hist = rows.scalars().all()
    assert len(hist) == 1
    assert hist[0].delta == -3
    await _cleanup(creator, exec_user, task_ids=[tid])


# --- on-time completion regression ------------------------------------------


async def test_on_time_completion_awards_positive():
    creator = await _mk_user(Role.BOLIM_BOSHLIGHI)
    exec_user = await _mk_user()
    deadline = datetime.now(timezone.utc) + timedelta(days=2)
    tid = await _mk_task(
        creator_id=creator, deadline=deadline,
        assignees=[(exec_user, datetime.now(timezone.utc))],
    )

    await task_events._handle_status_changed({
        "task_id": str(tid),
        "new_status": "completed",
    })

    assert await _score(exec_user) == settings.SCORE_ON_TIME
    await _cleanup(creator, exec_user, task_ids=[tid])
