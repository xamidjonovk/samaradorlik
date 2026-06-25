"""Tests for per-dept public calendar endpoints (projects-2by).

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_calendar_endpoints.py
"""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.departments.models import Department
from app.domains.calendar.models import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
    Holiday,
)

from app.domains.users.models import User

pytestmark = pytest.mark.asyncio

@pytest.fixture
async def tree():
    root_id = uuid.uuid4()
    leaf_id = uuid.uuid4()
    user_id = uuid.uuid4()
    g_fixed = date(2099, 7, 15)
    g_recurring = date(2099, 8, 20)
    custom = date(2099, 7, 16)
    holiday_ids: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=root_id, name=f"CE_ROOT_{root_id.hex[:4]}", code=f"ER{root_id.hex[:4]}"),
            Department(id=leaf_id, name=f"CE_LEAF_{leaf_id.hex[:4]}", code=f"EL{leaf_id.hex[:4]}", parent_id=root_id),
        ])
        h1 = Holiday(id=uuid.uuid4(), holiday_date=g_fixed, name="gfix", is_recurring=False)
        h2 = Holiday(id=uuid.uuid4(), holiday_date=g_recurring, name="grec", is_recurring=True)
        holiday_ids.extend([h1.id, h2.id])
        db.add_all([h1, h2])

        db.add(DepartmentWorkConfig(
            department_id=root_id, work_start_hour=7, work_days=[0, 1, 2, 3, 4, 5]
        ))
        db.add(DepartmentHolidayOverride(
            id=uuid.uuid4(), department_id=leaf_id,
            holiday_date=custom, kind=DeptHolidayOverrideKind.ADD, name="leaf local",
        ))
        db.add(DepartmentHolidayOverride(
            id=uuid.uuid4(), department_id=root_id,
            holiday_date=g_fixed, kind=DeptHolidayOverrideKind.SKIP,
        ))

        db.add(User(username=f"cal_{user_id.hex[:6]}", id=user_id, email=f"cal_{user_id.hex[:6]}@t.test",
            full_name="Cal Tester", hashed_password="x",
            role=Role.XODIM, department_id=leaf_id, score=0,
        ))
        await db.commit()

    yield {
        "root_id": root_id,
        "leaf_id": leaf_id,
        "user_id": user_id,
        "g_fixed": g_fixed,
        "g_recurring": g_recurring,
        "custom": custom,
    }

    async with AsyncSessionLocal() as db:
        await db.execute(delete(DepartmentHolidayOverride).where(
            DepartmentHolidayOverride.department_id.in_([root_id, leaf_id])
        ))
        await db.execute(delete(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id.in_([root_id, leaf_id])
        ))
        await db.execute(delete(Holiday).where(Holiday.id.in_(holiday_ids)))
        await db.execute(delete(User).where(User.id == user_id))
        await db.execute(delete(Department).where(Department.id.in_([leaf_id, root_id])))
        await db.commit()

async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

async def test_work_config_uses_explicit_dept(tree):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, tree["user_id"])
    client = await _client_for(user)
    try:
        r = await client.get("/v1/calendar/work-config", params={"department_id": str(tree["root_id"])})
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["work_start_hour"] == 7
    assert set(body["work_days"]) == {0, 1, 2, 3, 4, 5}

async def test_work_config_defaults_to_user_dept(tree):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, tree["user_id"])  # leaf dept
    client = await _client_for(user)
    try:
        r = await client.get("/v1/calendar/work-config")
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200
    # leaf has no override; inherits root.start_hour=7 and root.work_days
    assert r.json()["work_start_hour"] == 7

async def test_holidays_merge_add_and_skip(tree):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, tree["user_id"])
    client = await _client_for(user)
    try:
        r = await client.get("/v1/calendar/holidays", params={"department_id": str(tree["leaf_id"])})
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200
    dates = {h["holiday_date"] for h in r.json()}
    # leaf adds custom; root skips g_fixed; recurring stays
    assert tree["custom"].isoformat() in dates
    assert tree["g_fixed"].isoformat() not in dates
    assert tree["g_recurring"].isoformat() in dates

async def test_holidays_global_when_user_has_no_dept(tree):
    no_dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(User(username=f"nd_{no_dept_id.hex[:6]}", id=no_dept_id, email=f"nd_{no_dept_id.hex[:6]}@t.test",
            full_name="NoDept", hashed_password="x",
            role=Role.SUPER_ADMIN, department_id=None, score=0,
        ))
        await db.commit()
        user = await db.get(User, no_dept_id)

    client = await _client_for(user)
    try:
        r = await client.get("/v1/calendar/holidays")
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200
    dates = {h["holiday_date"] for h in r.json()}
    # global view: g_fixed present (no skip applied), custom absent
    assert tree["g_fixed"].isoformat() in dates
    assert tree["custom"].isoformat() not in dates

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id == no_dept_id))
        await db.commit()
