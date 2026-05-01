"""Dependency LOCKED state + cascade cancel (projects-1k2 / TASK_FLOW.md §11)."""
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
from app.domains.tasks import dependencies as dependency_svc
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskDependency,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    rahbar_id = uuid.uuid4()
    creator_id = uuid.uuid4()
    e1 = uuid.uuid4()
    e2 = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"r_{rahbar_id.hex[:6]}", id=rahbar_id, email=f"r_{rahbar_id.hex[:6]}@t.test",
                 full_name="Rahbar", hashed_password="x", role=Role.RAHBAR, score=0, is_active=True),
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"e1_{e1.hex[:6]}", id=e1, email=f"e1_{e1.hex[:6]}@t.test",
                 full_name="Exec1", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"e2_{e2.hex[:6]}", id=e2, email=f"e2_{e2.hex[:6]}@t.test",
                 full_name="Exec2", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.commit()
    yield {"rahbar": rahbar_id, "creator": creator_id, "e1": e1, "e2": e2}
    async with AsyncSessionLocal() as db:
        all_uids = [rahbar_id, creator_id, e1, e2]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(all_uids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskDependency).where(TaskDependency.task_id == tid))
            await db.execute(delete(TaskDependency).where(TaskDependency.depends_on_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def patched(monkeypatch):
    pushes: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: pushes.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tasks_api, "publish_task_created", AsyncMock(return_value=None))
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", AsyncMock(return_value=None))
    monkeypatch.setattr(tasks_api, "publish_task_cancelled", AsyncMock(return_value=None))
    monkeypatch.setattr(dependency_svc, "publish_task_cancelled", AsyncMock(return_value=None))
    monkeypatch.setattr(dependency_svc, "publish_task_status_changed", AsyncMock(return_value=None))
    return {"pushes": pushes}


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _seed_task(creator_id, status: TaskStatus, assignees: list[uuid.UUID] | None = None) -> uuid.UUID:
    tid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(id=tid, title=f"t-{tid.hex[:6]}", creator_id=creator_id, status=status))
        await db.flush()
        for uid in (assignees or []):
            db.add(TaskAssignee(task_id=tid, user_id=uid, status=TaskStatus.ASSIGNED))
        await db.commit()
    return tid


async def _add_dep(task_id: uuid.UUID, parent_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        db.add(TaskDependency(task_id=task_id, depends_on_id=parent_id))
        await db.commit()


async def _get_user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _status(tid: uuid.UUID) -> TaskStatus:
    async with AsyncSessionLocal() as db:
        t = await db.get(Task, tid)
        return t.status


# -- creation gate -----------------------------------------------------------


async def test_create_task_with_incomplete_parent_starts_locked(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS)
    creator = await _get_user(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "child",
                "assignee_ids": [str(actors["e1"])],
                "depends_on_ids": [str(parent)],
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["status"] == "locked"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_create_task_with_completed_parent_starts_assigned(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.COMPLETED)
    creator = await _get_user(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "child",
                "assignee_ids": [str(actors["e1"])],
                "depends_on_ids": [str(parent)],
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["status"] == "assigned"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


# -- locked transition gate --------------------------------------------------


async def test_locked_task_cannot_transition_via_status_endpoint(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS)
    child = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e1"]])
    await _add_dep(child, parent)

    creator = await _get_user(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{child}/status", json={"status": "in_progress"}
        )
        assert r.status_code == 400
        assert "not allowed" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


# -- unlock on parent COMPLETED ---------------------------------------------


async def test_parent_completion_unlocks_child(actors, patched):
    creator = await _get_user(actors["creator"])
    parent = await _seed_task(actors["creator"], TaskStatus.IN_REVIEW, [actors["e1"]])
    child = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e2"]])
    await _add_dep(child, parent)

    # Mark sole parent executor as COMPLETED so the IN_REVIEW gate is satisfied.
    async with AsyncSessionLocal() as db:
        ta = await db.execute(
            select(TaskAssignee).where(TaskAssignee.task_id == parent)
        )
        ta.scalar_one().status = TaskStatus.COMPLETED
        await db.commit()

    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{parent}/status", json={"status": "completed"}
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert await _status(child) == TaskStatus.ASSIGNED


async def test_child_stays_locked_when_other_parent_incomplete(actors, patched):
    creator = await _get_user(actors["creator"])
    p1 = await _seed_task(actors["creator"], TaskStatus.IN_REVIEW, [actors["e1"]])
    p2 = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e2"]])
    child = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e2"]])
    await _add_dep(child, p1)
    await _add_dep(child, p2)

    async with AsyncSessionLocal() as db:
        ta = await db.execute(
            select(TaskAssignee).where(TaskAssignee.task_id == p1)
        )
        ta.scalar_one().status = TaskStatus.COMPLETED
        await db.commit()

    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{p1}/status", json={"status": "completed"}
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert await _status(child) == TaskStatus.LOCKED


# -- cascade cancel ----------------------------------------------------------


async def test_parent_cancel_cascades_to_descendants(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e1"]])
    mid = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e2"]])
    leaf = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e1"]])
    await _add_dep(mid, parent)
    await _add_dep(leaf, mid)

    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{parent}/cancel",
            json={"reason": "scope rolled back"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert await _status(parent) == TaskStatus.CANCELLED
    assert await _status(mid) == TaskStatus.CANCELLED
    assert await _status(leaf) == TaskStatus.CANCELLED

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Task).where(Task.id.in_([mid, leaf]))
        )
        for t in rows.scalars().all():
            assert t.cancellation_reason == "parent cancelled"
            assert t.cancelled_by == actors["rahbar"]


async def test_cascade_skips_already_completed_descendants(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e1"]])
    finished_child = await _seed_task(actors["creator"], TaskStatus.COMPLETED, [actors["e2"]])
    await _add_dep(finished_child, parent)

    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{parent}/cancel", json={"reason": "stop"}
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert await _status(finished_child) == TaskStatus.COMPLETED


# -- cascade preview (dx7) ---------------------------------------------------


async def test_cascade_preview_lists_non_terminal_descendants(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e1"]])
    mid = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e2"]])
    leaf = await _seed_task(actors["creator"], TaskStatus.LOCKED, [actors["e1"]])
    done = await _seed_task(actors["creator"], TaskStatus.COMPLETED, [actors["e2"]])
    await _add_dep(mid, parent)
    await _add_dep(leaf, mid)
    await _add_dep(done, parent)

    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.get(f"/v1/tasks/{parent}/cascade-preview")
        assert r.status_code == 200, r.text
        body = r.json()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    ids = {item["id"] for item in body}
    assert ids == {str(mid), str(leaf)}
    assert all("title" in i and "status" in i for i in body)


async def test_cascade_preview_forbidden_for_non_canceller(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e1"]])
    executor = await _get_user(actors["e1"])
    client = await _client_for(executor)
    try:
        r = await client.get(f"/v1/tasks/{parent}/cascade-preview")
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_cascade_preview_empty_when_no_dependents(actors, patched):
    parent = await _seed_task(actors["creator"], TaskStatus.IN_PROGRESS, [actors["e1"]])
    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.get(f"/v1/tasks/{parent}/cascade-preview")
        assert r.status_code == 200
        assert r.json() == []
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
