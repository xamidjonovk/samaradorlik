"""Multi-executor aggregation gate (projects-c5t / TASK_FLOW.md §5)."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.tasks import api as tasks_api
from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    creator_id = uuid.uuid4()
    e1_id = uuid.uuid4()
    e2_id = uuid.uuid4()
    e3_id = uuid.uuid4()
    outsider_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"e1_{e1_id.hex[:6]}", id=e1_id, email=f"e1_{e1_id.hex[:6]}@t.test",
                 full_name="Exec1", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"e2_{e2_id.hex[:6]}", id=e2_id, email=f"e2_{e2_id.hex[:6]}@t.test",
                 full_name="Exec2", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"e3_{e3_id.hex[:6]}", id=e3_id, email=f"e3_{e3_id.hex[:6]}@t.test",
                 full_name="Exec3", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"o_{outsider_id.hex[:6]}", id=outsider_id, email=f"o_{outsider_id.hex[:6]}@t.test",
                 full_name="Outsider", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.commit()
    yield {
        "creator": creator_id,
        "e1": e1_id, "e2": e2_id, "e3": e3_id,
        "outsider": outsider_id,
    }
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, e1_id, e2_id, e3_id, outsider_id]
        await db.execute(delete(NotificationSendLog).where(NotificationSendLog.recipient_user_id.in_(all_uids)))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def stubs(monkeypatch):
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: None,
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", AsyncMock(return_value=None))


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _make_task(actors, exec_states: dict[str, TaskStatus]) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="agg",
            creator_id=actors["creator"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        for key, st in exec_states.items():
            db.add(TaskAssignee(task_id=task_id, user_id=actors[key], status=st))
        await db.commit()
    return task_id


async def test_review_noop_when_any_executor_not_done(actors, stubs):
    # New contract (TASK_FLOW.md §5): pushing → in_review while a peer is still
    # working is NOT an error. The caller self-completes (if they are an
    # executor); the task stays IN_PROGRESS until the last executor finishes.
    # Here the caller is the creator (not an executor) so nothing self-completes
    # and the task simply remains IN_PROGRESS with a 200 response.
    task_id = await _make_task(actors, {
        "e1": TaskStatus.COMPLETED,
        "e2": TaskStatus.IN_PROGRESS,
    })
    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_progress"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_review_allowed_when_all_executors_done(actors, stubs):
    task_id = await _make_task(actors, {
        "e1": TaskStatus.COMPLETED,
        "e2": TaskStatus.COMPLETED,
    })
    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_review"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_executor_self_update_marks_done(actors, stubs):
    task_id = await _make_task(actors, {
        "e1": TaskStatus.IN_PROGRESS,
        "e2": TaskStatus.IN_PROGRESS,
    })
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "completed"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        e1_row = next(a for a in body["assignees"] if a["user_id"] == str(actors["e1"]))
        assert e1_row["status"] == "completed"
        assert e1_row["completed_at"] is not None
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_executor_cannot_update_other_executor(actors, stubs):
    task_id = await _make_task(actors, {
        "e1": TaskStatus.IN_PROGRESS,
        "e2": TaskStatus.IN_PROGRESS,
    })
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e2']}/status",
            json={"status": "completed"},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_outsider_cannot_update(actors, stubs):
    task_id = await _make_task(actors, {"e1": TaskStatus.IN_PROGRESS})
    outsider = await _get(actors["outsider"])
    client = await _client_for(outsider)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "completed"},
        )
        # outsider is not the target executor, creator, or admin → 403
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_blocked_executor_sets_blocked_flag(actors, stubs):
    task_id = await _make_task(actors, {
        "e1": TaskStatus.IN_PROGRESS,
        "e2": TaskStatus.IN_PROGRESS,
    })
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "blocked"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.BLOCKED) is True


async def test_clearing_last_blocked_clears_flag(actors, stubs):
    task_id = await _make_task(actors, {
        "e1": TaskStatus.BLOCKED,
        "e2": TaskStatus.IN_PROGRESS,
    })
    # Pre-seed BLOCKED flag the way recompute would have set it
    async with AsyncSessionLocal() as db:
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.BLOCKED)
        await db.commit()

    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "in_progress"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.BLOCKED) is False


async def test_invalid_per_executor_status_rejected(actors, stubs):
    task_id = await _make_task(actors, {"e1": TaskStatus.IN_PROGRESS})
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "in_review"},  # not a per-executor state
        )
        assert r.status_code == 422
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_can_update_assignee(actors, stubs):
    task_id = await _make_task(actors, {"e1": TaskStatus.IN_PROGRESS})
    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/assignees/{actors['e1']}/status",
            json={"status": "completed"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_sole_executor_can_move_to_in_review_without_self_complete(actors, stubs):
    """Single executor pushes IN_PROGRESS → IN_REVIEW in one call.

    Per-executor row is implicitly flipped to COMPLETED so the §5 gate
    passes. Reproduces projects-tg50.
    """
    task_id = await _make_task(actors, {"e1": TaskStatus.IN_PROGRESS})
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "in_review"
        e1_row = next(a for a in body["assignees"] if a["user_id"] == str(actors["e1"]))
        assert e1_row["status"] == "completed"
        assert e1_row["completed_at"] is not None
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_multi_executor_selfcompletes_but_stays_in_progress(actors, stubs):
    """Caller self-completes but peer is still IN_PROGRESS — TASK_FLOW.md §5:
    no error, task stays IN_PROGRESS until the last executor finishes."""
    task_id = await _make_task(actors, {
        "e1": TaskStatus.IN_PROGRESS,
        "e2": TaskStatus.IN_PROGRESS,
    })
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "in_progress"
        e1_row = next(a for a in body["assignees"] if a["user_id"] == str(actors["e1"]))
        assert e1_row["status"] == "completed"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_last_executor_unblocks_in_review(actors, stubs):
    """Peer already COMPLETED, caller still IN_PROGRESS — auto-complete + transition succeeds."""
    task_id = await _make_task(actors, {
        "e1": TaskStatus.IN_PROGRESS,
        "e2": TaskStatus.COMPLETED,
    })
    e1 = await _get(actors["e1"])
    client = await _client_for(e1)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "in_review"
        e1_row = next(a for a in body["assignees"] if a["user_id"] == str(actors["e1"]))
        assert e1_row["status"] == "completed"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
