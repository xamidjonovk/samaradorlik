"""Tests for per-dept calendar resolver (projects-a6r).

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_calendar_resolver.py

Uses live postgres; creates isolated dept tree + overrides and tears down.
"""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import delete

from app.db.session import AsyncSessionLocal
from app.models.department import Department
from app.models.department_calendar import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
)
from app.models.system_config import Holiday
from app.services.business_calendar import (
    load_calendar,
    resolve_holidays,
    resolve_work_config,
)


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def tree():
    """root -> mid -> leaf dept tree + a global holiday."""
    root_id = uuid.uuid4()
    mid_id = uuid.uuid4()
    leaf_id = uuid.uuid4()
    # global holidays are application-wide; pick improbable dates so other tests unaffected
    g_fixed = date(2099, 7, 15)
    g_recurring = date(2099, 8, 20)  # recurring matches month/day only
    holiday_ids: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=root_id, name=f"CAL_ROOT_{root_id.hex[:4]}", code=f"CR{root_id.hex[:4]}"),
            Department(id=mid_id, name=f"CAL_MID_{mid_id.hex[:4]}", code=f"CM{mid_id.hex[:4]}", parent_id=root_id),
            Department(id=leaf_id, name=f"CAL_LEAF_{leaf_id.hex[:4]}", code=f"CL{leaf_id.hex[:4]}", parent_id=mid_id),
        ])
        h1 = Holiday(id=uuid.uuid4(), holiday_date=g_fixed, name="gfix", is_recurring=False)
        h2 = Holiday(id=uuid.uuid4(), holiday_date=g_recurring, name="grec", is_recurring=True)
        holiday_ids.extend([h1.id, h2.id])
        db.add_all([h1, h2])
        await db.commit()

    yield {
        "root_id": root_id,
        "mid_id": mid_id,
        "leaf_id": leaf_id,
        "g_fixed": g_fixed,
        "g_recurring": g_recurring,
    }

    async with AsyncSessionLocal() as db:
        await db.execute(delete(DepartmentHolidayOverride).where(
            DepartmentHolidayOverride.department_id.in_([root_id, mid_id, leaf_id])
        ))
        await db.execute(delete(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id.in_([root_id, mid_id, leaf_id])
        ))
        await db.execute(delete(Holiday).where(Holiday.id.in_(holiday_ids)))
        await db.execute(delete(Department).where(Department.id.in_([leaf_id, mid_id, root_id])))
        await db.commit()


async def test_inherits_from_global_when_no_overrides(tree):
    async with AsyncSessionLocal() as db:
        cal_leaf = await load_calendar(db, tree["leaf_id"])
        cal_global = await load_calendar(db)
    assert cal_leaf.work_start_hour == cal_global.work_start_hour
    assert cal_leaf.work_end_hour == cal_global.work_end_hour
    assert cal_leaf.work_days == cal_global.work_days
    assert cal_leaf.timezone == cal_global.timezone


async def test_child_field_wins_over_parent(tree):
    async with AsyncSessionLocal() as db:
        db.add(DepartmentWorkConfig(department_id=tree["root_id"], work_start_hour=7))
        db.add(DepartmentWorkConfig(
            department_id=tree["leaf_id"], work_start_hour=10, work_days=[0, 1, 2, 3, 4, 5]
        ))
        await db.commit()

        start, end, work_days, _tz = await resolve_work_config(db, tree["leaf_id"])

    assert start == 10  # leaf wins over root
    assert set(work_days) == {0, 1, 2, 3, 4, 5}


async def test_leaf_inherits_parent_for_unset_field(tree):
    async with AsyncSessionLocal() as db:
        db.add(DepartmentWorkConfig(department_id=tree["mid_id"], work_start_hour=8))
        # leaf has no override
        await db.commit()

        start, _end, _days, _tz = await resolve_work_config(db, tree["leaf_id"])

    assert start == 8  # inherited from mid


async def test_holiday_add_and_skip(tree):
    custom_date = date(2099, 7, 16)
    async with AsyncSessionLocal() as db:
        db.add(DepartmentHolidayOverride(
            id=uuid.uuid4(), department_id=tree["leaf_id"],
            holiday_date=custom_date, kind=DeptHolidayOverrideKind.ADD, name="leaf local",
        ))
        db.add(DepartmentHolidayOverride(
            id=uuid.uuid4(), department_id=tree["mid_id"],
            holiday_date=tree["g_fixed"], kind=DeptHolidayOverrideKind.SKIP,
        ))
        await db.commit()

        fixed, recurring = await resolve_holidays(db, tree["leaf_id"])

    assert custom_date in fixed  # local add
    assert tree["g_fixed"] not in fixed  # ancestor skip removes global
    assert (tree["g_recurring"].month, tree["g_recurring"].day) in recurring


async def test_load_calendar_none_returns_global(tree):
    async with AsyncSessionLocal() as db:
        cal = await load_calendar(db)
    # global holiday present
    assert tree["g_fixed"] in cal.fixed_holidays
