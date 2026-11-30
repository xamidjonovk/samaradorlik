"""User.manager_id assignment guards.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_manager.py -v
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
# Importing app.main (not directly used) registers every domain's ORM models
# with SQLAlchemy's declarative class registry before Department/User mappers
# configure. Without it, Department.tasks (a string-referenced relationship to
# Task) fails to resolve when this file is run standalone, since nothing else
# in this test imports app.domains.tasks.models. Same pattern as
# test_admin_department_calendar.py.
from app.main import app as _app  # noqa: F401
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import ManagerAssignmentError, assign_manager

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def org():
    """One department with three users, plus a second department with one."""
    dept_id, other_id = uuid.uuid4(), uuid.uuid4()
    top_id, mid_id, low_id, outsider_id = (uuid.uuid4() for _ in range(4))

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=dept_id, name=f"SM_A_{dept_id.hex[:4]}", code=f"SA{dept_id.hex[:4]}"),
            Department(id=other_id, name=f"SM_B_{other_id.hex[:4]}", code=f"SB{other_id.hex[:4]}"),
        ])
        await db.flush()
        for uid, dept in (
            (top_id, dept_id), (mid_id, dept_id), (low_id, dept_id), (outsider_id, other_id),
        ):
            db.add(User(
                id=uid, username=f"sm_{uid.hex[:8]}", email=f"sm_{uid.hex[:8]}@t.test",
                full_name=f"SM {uid.hex[:4]}",
                hashed_password="x", role=Role.XODIM, department_id=dept,
            ))
        await db.commit()

    yield {"dept": dept_id, "other": other_id, "top": top_id, "mid": mid_id, "low": low_id, "outsider": outsider_id}

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id.in_([top_id, mid_id, low_id, outsider_id])))
        await db.execute(delete(Department).where(Department.id.in_([dept_id, other_id])))
        await db.commit()


async def test_assign_manager_sets_relation(org):
    async with AsyncSessionLocal() as db:
        user = await assign_manager(db, org["mid"], org["top"])
        await db.commit()
        assert user.manager_id == org["top"]


async def test_clear_manager_with_none(org):
    async with AsyncSessionLocal() as db:
        await assign_manager(db, org["mid"], org["top"])
        await db.commit()
    async with AsyncSessionLocal() as db:
        user = await assign_manager(db, org["mid"], None)
        await db.commit()
        assert user.manager_id is None


async def test_direct_self_reference_rejected(org):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["mid"], org["mid"])


async def test_indirect_cycle_rejected(org):
    """top <- mid <- low; making top report to low would close the loop."""
    async with AsyncSessionLocal() as db:
        await assign_manager(db, org["mid"], org["top"])
        await assign_manager(db, org["low"], org["mid"])
        await db.commit()
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["top"], org["low"])


async def test_cross_department_manager_rejected(org):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["mid"], org["outsider"])
