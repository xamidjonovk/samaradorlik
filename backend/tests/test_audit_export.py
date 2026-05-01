"""Tests for TZ §4 audit log PDF/Excel export.

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_audit_export.py

Unit tests hit the real DB (fetch/render). Endpoint tests stub Celery's .delay().
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.audit import api as audit_api
from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.audit.models import AuditLog
from app.domains.users.models import User
from app.domains.reports.audit_export import (
    AuditExportFilters,
    fetch_audit_logs,
    logs_to_pdf_bytes,
    logs_to_xlsx_bytes,
)


pytestmark = pytest.mark.asyncio


WIN_FROM = datetime(2026, 1, 1, tzinfo=timezone.utc)
WIN_TO = datetime(2026, 4, 1, tzinfo=timezone.utc)


@pytest.fixture
async def seeded():
    """Seed a unique task_id with 3 audit entries + 1 outside window + 1 other entity."""
    task_id = str(uuid.uuid4())
    other_id = str(uuid.uuid4())
    admin_id = uuid.uuid4()
    xodim_id = uuid.uuid4()
    log_ids: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        admin = User(username=f"audit_admin_{admin_id.hex[:6]}", id=admin_id, email=f"audit_admin_{admin_id.hex[:6]}@t.test",
            full_name="Audit Admin", hashed_password="x",
            role=Role.RAHBAR, score=100,
        )
        xodim = User(username=f"audit_xodim_{xodim_id.hex[:6]}", id=xodim_id, email=f"audit_xodim_{xodim_id.hex[:6]}@t.test",
            full_name="Audit Xodim", hashed_password="x",
            role=Role.XODIM, score=50,
        )
        db.add_all([admin, xodim])
        await db.flush()

        rows = [
            AuditLog(
                id=uuid.uuid4(),
                entity_type="task",
                entity_id=task_id,
                action="created",
                new_data={"title": "t1"},
                user_id=admin_id,
                user_email=admin.email,
                ip_address="127.0.0.1",
                created_at=WIN_FROM + timedelta(days=1),
            ),
            AuditLog(
                id=uuid.uuid4(),
                entity_type="task",
                entity_id=task_id,
                action="status_changed",
                old_data={"status": "assigned"},
                new_data={"status": "in_progress"},
                user_id=xodim_id,
                user_email=xodim.email,
                created_at=WIN_FROM + timedelta(days=5),
            ),
            AuditLog(
                id=uuid.uuid4(),
                entity_type="task",
                entity_id=task_id,
                action="deadline_updated",
                old_data={"deadline": "2026-01-10T00:00:00Z"},
                new_data={"deadline": "2026-01-15T00:00:00Z"},
                user_id=admin_id,
                user_email=admin.email,
                created_at=WIN_FROM + timedelta(days=10),
            ),
            # Outside window — must be excluded when from/to supplied
            AuditLog(
                id=uuid.uuid4(),
                entity_type="task",
                entity_id=task_id,
                action="created",
                new_data={"note": "way before"},
                created_at=WIN_FROM - timedelta(days=30),
            ),
            # Different entity — must be excluded by task_id filter
            AuditLog(
                id=uuid.uuid4(),
                entity_type="blocker",
                entity_id=other_id,
                action="created",
                new_data={"desc": "other"},
                created_at=WIN_FROM + timedelta(days=2),
            ),
        ]
        for r in rows:
            log_ids.append(r.id)
            db.add(r)
        await db.commit()

    yield {
        "task_id": task_id,
        "other_id": other_id,
        "admin_id": admin_id,
        "xodim_id": xodim_id,
        "log_ids": log_ids,
    }

    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuditLog).where(AuditLog.id.in_(log_ids)))
        await db.execute(delete(User).where(User.id.in_([admin_id, xodim_id])))
        await db.commit()


# ---- service ---------------------------------------------------------------


async def test_fetch_by_task_id(seeded):
    filters = AuditExportFilters(task_id=seeded["task_id"])
    async with AsyncSessionLocal() as db:
        logs = await fetch_audit_logs(db, filters)
    # 4 entries for that task (3 in-window + 1 outside — no time filter applied)
    assert len(logs) == 4
    assert all(l.entity_type == "task" and l.entity_id == seeded["task_id"] for l in logs)
    # Sorted ascending by created_at
    assert logs[0].created_at <= logs[-1].created_at


async def test_fetch_with_time_window(seeded):
    filters = AuditExportFilters(
        task_id=seeded["task_id"], from_dt=WIN_FROM, to_dt=WIN_TO
    )
    async with AsyncSessionLocal() as db:
        logs = await fetch_audit_logs(db, filters)
    assert len(logs) == 3
    actions = [l.action for l in logs]
    assert actions == ["created", "status_changed", "deadline_updated"]


async def test_fetch_by_user(seeded):
    filters = AuditExportFilters(user_id=str(seeded["xodim_id"]))
    async with AsyncSessionLocal() as db:
        logs = await fetch_audit_logs(db, filters)
    assert len(logs) == 1
    assert logs[0].action == "status_changed"


async def test_xlsx_render(seeded):
    filters = AuditExportFilters(task_id=seeded["task_id"], from_dt=WIN_FROM, to_dt=WIN_TO)
    async with AsyncSessionLocal() as db:
        logs = await fetch_audit_logs(db, filters)
    blob = logs_to_xlsx_bytes(logs, filters)
    assert blob[:2] == b"PK"

    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(blob))
    ws = wb.active
    # Meta block + blank + header row; data rows follow.
    headers_row_idx = None
    for i in range(1, ws.max_row + 1):
        if ws.cell(row=i, column=1).value == "Timestamp (UTC)":
            headers_row_idx = i
            break
    assert headers_row_idx is not None
    # Three data rows in window
    data_rows = ws.max_row - headers_row_idx
    assert data_rows == 3


async def test_pdf_render(seeded):
    filters = AuditExportFilters(task_id=seeded["task_id"], from_dt=WIN_FROM, to_dt=WIN_TO)
    async with AsyncSessionLocal() as db:
        logs = await fetch_audit_logs(db, filters)
    blob = logs_to_pdf_bytes(logs, filters)
    assert blob[:4] == b"%PDF"


# ---- endpoint --------------------------------------------------------------


class _FakeDelay:
    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)

        class _Res:
            id = "fake-task-id"

        return _Res()


async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_endpoint_enqueues(monkeypatch, seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    fake = _FakeDelay()
    monkeypatch.setattr(audit_api.export_audit_log, "delay", fake)

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/audit/export",
            params={
                "task_id": seeded["task_id"],
                "format": "pdf",
                "from": WIN_FROM.isoformat(),
                "to": WIN_TO.isoformat(),
            },
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "queued"
    assert body["format"] == "pdf"
    assert "job_id" in body

    assert len(fake.calls) == 1
    kwargs = fake.calls[0]
    assert kwargs["fmt"] == "pdf"
    assert kwargs["task_id"] == seeded["task_id"]
    assert kwargs["requester_id"] == str(seeded["admin_id"])


async def test_endpoint_permission_denied(monkeypatch, seeded):
    async with AsyncSessionLocal() as db:
        xodim = await db.get(User, seeded["xodim_id"])

    fake = _FakeDelay()
    monkeypatch.setattr(audit_api.export_audit_log, "delay", fake)

    client = await _client_for(xodim)
    try:
        r = await client.get(
            "/v1/audit/export", params={"task_id": seeded["task_id"]}
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 403
    assert fake.calls == []


async def test_endpoint_bad_window(monkeypatch, seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    fake = _FakeDelay()
    monkeypatch.setattr(audit_api.export_audit_log, "delay", fake)

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/audit/export",
            params={
                "from": WIN_TO.isoformat(),
                "to": WIN_FROM.isoformat(),
            },
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
    assert fake.calls == []


# ---- list endpoint (admin viewer) -----------------------------------------


async def test_list_filters_by_entity_id(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/audit",
            params={"entity_id": seeded["task_id"], "page_size": 50},
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 4
    assert all(it["entity_id"] == seeded["task_id"] for it in body["items"])
    # newest first
    ts = [it["created_at"] for it in body["items"]]
    assert ts == sorted(ts, reverse=True)


async def test_list_filters_by_user_and_window(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/audit",
            params={
                "user_id": str(seeded["xodim_id"]),
                "from": WIN_FROM.isoformat(),
                "to": WIN_TO.isoformat(),
            },
        )
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["action"] == "status_changed"
    assert body["items"][0]["user_full_name"] == "Audit Xodim"


async def test_list_pagination(seeded):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, seeded["admin_id"])

    client = await _client_for(admin)
    try:
        r = await client.get(
            "/v1/audit",
            params={"entity_id": seeded["task_id"], "page": 1, "page_size": 2},
        )
        body = r.json()
        assert body["total"] == 4
        assert len(body["items"]) == 2
        r2 = await client.get(
            "/v1/audit",
            params={"entity_id": seeded["task_id"], "page": 2, "page_size": 2},
        )
        body2 = r2.json()
        assert len(body2["items"]) == 2
        assert {it["id"] for it in body["items"]}.isdisjoint({it["id"] for it in body2["items"]})
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_list_permission_denied(seeded):
    async with AsyncSessionLocal() as db:
        xodim = await db.get(User, seeded["xodim_id"])

    client = await _client_for(xodim)
    try:
        r = await client.get("/v1/audit")
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 403
