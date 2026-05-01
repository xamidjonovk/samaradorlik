"""Tests for per-dept admin calendar endpoints (projects-w80).

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_admin_department_calendar.py
"""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.departments.models import Department
from app.domains.calendar.models import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
)
from app.domains.users.models import User


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def setup():
    dept_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    nonadmin_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add(
            Department(
                id=dept_id,
                name=f"AW_{dept_id.hex[:4]}",
                code=f"AW{dept_id.hex[:4]}",
            )
        )
        db.add(
            User(
                id=admin_id,
                username=f"aw_adm_{admin_id.hex[:6]}",
                email=f"aw_adm_{admin_id.hex[:6]}@t.test",
                full_name="AW Admin",
                hashed_password="x",
                role=Role.SUPER_ADMIN,
                department_id=dept_id,
                score=0,
            )
        )
        db.add(
            User(
                id=nonadmin_id,
                username=f"aw_emp_{nonadmin_id.hex[:6]}",
                email=f"aw_emp_{nonadmin_id.hex[:6]}@t.test",
                full_name="AW Emp",
                hashed_password="x",
                role=Role.XODIM,
                department_id=dept_id,
                score=0,
            )
        )
        await db.commit()

    yield {"dept_id": dept_id, "admin_id": admin_id, "nonadmin_id": nonadmin_id}

    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(DepartmentHolidayOverride).where(
                DepartmentHolidayOverride.department_id == dept_id
            )
        )
        await db.execute(
            delete(DepartmentWorkConfig).where(
                DepartmentWorkConfig.department_id == dept_id
            )
        )
        await db.execute(delete(User).where(User.id.in_([admin_id, nonadmin_id])))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _user(user_id: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, user_id)


async def test_put_work_config_upserts_override(setup):
    admin = await _user(setup["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.put(
            f"/v1/admin/departments/{setup['dept_id']}/work-config",
            json={"work_start_hour": 8, "work_days": [0, 1, 2, 3, 4]},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["work_start_hour"] == 8
        assert body["work_end_hour"] is None
        assert body["work_days"] == [0, 1, 2, 3, 4]

        r2 = await client.put(
            f"/v1/admin/departments/{setup['dept_id']}/work-config",
            json={"work_end_hour": 17},
        )
        assert r2.status_code == 200
        assert r2.json()["work_start_hour"] is None
        assert r2.json()["work_end_hour"] == 17
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_put_work_config_validates_range(setup):
    admin = await _user(setup["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.put(
            f"/v1/admin/departments/{setup['dept_id']}/work-config",
            json={"work_start_hour": 18, "work_end_hour": 9},
        )
        assert r.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_delete_work_config_clears_row(setup):
    admin = await _user(setup["admin_id"])
    client = await _client_for(admin)
    try:
        await client.put(
            f"/v1/admin/departments/{setup['dept_id']}/work-config",
            json={"work_start_hour": 7},
        )
        r = await client.delete(
            f"/v1/admin/departments/{setup['dept_id']}/work-config"
        )
        assert r.status_code == 204
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(DepartmentWorkConfig).where(
                DepartmentWorkConfig.department_id == setup["dept_id"]
            )
        )
        assert res.scalar_one_or_none() is None


async def test_post_holiday_override_add_then_conflict(setup):
    admin = await _user(setup["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.post(
            f"/v1/admin/departments/{setup['dept_id']}/holidays",
            json={"holiday_date": "2099-07-20", "kind": "add", "name": "loc"},
        )
        assert r.status_code == 201, r.text

        r2 = await client.post(
            f"/v1/admin/departments/{setup['dept_id']}/holidays",
            json={"holiday_date": "2099-07-20", "kind": "add", "name": "dup"},
        )
        assert r2.status_code == 409
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_delete_holiday_override_requires_kind(setup):
    admin = await _user(setup["admin_id"])
    client = await _client_for(admin)
    try:
        await client.post(
            f"/v1/admin/departments/{setup['dept_id']}/holidays",
            json={"holiday_date": "2099-07-21", "kind": "skip"},
        )
        r = await client.delete(
            f"/v1/admin/departments/{setup['dept_id']}/holidays/2099-07-21",
            params={"kind": "skip"},
        )
        assert r.status_code == 204

        r2 = await client.delete(
            f"/v1/admin/departments/{setup['dept_id']}/holidays/2099-07-21",
            params={"kind": "skip"},
        )
        assert r2.status_code == 404
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_non_admin_forbidden(setup):
    emp = await _user(setup["nonadmin_id"])
    client = await _client_for(emp)
    try:
        r = await client.put(
            f"/v1/admin/departments/{setup['dept_id']}/work-config",
            json={"work_start_hour": 8},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_missing_dept_404(setup):
    admin = await _user(setup["admin_id"])
    ghost = uuid.uuid4()
    client = await _client_for(admin)
    try:
        r = await client.put(
            f"/v1/admin/departments/{ghost}/work-config",
            json={"work_start_hour": 8},
        )
        assert r.status_code == 404
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
