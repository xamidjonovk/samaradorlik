"""Staff summary — headline totals and top/low rankings.

Run inside api container:
    docker compose exec api pytest tests/test_staff_summary.py -v
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
from app.domains.staff.models import ActivityWeight
from app.domains.staff.service import build_summary
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

# The installed pytest-asyncio (0.24) ignores `asyncio_default_test_loop_scope`
# from pytest.ini (it warns "Unknown config option"), so tests would default to
# a per-function loop while session-scoped fixtures hold asyncpg connections on
# the session loop — the "attached to a different loop" error. Pinning the loop
# scope on the marker keeps this module's tests and fixtures on one loop.
pytestmark = pytest.mark.asyncio(loop_scope="session")

# Unique per run: activity_weights is keyed on `action`, so a fixed name would
# collide with a row left behind by an earlier run whose teardown never fired.
ACTION = f"summary_test_{uuid.uuid4().hex[:10]}"


@pytest.fixture
async def world():
    """Two departments: 'hot' (busy + idle user), 'cold' (one low-activity user)."""
    hot_id, cold_id = uuid.uuid4(), uuid.uuid4()
    admin_id, busy_id, idle_id, low_id = (uuid.uuid4() for _ in range(4))
    logs: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=hot_id, name=f"HOT_{hot_id.hex[:4]}", code=f"H{hot_id.hex[:5]}"),
            Department(id=cold_id, name=f"COLD_{cold_id.hex[:4]}", code=f"C{cold_id.hex[:5]}"),
        ])
        await db.flush()
        db.add_all([
            User(id=admin_id, username=f"ss_ad_{admin_id.hex[:6]}", email=f"ss_ad_{admin_id.hex[:6]}@t.local",
                 full_name="Sum Admin", hashed_password="x", role=Role.SUPER_ADMIN, department_id=hot_id),
            User(id=busy_id, username=f"ss_bu_{busy_id.hex[:6]}", email=f"ss_bu_{busy_id.hex[:6]}@t.local",
                 full_name="Busy Worker", hashed_password="x", role=Role.XODIM, department_id=hot_id),
            User(id=idle_id, username=f"ss_id_{idle_id.hex[:6]}", email=f"ss_id_{idle_id.hex[:6]}@t.local",
                 full_name="Idle Worker", hashed_password="x", role=Role.XODIM, department_id=hot_id),
            User(id=low_id, username=f"ss_lo_{low_id.hex[:6]}", email=f"ss_lo_{low_id.hex[:6]}@t.local",
                 full_name="Low Worker", hashed_password="x", role=Role.XODIM, department_id=cold_id),
        ])
        # Weight row is load-bearing: the activity join drops unweighted actions.
        db.add(ActivityWeight(action=ACTION, category="task", weight=10, is_active=True))
        await db.flush()

        # Busy user: 3 actions yesterday. Low user: 1. Idle user: none.
        stamp = datetime.now(timezone.utc) - timedelta(days=1)
        for owner, times in ((busy_id, 3), (low_id, 1)):
            for _ in range(times):
                log_id = uuid.uuid4()
                logs.append(log_id)
                db.add(AuditLog(id=log_id, entity_type="task", entity_id=str(uuid.uuid4()),
                                action=ACTION, user_id=owner, created_at=stamp))
        await db.commit()

    yield {"hot": hot_id, "cold": cold_id, "admin": admin_id,
           "busy": busy_id, "idle": idle_id, "low": low_id}

    app.dependency_overrides.pop(get_current_user, None)
    async with AsyncSessionLocal() as db:
        # departments.head_id FKs users; clear it before deleting the users or
        # the delete violates the constraint and the whole fixture leaks rows.
        for dept_id in (hot_id, cold_id):
            dept = await db.get(Department, dept_id)
            if dept is not None:
                dept.head_id = None
        await db.flush()
        await db.execute(delete(AuditLog).where(AuditLog.id.in_(logs)))
        await db.execute(delete(ActivityWeight).where(ActivityWeight.action == ACTION))
        await db.execute(delete(User).where(User.id.in_([admin_id, busy_id, idle_id, low_id])))
        await db.execute(delete(Department).where(Department.id.in_([hot_id, cold_id])))
        await db.commit()


def _as(user: User):
    async def _override():
        return user
    app.dependency_overrides[get_current_user] = _override


async def _summary(admin_id: uuid.UUID, days: int = 30):
    async with AsyncSessionLocal() as db:
        viewer = await db.get(User, admin_id)
        today = datetime.now(timezone.utc).date()
        return await build_summary(db, viewer, today - timedelta(days=days - 1), today)


async def test_forbidden_without_permission(world):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, world["idle"]))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/v1/staff/summary")
    assert res.status_code == 403


async def test_super_admin_gets_summary(world):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, world["admin"]))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/v1/staff/summary?range=30")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["scope"] == "all"
    assert {"totals", "top_users", "low_users", "top_departments", "low_departments"} <= body.keys()


async def test_rejects_unsupported_range(world):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, world["admin"]))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/v1/staff/summary?range=7")
    assert res.status_code == 422


async def test_busy_user_outranks_low_user(world):
    summary = await _summary(world["admin"])
    ranked = {u.id: u for u in summary.top_users}
    assert world["busy"] in ranked
    assert ranked[world["busy"]].score == 30  # 3 actions x weight 10
    order = [u.id for u in summary.top_users]
    assert order.index(world["busy"]) < order.index(world["low"])


async def test_idle_user_excluded_from_low_list_but_counted(world):
    """A silent user is 'inactive', not 'worst performer'."""
    summary = await _summary(world["admin"])
    assert world["idle"] not in {u.id for u in summary.low_users}
    assert world["idle"] not in {u.id for u in summary.top_users}
    assert summary.totals.inactive_staff >= 1
    assert summary.totals.total_staff >= 4


async def test_top_and_low_lists_never_overlap(world):
    summary = await _summary(world["admin"])
    assert {u.id for u in summary.top_users} & {u.id for u in summary.low_users} == set()
    assert {d.id for d in summary.top_departments} & {d.id for d in summary.low_departments} == set()


async def test_trend_length_matches_window(world):
    summary = await _summary(world["admin"], days=30)
    busy = next(u for u in summary.top_users if u.id == world["busy"])
    assert len(busy.trend) == 30
    assert sum(busy.trend) == busy.score


async def test_equal_average_breaks_tie_on_total_score(world):
    """HOT (3 actions, 1 active member) and COLD (1 action, 1 active member)
    both average 10.0; the busier department must still rank first."""
    summary = await _summary(world["admin"])
    order = [d.id for d in summary.top_departments]
    assert world["hot"] in order and world["cold"] in order
    assert order.index(world["hot"]) < order.index(world["cold"])


async def test_scope_bounds_non_admin_viewer(world):
    """A department head ranks their own people only, never sibling departments."""
    async with AsyncSessionLocal() as db:
        dept = await db.get(Department, world["hot"])
        dept.head_id = world["busy"]
        await db.commit()

    summary = await _summary(world["busy"])
    seen = {u.id for u in summary.top_users} | {u.id for u in summary.low_users}
    assert world["low"] not in seen  # lives in the cold department
    assert summary.scope == "department"
