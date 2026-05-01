"""Tests for TZ §9 KPI HR export.

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_kpi_export.py

Uses the real live postgres; creates an isolated department + users + tasks and
tears them down. Auth is bypassed via FastAPI dependency override.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.blockers.models import Blocker, BlockerStatus, BlockerType
from app.domains.departments.models import Department
from app.domains.users.models import ScoreHistory, User
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus

from app.domains.reports.kpi import build_kpi_report, report_to_xlsx_bytes

pytestmark = pytest.mark.asyncio

# ---- fixtures ---------------------------------------------------------------

WIN_FROM = datetime(2026, 1, 1, tzinfo=timezone.utc)
WIN_TO = datetime(2026, 4, 1, tzinfo=timezone.utc)

@pytest.fixture
async def seeded():
    """Create an isolated dept + 2 xodims with task history.

    User A (alpha) — 4 assignments, 3 done (1 late 5h), 1 open, 0 blockers
    User B (beta)  — 2 assignments, 1 done on-time, 1 blocker
    Also writes a YoY record for alpha (same window -1 year): 2 assigned, 2 done on-time
    """
    dept_id = uuid.uuid4()
    alpha_id = uuid.uuid4()
    beta_id = uuid.uuid4()
    admin_id = uuid.uuid4()

    task_ids: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        dept = Department(id=dept_id, name=f"KPI_TEST_{dept_id.hex[:6]}", code=f"T{dept_id.hex[:4]}")
        db.add(dept)

        alpha = User(username=f"alpha_{alpha_id.hex[:6]}", id=alpha_id, email=f"alpha_{alpha_id.hex[:6]}@t.test",
            full_name="Alpha Tester", hashed_password="x",
            role=Role.XODIM, department_id=dept_id, score=95,
        )
        beta = User(username=f"beta_{beta_id.hex[:6]}", id=beta_id, email=f"beta_{beta_id.hex[:6]}@t.test",
            full_name="Beta Tester", hashed_password="x",
            role=Role.XODIM, department_id=dept_id, score=80,
        )
        admin = User(username=f"admin_{admin_id.hex[:6]}", id=admin_id, email=f"admin_{admin_id.hex[:6]}@t.test",
            full_name="Admin Tester", hashed_password="x",
            role=Role.SUPER_ADMIN, department_id=dept_id, score=100,
        )
        db.add_all([alpha, beta, admin])
        await db.flush()

        # helper
        def mk_task(creator, deadline, completed_at, status):
            tid = uuid.uuid4()
            task_ids.append(tid)
            return Task(
                id=tid, title="kpi-test", creator_id=creator,
                department_id=dept_id, deadline=deadline,
                status=status, completed_at=completed_at,
            )

        def mk_assign(task_id, user_id, completed_at, status, assigned_at):
            return TaskAssignee(
                id=uuid.uuid4(), task_id=task_id, user_id=user_id,
                is_responsible=True, status=status,
                completed_at=completed_at, assigned_at=assigned_at,
            )

        # Alpha — 4 assignments in window
        a1 = mk_task(alpha_id, WIN_FROM + timedelta(days=5), WIN_FROM + timedelta(days=4), TaskStatus.COMPLETED)
        a2 = mk_task(alpha_id, WIN_FROM + timedelta(days=10), WIN_FROM + timedelta(days=9), TaskStatus.COMPLETED)
        # late: deadline day 20, done day 20 + 5h
        a3_dl = WIN_FROM + timedelta(days=20)
        a3 = mk_task(alpha_id, a3_dl, a3_dl + timedelta(hours=5), TaskStatus.COMPLETED)
        a4 = mk_task(alpha_id, WIN_FROM + timedelta(days=40), None, TaskStatus.IN_PROGRESS)
        db.add_all([a1, a2, a3, a4])
        await db.flush()
        db.add_all([
            mk_assign(a1.id, alpha_id, WIN_FROM + timedelta(days=4), TaskStatus.COMPLETED, WIN_FROM + timedelta(days=1)),
            mk_assign(a2.id, alpha_id, WIN_FROM + timedelta(days=9), TaskStatus.COMPLETED, WIN_FROM + timedelta(days=2)),
            mk_assign(a3.id, alpha_id, a3_dl + timedelta(hours=5), TaskStatus.COMPLETED, WIN_FROM + timedelta(days=15)),
            mk_assign(a4.id, alpha_id, None, TaskStatus.IN_PROGRESS, WIN_FROM + timedelta(days=30)),
        ])

        # Beta — 2 assignments, 1 done, 1 blocker
        b1 = mk_task(beta_id, WIN_FROM + timedelta(days=8), WIN_FROM + timedelta(days=7), TaskStatus.COMPLETED)
        b2 = mk_task(beta_id, WIN_FROM + timedelta(days=15), None, TaskStatus.BLOCKED)
        db.add_all([b1, b2])
        await db.flush()
        db.add_all([
            mk_assign(b1.id, beta_id, WIN_FROM + timedelta(days=7), TaskStatus.COMPLETED, WIN_FROM + timedelta(days=3)),
            mk_assign(b2.id, beta_id, None, TaskStatus.BLOCKED, WIN_FROM + timedelta(days=10)),
        ])

        db.add(Blocker(
            id=uuid.uuid4(), task_id=b2.id, reporter_id=beta_id,
            type=BlockerType.TECHNICAL, description="kpi-test",
            status=BlockerStatus.OPEN, created_at=WIN_FROM + timedelta(days=11),
        ))

        # YoY — alpha last year: 2 assignments both done on-time
        yoy_from = WIN_FROM - timedelta(days=365)
        y1 = mk_task(alpha_id, yoy_from + timedelta(days=5), yoy_from + timedelta(days=4), TaskStatus.COMPLETED)
        y2 = mk_task(alpha_id, yoy_from + timedelta(days=12), yoy_from + timedelta(days=11), TaskStatus.COMPLETED)
        db.add_all([y1, y2])
        await db.flush()
        db.add_all([
            mk_assign(y1.id, alpha_id, yoy_from + timedelta(days=4), TaskStatus.COMPLETED, yoy_from + timedelta(days=1)),
            mk_assign(y2.id, alpha_id, yoy_from + timedelta(days=11), TaskStatus.COMPLETED, yoy_from + timedelta(days=2)),
        ])

        await db.commit()

    yield {
        "dept_id": dept_id,
        "alpha_id": alpha_id,
        "beta_id": beta_id,
        "admin_id": admin_id,
        "task_ids": task_ids,
    }

    # teardown — remove our rows only
    async with AsyncSessionLocal() as db:
        await db.execute(delete(Blocker).where(Blocker.task_id.in_(task_ids)))
        await db.execute(delete(ScoreHistory).where(ScoreHistory.user_id.in_([alpha_id, beta_id, admin_id])))
        await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id.in_(task_ids)))
        await db.execute(delete(Task).where(Task.id.in_(task_ids)))
        await db.execute(delete(User).where(User.id.in_([alpha_id, beta_id, admin_id])))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()

# ---- unit tests: service layer ---------------------------------------------

async def test_completion_and_delay(seeded):
    async with AsyncSessionLocal() as db:
        rep = await build_kpi_report(db, WIN_FROM, WIN_TO, department_id=seeded["dept_id"])

    alpha = next(r for r in rep.current if r.user_id == seeded["alpha_id"])
    beta = next(r for r in rep.current if r.user_id == seeded["beta_id"])

    assert alpha.assigned == 4
    assert alpha.done == 3
    assert alpha.completion_pct == 75.0
    # only a3 was late — 5 hours
    assert alpha.avg_delay_hours == 5.0

    assert beta.assigned == 2
    assert beta.done == 1
    assert beta.completion_pct == 50.0

async def test_blocker_frequency(seeded):
    async with AsyncSessionLocal() as db:
        rep = await build_kpi_report(db, WIN_FROM, WIN_TO, department_id=seeded["dept_id"])
    beta = next(r for r in rep.current if r.user_id == seeded["beta_id"])
    assert beta.blockers == 1
    assert beta.blocker_freq == 0.5  # 1/2

async def test_yoy_window(seeded):
    async with AsyncSessionLocal() as db:
        rep = await build_kpi_report(db, WIN_FROM, WIN_TO, department_id=seeded["dept_id"])

    alpha_cur = next(r for r in rep.current if r.user_id == seeded["alpha_id"])
    alpha_yoy = rep.user_yoy(seeded["alpha_id"])

    assert alpha_yoy is not None
    assert alpha_yoy.assigned == 2
    assert alpha_yoy.done == 2
    assert alpha_yoy.completion_pct == 100.0
    # YoY rows must NOT leak into current
    assert alpha_cur.assigned == 4

async def test_window_validation(seeded):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ValueError):
            await build_kpi_report(db, WIN_TO, WIN_FROM)

async def test_xlsx_render(seeded):
    async with AsyncSessionLocal() as db:
        rep = await build_kpi_report(db, WIN_FROM, WIN_TO, department_id=seeded["dept_id"])
    blob = report_to_xlsx_bytes(rep)
    assert blob[:2] == b"PK"  # xlsx is a ZIP

    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(blob))
    ws = wb.active
    headers = [c.value for c in ws[6]]
    assert "Completion %" in headers
    assert "YoY completion %" in headers
    assert "Δ completion %" in headers

# ---- endpoint tests ---------------------------------------------------------

async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

async def test_endpoint_json(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/reports/kpi/export",
            params={
                "from": WIN_FROM.isoformat(),
                "to": WIN_TO.isoformat(),
                "format": "json",
                "department_id": str(seeded["dept_id"]),
            },
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert "current" in body and "yoy" in body
    user_ids = {row["user_id"] for row in body["current"]}
    assert str(seeded["alpha_id"]) in user_ids
    assert str(seeded["beta_id"]) in user_ids

async def test_endpoint_xlsx(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/reports/kpi/export",
            params={
                "from": WIN_FROM.isoformat(),
                "to": WIN_TO.isoformat(),
                "department_id": str(seeded["dept_id"]),
            },
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200
    assert r.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert r.content[:2] == b"PK"
    assert "attachment" in r.headers["content-disposition"]

async def test_endpoint_permission_denied(seeded):
    async with AsyncSessionLocal() as db:
        # XODIM does not have REPORT_EXPORT
        xodim = await db.get(User, seeded["alpha_id"])

    client = await _client_for(xodim)
    try:
        r = await client.get(
            "/v1/reports/kpi/export",
            params={"from": WIN_FROM.isoformat(), "to": WIN_TO.isoformat()},
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 403

async def test_endpoint_bad_window(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/reports/kpi/export",
            params={"from": WIN_TO.isoformat(), "to": WIN_FROM.isoformat()},
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
