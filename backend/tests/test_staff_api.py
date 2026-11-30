"""Staff module HTTP surface.

Run inside api container:
    docker compose exec api pytest tests/test_staff_api.py -v
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.departments.models import Department
from app.domains.users.models import User

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    dept_id = uuid.uuid4()
    admin_id, worker_id = uuid.uuid4(), uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add(Department(id=dept_id, name=f"SA_{dept_id.hex[:4]}", code=f"AA{dept_id.hex[:4]}"))
        await db.flush()
        db.add_all([
            User(id=admin_id, username=f"sa_a_{admin_id.hex[:6]}", email=f"sa_a_{admin_id.hex[:6]}@test.local",
                 full_name="API Admin", hashed_password="x", role=Role.SUPER_ADMIN, department_id=dept_id),
            User(id=worker_id, username=f"sa_w_{worker_id.hex[:6]}", email=f"sa_w_{worker_id.hex[:6]}@test.local",
                 full_name="API Worker", hashed_password="x", role=Role.XODIM, department_id=dept_id),
        ])
        await db.commit()

    yield {"dept": dept_id, "admin": admin_id, "worker": worker_id}

    app.dependency_overrides.pop(get_current_user, None)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id.in_([admin_id, worker_id])))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


def _as(user: User):
    async def _override():
        return user
    app.dependency_overrides[get_current_user] = _override


async def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_tree_forbidden_without_permission(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["worker"]))
    async with await _client() as ac:
        res = await ac.get("/v1/staff/tree")
    assert res.status_code == 403


async def test_tree_ok_for_super_admin(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get("/v1/staff/tree")
    assert res.status_code == 200
    body = res.json()
    assert body["scope"] == "all"
    assert isinstance(body["roots"], list)


async def test_activity_returns_series(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get(f"/v1/staff/activity?user_ids={actors['worker']}&range=90")
    assert res.status_code == 200
    body = res.json()
    assert body[0]["user_id"] == str(actors["worker"])
    assert "days" in body[0]


async def test_activity_rejects_out_of_scope_user(actors):
    """A viewer must not pull a series for someone outside their scope."""
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["worker"]))
        other = actors["admin"]
    async with await _client() as ac:
        res = await ac.get(f"/v1/staff/activity?user_ids={other}&range=30")
    assert res.status_code == 403


async def test_invalid_range_rejected(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get("/v1/staff/activity?user_ids=%s&range=9999" % actors["worker"])
    assert res.status_code == 422


async def test_manager_assignment_rejects_cycle(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.patch(
            f"/v1/staff/users/{actors['worker']}/manager",
            json={"manager_id": str(actors["worker"])},
        )
    assert res.status_code == 400
