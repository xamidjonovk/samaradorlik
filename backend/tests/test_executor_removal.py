"""Executor removal request workflow (projects-9id / TASK_FLOW.md §8)."""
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
from app.domains.tasks.models import (
    ExecutorRemovalRequest,
    ExecutorRemovalRequestStatus,
    Task,
    TaskAssignee,
    TaskFlag,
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
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    other = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0),
            User(username=f"a1_{a1.hex[:6]}", id=a1, email=f"a1_{a1.hex[:6]}@t.test",
                 full_name="Assignee 1", hashed_password="x", role=Role.XODIM, score=0),
            User(username=f"a2_{a2.hex[:6]}", id=a2, email=f"a2_{a2.hex[:6]}@t.test",
                 full_name="Assignee 2", hashed_password="x", role=Role.XODIM, score=0),
            User(username=f"o_{other.hex[:6]}", id=other, email=f"o_{other.hex[:6]}@t.test",
                 full_name="Outsider", hashed_password="x", role=Role.XODIM, score=0),
        ])
        await db.commit()
    yield {"creator": creator_id, "a1": a1, "a2": a2, "other": other}
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, a1, a2, other]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(all_uids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(ExecutorRemovalRequest).where(
                ExecutorRemovalRequest.task_id == tid
            ))
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def captured(monkeypatch):
    pushes: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: pushes.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    return pushes


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_task(
    creator_id: uuid.UUID,
    assignees: list[tuple[uuid.UUID, bool]],
    *,
    status: TaskStatus = TaskStatus.IN_PROGRESS,
) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="removal target",
            creator_id=creator_id, status=status,
        ))
        await db.flush()
        for uid, is_resp in assignees:
            db.add(TaskAssignee(
                task_id=task_id, user_id=uid,
                is_responsible=is_resp,
                status=TaskStatus.IN_PROGRESS,
            ))
        await db.commit()
    return task_id


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_executor_creates_request(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True), (actors["a2"], False)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "vazifa men bilan bog'liq emas"},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["status"] == "pending"
        assert body["executor_id"] == str(actors["a1"])
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(ExecutorRemovalRequest).where(ExecutorRemovalRequest.task_id == task_id)
        )
        all_rows = list(rows.scalars().all())
        assert len(all_rows) == 1
        assert all_rows[0].status == ExecutorRemovalRequestStatus.PENDING


async def test_non_assignee_cannot_request(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True)])
    other = await _get(actors["other"])
    client = await _client_for(other)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "boshqa ish"},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_duplicate_pending_blocked(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True), (actors["a2"], False)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r1 = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "birinchi"},
        )
        assert r1.status_code == 201
        r2 = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "ikkinchi"},
        )
        assert r2.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_approves_drops_assignee_and_promotes_responsible(actors, captured):
    task_id = await _make_task(
        actors["creator"], [(actors["a1"], True), (actors["a2"], False)],
    )
    # a1 (responsible) requests removal
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "men ketmoqchiman"},
        )
        assert r.status_code == 201
        request_id = r.json()["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/removal-requests/{request_id}/approve",
            json={"decision_reason": "ok"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "approved"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskAssignee).where(TaskAssignee.task_id == task_id)
        )
        remaining = list(rows.scalars().all())
        assert len(remaining) == 1
        assert remaining[0].user_id == actors["a2"]
        # a1 was the responsible — must be promoted to a2
        assert remaining[0].is_responsible is True


async def test_creator_rejects_keeps_assignment(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request",
            json={"reason": "no'noson"},
        )
        request_id = r.json()["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        # Empty reason → 400
        bad = await client.post(
            f"/v1/removal-requests/{request_id}/reject", json={},
        )
        assert bad.status_code == 400

        ok = await client.post(
            f"/v1/removal-requests/{request_id}/reject",
            json={"decision_reason": "ish davom etadi"},
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "rejected"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskAssignee).where(TaskAssignee.task_id == task_id)
        )
        assignees = list(rows.scalars().all())
        assert len(assignees) == 1
        assert assignees[0].user_id == actors["a1"]


async def test_non_creator_cannot_decide(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True), (actors["a2"], False)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request", json={"reason": "ket"},
        )
        request_id = r.json()["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    a2 = await _get(actors["a2"])
    client = await _client_for(a2)
    try:
        r = await client.post(
            f"/v1/removal-requests/{request_id}/approve", json={},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_executor_can_cancel_own_request(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request", json={"reason": "noto'g'ri"},
        )
        request_id = r.json()["id"]
        c = await client.post(f"/v1/removal-requests/{request_id}/cancel")
        assert c.status_code == 200
        assert c.json()["status"] == "cancelled"

        # After cancel, can re-request (no PENDING blocker)
        r2 = await client.post(
            f"/v1/tasks/{task_id}/removal-request", json={"reason": "qaytadan"},
        )
        assert r2.status_code == 201
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_terminal_task_blocks_request(actors, captured):
    task_id = await _make_task(
        actors["creator"], [(actors["a1"], True)], status=TaskStatus.COMPLETED,
    )
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/removal-request", json={"reason": "kech"},
        )
        assert r.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_list_visible_to_creator_and_assignees(actors, captured):
    task_id = await _make_task(actors["creator"], [(actors["a1"], True), (actors["a2"], False)])
    a1 = await _get(actors["a1"])
    client = await _client_for(a1)
    try:
        rr = await client.post(
            f"/v1/tasks/{task_id}/removal-request", json={"reason": "ket"},
        )
        assert rr.status_code == 201, rr.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    for uid in (actors["creator"], actors["a1"], actors["a2"]):
        u = await _get(uid)
        client = await _client_for(u)
        try:
            r = await client.get(f"/v1/tasks/{task_id}/removal-requests")
            assert r.status_code == 200, f"uid {uid} got {r.text}"
            assert len(r.json()) == 1
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    other = await _get(actors["other"])
    client = await _client_for(other)
    try:
        r = await client.get(f"/v1/tasks/{task_id}/removal-requests")
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
