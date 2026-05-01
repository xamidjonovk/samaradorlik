"""Creator-only completion gate (projects-ck0 / TASK_FLOW.md §4 + §15)."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.tasks import api as tasks_api
from app.domains.tasks import approvals as approval_svc
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskApprovalDecision,
    TaskAssignee,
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
    head_id = uuid.uuid4()
    creator_id = uuid.uuid4()
    other_id = uuid.uuid4()
    super_id = uuid.uuid4()
    dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"r_{rahbar_id.hex[:6]}", id=rahbar_id, email=f"r_{rahbar_id.hex[:6]}@t.test",
                 full_name="Rahbar", hashed_password="x", role=Role.RAHBAR, score=0, is_active=True),
            User(username=f"h_{head_id.hex[:6]}", id=head_id, email=f"h_{head_id.hex[:6]}@t.test",
                 full_name="Head", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"o_{other_id.hex[:6]}", id=other_id, email=f"o_{other_id.hex[:6]}@t.test",
                 full_name="Other", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"sa_{super_id.hex[:6]}", id=super_id, email=f"sa_{super_id.hex[:6]}@t.test",
                 full_name="SuperAdmin", hashed_password="x", role=Role.SUPER_ADMIN, score=0, is_active=True),
        ])
        await db.flush()
        db.add(Department(id=dept_id, name="Comp Dept", head_id=head_id))
        await db.commit()
    yield {"rahbar": rahbar_id, "head": head_id, "creator": creator_id,
           "other": other_id, "super": super_id, "dept": dept_id}
    async with AsyncSessionLocal() as db:
        all_uids = [rahbar_id, head_id, creator_id, other_id, super_id]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(all_uids)))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id.in_([creator_id, other_id])))
        for (tid,) in rows.all():
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(Department).where(Department.id == dept_id))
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


async def _make_review_task_with_chain(actors, fully_approved: bool) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="creator-gate target",
            creator_id=actors["creator"],
            department_id=actors["dept"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["other"], status=TaskStatus.IN_PROGRESS))
        await db.commit()
        t = await db.get(Task, task_id)
        t.status = TaskStatus.IN_REVIEW
        rows = await approval_svc.start_approval_round(db, t)
        if fully_approved:
            from datetime import datetime, timezone
            for r in rows:
                r.decision = TaskApprovalDecision.APPROVED
                r.decided_at = datetime.now(timezone.utc)
        await db.commit()
    return task_id


async def test_non_creator_cannot_complete(actors, stubs):
    task_id = await _make_review_task_with_chain(actors, fully_approved=True)
    other = await _get(actors["other"])
    client = await _client_for(other)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status", json={"status": "completed"},
        )
        assert r.status_code == 403
        assert "creator" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_can_complete_when_chain_approved(actors, stubs):
    task_id = await _make_review_task_with_chain(actors, fully_approved=True)
    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status", json={"status": "completed"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "completed"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_blocked_when_chain_pending(actors, stubs):
    task_id = await _make_review_task_with_chain(actors, fully_approved=False)
    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status", json={"status": "completed"},
        )
        assert r.status_code == 400
        assert "approval" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_super_admin_can_complete(actors, stubs):
    """Super admin bypasses creator restriction (still needs chain done)."""
    task_id = await _make_review_task_with_chain(actors, fully_approved=True)
    sa = await _get(actors["super"])
    client = await _client_for(sa)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status", json={"status": "completed"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_legacy_no_chain_creator_can_complete(actors, stubs):
    """Tasks created before approval-chain rollout have no approval rows.
    Creator should still be able to complete them (back-compat)."""
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="legacy",
            creator_id=actors["creator"],
            department_id=actors["dept"],
            status=TaskStatus.IN_REVIEW,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["other"], status=TaskStatus.IN_REVIEW))
        await db.commit()

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status", json={"status": "completed"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
