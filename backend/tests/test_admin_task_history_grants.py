"""Global task-history grants admin view (projects-g8yb).

Pins the SUPER_ADMIN-only gate, the join with task title, and the
grantee resolution for both user and role grantees.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.tasks.models import GranteeType, Task, TaskHistoryGrant
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def admin_actors():
    super_id = uuid.uuid4()
    member_id = uuid.uuid4()
    target_id = uuid.uuid4()
    task_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(id=super_id, email=f"sa_{super_id.hex[:6]}@t.test",
                 full_name="SA", hashed_password="x",
                 role=Role.SUPER_ADMIN, score=0, is_active=True),
            User(id=member_id, email=f"m_{member_id.hex[:6]}@t.test",
                 full_name="Member", hashed_password="x",
                 role=Role.XODIM, score=0, is_active=True),
            User(id=target_id, email=f"t_{target_id.hex[:6]}@t.test",
                 full_name="Target User", hashed_password="x",
                 role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
        ])
        db.add(Task(
            id=task_id, title="Audit target task",
            creator_id=super_id,
            status="created",
        ))
        await db.flush()
        # Two grants on the same task: one user, one role.
        db.add_all([
            TaskHistoryGrant(
                task_id=task_id,
                grantee_type=GranteeType.USER,
                grantee_id=str(target_id),
                granted_by=super_id,
            ),
            TaskHistoryGrant(
                task_id=task_id,
                grantee_type=GranteeType.ROLE,
                grantee_id=Role.RAHBAR.value,
                granted_by=super_id,
            ),
        ])
        await db.commit()

    yield {
        "super": super_id, "member": member_id, "target": target_id,
        "task": task_id,
    }

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskHistoryGrant).where(
            TaskHistoryGrant.task_id == task_id,
        ))
        await db.execute(delete(AuditLog).where(
            AuditLog.user_id.in_([super_id, member_id, target_id]),
        ))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.execute(delete(User).where(
            User.id.in_([super_id, member_id, target_id]),
        ))
        await db.commit()


async def _client_for(uid: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        u = await db.get(User, uid)
    app.dependency_overrides[get_current_user] = lambda: u
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_admin_lists_all_task_history_grants(admin_actors):
    client = await _client_for(admin_actors["super"])
    try:
        r = await client.get("/v1/admin/task-history-grants")
        assert r.status_code == 200, r.text
        body = r.json()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    matching = [
        item for item in body["items"]
        if item["task_id"] == str(admin_actors["task"])
    ]
    assert len(matching) == 2
    by_type = {item["grantee_type"]: item for item in matching}
    user_row = by_type["user"]
    role_row = by_type["role"]
    assert user_row["task_title"] == "Audit target task"
    assert user_row["grantee_label"] == "Target User"
    assert user_row["grantee_email"].endswith("@t.test")
    assert role_row["grantee_id"] == Role.RAHBAR.value
    # Role label is human-readable, not the wire string.
    assert role_row["grantee_label"] != Role.RAHBAR.value


async def test_non_super_admin_blocked(admin_actors):
    client = await _client_for(admin_actors["member"])
    try:
        r = await client.get("/v1/admin/task-history-grants")
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_filters_by_grantee_id(admin_actors):
    client = await _client_for(admin_actors["super"])
    try:
        r = await client.get(
            "/v1/admin/task-history-grants",
            params={
                "grantee_type": "user",
                "grantee_id": str(admin_actors["target"]),
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Every returned row must match the grantee filter; the fixture row is in.
    assert all(
        item["grantee_id"] == str(admin_actors["target"])
        and item["grantee_type"] == "user"
        for item in body["items"]
    )
    assert any(
        item["task_id"] == str(admin_actors["task"]) for item in body["items"]
    )
