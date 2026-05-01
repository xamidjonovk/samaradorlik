"""System-wide task-history grants admin surface (projects-g8yb).

The admin can grant a user or role access to the history of EVERY task —
verified by walking the full CRUD + access path: create grant, hit the
per-task /history endpoint as the grantee, revoke, hit again expecting 403.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.tasks.models import (
    GranteeType,
    Task,
    TaskHistoryGlobalGrant,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def admin_actors():
    super_id = uuid.uuid4()
    target_id = uuid.uuid4()
    creator_id = uuid.uuid4()
    task_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"sa_{super_id.hex[:6]}", id=super_id, email=f"sa_{super_id.hex[:6]}@t.test",
                 full_name="SA", hashed_password="x",
                 role=Role.SUPER_ADMIN, score=0, is_active=True),
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x",
                 role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"t_{target_id.hex[:6]}", id=target_id, email=f"t_{target_id.hex[:6]}@t.test",
                 full_name="Target User", hashed_password="x",
                 role=Role.XODIM, score=0, is_active=True),
        ])
        db.add(Task(
            id=task_id, title="Some task",
            creator_id=creator_id,
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.commit()

    yield {
        "super": super_id, "creator": creator_id,
        "target": target_id, "task": task_id,
    }

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskHistoryGlobalGrant))
        await db.execute(delete(AuditLog).where(
            AuditLog.user_id.in_([super_id, creator_id, target_id]),
        ))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.execute(delete(User).where(
            User.id.in_([super_id, creator_id, target_id]),
        ))
        await db.commit()


async def _client_for(uid: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        u = await db.get(User, uid)
    app.dependency_overrides[get_current_user] = lambda: u
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_user_grant_unlocks_history_on_every_task(admin_actors):
    """Granting a single user unlocks read access to ANY task's history."""
    # Without a grant, the target gets 403 on history.
    target = await _client_for(admin_actors["target"])
    try:
        r = await target.get(f"/v1/tasks/{admin_actors['task']}/history")
        assert r.status_code == 403
    finally:
        await target.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Admin creates a USER grant.
    sa = await _client_for(admin_actors["super"])
    try:
        r = await sa.post(
            "/v1/admin/task-history-grants",
            json={
                "grantee_type": "user",
                "grantee_id": str(admin_actors["target"]),
            },
        )
        assert r.status_code == 201, r.text
        grant_id = r.json()["id"]
        assert r.json()["grantee_label"] == "Target User"
    finally:
        await sa.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Target now reads the history.
    target = await _client_for(admin_actors["target"])
    try:
        r = await target.get(f"/v1/tasks/{admin_actors['task']}/history")
        assert r.status_code == 200, r.text
    finally:
        await target.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Revoke and verify access is gone.
    sa = await _client_for(admin_actors["super"])
    try:
        r = await sa.delete(f"/v1/admin/task-history-grants/{grant_id}")
        assert r.status_code == 204
    finally:
        await sa.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    target = await _client_for(admin_actors["target"])
    try:
        r = await target.get(f"/v1/tasks/{admin_actors['task']}/history")
        assert r.status_code == 403
    finally:
        await target.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_role_grant_unlocks_history_for_every_member(admin_actors):
    """A grant on Role.XODIM lets any active xodim read every task's history."""
    sa = await _client_for(admin_actors["super"])
    try:
        r = await sa.post(
            "/v1/admin/task-history-grants",
            json={"grantee_type": "role", "grantee_id": Role.XODIM.value},
        )
        assert r.status_code == 201, r.text
    finally:
        await sa.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    target = await _client_for(admin_actors["target"])  # XODIM
    try:
        r = await target.get(f"/v1/tasks/{admin_actors['task']}/history")
        assert r.status_code == 200, r.text
    finally:
        await target.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_create_is_idempotent(admin_actors):
    """Same (grantee_type, grantee_id) doesn't error on the unique index."""
    sa = await _client_for(admin_actors["super"])
    try:
        body = {
            "grantee_type": "user",
            "grantee_id": str(admin_actors["target"]),
        }
        r1 = await sa.post("/v1/admin/task-history-grants", json=body)
        r2 = await sa.post("/v1/admin/task-history-grants", json=body)
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r1.json()["id"] == r2.json()["id"]
    finally:
        await sa.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_non_super_admin_blocked(admin_actors):
    target = await _client_for(admin_actors["target"])
    try:
        r = await target.get("/v1/admin/task-history-grants")
        assert r.status_code == 403
        r = await target.post(
            "/v1/admin/task-history-grants",
            json={"grantee_type": "role", "grantee_id": Role.RAHBAR.value},
        )
        assert r.status_code == 403
    finally:
        await target.aclose()
        app.dependency_overrides.pop(get_current_user, None)
