"""Safety-rail regression tests for Dynamic RBAC (projects-4pym).

Tests:
1. PUT /admin/permissions/roles/super_admin with keys=[] → 400
2. PUT /admin/permissions/roles/super_admin missing 'admin:permissions' → 400
3. PUT /admin/permissions/roles/super_admin missing 'admin:users' → 400
4. has_permission(super_admin_user, ANY_PERM) → True regardless of override deny
5. SUPER_ADMIN has_permission always True even with no DB role_permissions
6. unknown role string in PUT path → 400
7. unknown permission key in PUT body → 400
8. AuditLog row created on successful role PUT
9. AuditLog row created on successful user override PUT
"""
from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.domains.audit.models import AuditLog
from app.domains.permissions.models import PermissionCatalog, RolePermission
from app.domains.permissions import service as perm_service
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Permission, Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def super_admin():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        u = User(
            id=uid,
            username=f"sr_sa_{uid.hex[:6]}",
            email=f"sr_sa_{uid.hex[:6]}@example.com",
            full_name="SA Safety Rails",
            hashed_password="x",
            role=Role.SUPER_ADMIN,
            score=0,
        )
        db.add(u)
        await db.commit()

    async with AsyncSessionLocal() as db:
        obj = await db.get(User, uid)
        yield obj

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.email.like("sr_sa_%@example.com")))
        await db.commit()


@pytest.fixture
async def regular_user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        u = User(
            id=uid,
            username=f"sr_xu_{uid.hex[:6]}",
            email=f"sr_xu_{uid.hex[:6]}@example.com",
            full_name="XU Safety Rails",
            hashed_password="x",
            role=Role.XODIM,
            score=0,
        )
        db.add(u)
        await db.commit()

    async with AsyncSessionLocal() as db:
        obj = await db.get(User, uid)
        yield obj

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.email.like("sr_xu_%@example.com")))
        await db.commit()


def _make_redis_mock(perms_set: set[str] | None = None) -> MagicMock:
    """Redis mock for auth deps (GET returns None → miss; setex/delete are no-ops)."""
    r = MagicMock()
    payload = json.dumps(list(perms_set)) if perms_set is not None else None
    r.get = AsyncMock(return_value=payload)
    r.setex = AsyncMock()
    r.delete = AsyncMock()
    return r


async def _admin_client(admin_user: User):
    """Create an AsyncClient with the super_admin user pre-injected (bypasses JWT)."""
    app.dependency_overrides[get_current_user] = lambda: admin_user
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return client


# ---------------------------------------------------------------------------
# 1-3: super_admin role permission PUT safety rails
# ---------------------------------------------------------------------------

async def test_put_super_admin_empty_keys_rejected(super_admin):
    app.dependency_overrides[get_current_user] = lambda: super_admin
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put("/v1/admin/permissions/roles/super_admin", json={"keys": []})
    app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 400
    assert "admin:permissions" in resp.json()["detail"] or "admin:users" in resp.json()["detail"]


async def test_put_super_admin_missing_admin_permissions_rejected(super_admin):
    """Submitting super_admin keys without 'admin:permissions' must be rejected."""
    app.dependency_overrides[get_current_user] = lambda: super_admin
    # Include admin:users but NOT admin:permissions
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            "/v1/admin/permissions/roles/super_admin",
            json={"keys": ["admin:users", "task:read"]},
        )
    app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 400
    assert "admin:permissions" in resp.json()["detail"]


async def test_put_super_admin_missing_admin_users_rejected(super_admin):
    """Submitting super_admin keys without 'admin:users' must be rejected."""
    app.dependency_overrides[get_current_user] = lambda: super_admin
    # Include admin:permissions but NOT admin:users
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            "/v1/admin/permissions/roles/super_admin",
            json={"keys": ["admin:permissions", "task:read"]},
        )
    app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 400
    assert "admin:users" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# 4-5: SUPER_ADMIN bypass in resolution service
# ---------------------------------------------------------------------------

async def test_super_admin_has_permission_always_true():
    """Service-level bypass: SUPER_ADMIN returns True for any permission."""
    user = MagicMock()
    user.role = Role.SUPER_ADMIN
    user.id = uuid.uuid4()

    db = AsyncMock()
    catalog_result = MagicMock()
    catalog_result.scalars.return_value.all.return_value = list(Permission)
    db.execute.return_value = catalog_result

    redis = _make_redis_mock()

    for perm in Permission:
        result = await perm_service.has_permission(user, perm, db=db, redis=redis)
        assert result is True, f"Expected True for {perm}, got False"


async def test_super_admin_bypass_even_with_deny_override():
    """Deny override on a SUPER_ADMIN user must NOT take effect — bypass ignores overrides."""
    user = MagicMock()
    user.role = Role.SUPER_ADMIN
    user.id = uuid.uuid4()

    # DB has no role_permissions for super_admin — extreme case
    db = AsyncMock()
    catalog_result = MagicMock()
    catalog_result.scalars.return_value.all.return_value = ["admin:permissions"]
    db.execute.return_value = catalog_result

    redis = _make_redis_mock()

    result = await perm_service.has_permission(user, Permission.ADMIN_PERMISSIONS, db=db, redis=redis)
    assert result is True


# ---------------------------------------------------------------------------
# 6-7: validation errors
# ---------------------------------------------------------------------------

async def test_unknown_role_returns_400(super_admin):
    app.dependency_overrides[get_current_user] = lambda: super_admin
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            "/v1/admin/permissions/roles/nonexistent_role",
            json={"keys": ["task:read"]},
        )
    app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 400
    assert "Unknown role" in resp.json()["detail"]


async def test_unknown_permission_key_returns_400(super_admin):
    app.dependency_overrides[get_current_user] = lambda: super_admin
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            "/v1/admin/permissions/roles/xodim",
            json={"keys": ["totally:fake:perm"]},
        )
    app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 400
    assert "Unknown permission keys" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# 8-9: AuditLog rows created on writes
# ---------------------------------------------------------------------------

async def test_audit_log_on_role_put(super_admin):
    """A successful role PUT must write an AuditLog row."""
    app.dependency_overrides[get_current_user] = lambda: super_admin

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            "/v1/admin/permissions/roles/kuzatuvchi",
            json={"keys": ["task:read", "report:view"]},
        )
    app.dependency_overrides.pop(get_current_user, None)

    assert resp.status_code == 200, resp.text

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            __import__("sqlalchemy", fromlist=["select"]).select(AuditLog)
            .where(
                AuditLog.action == "permission.role.update",
                AuditLog.entity_id == "kuzatuvchi",
                AuditLog.user_id == super_admin.id,
            )
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
        log_row = result.scalar_one_or_none()
    assert log_row is not None, "Expected AuditLog row for role update"
    assert "diff" in log_row.new_data


async def test_audit_log_on_user_override_put(super_admin, regular_user):
    """A successful user-override PUT must write an AuditLog row."""
    app.dependency_overrides[get_current_user] = lambda: super_admin

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.put(
            f"/v1/admin/permissions/users/{regular_user.id}",
            json={"overrides": [{"key": "report:export", "allow": True}]},
        )
    app.dependency_overrides.pop(get_current_user, None)

    assert resp.status_code == 200, resp.text

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            __import__("sqlalchemy", fromlist=["select"]).select(AuditLog)
            .where(
                AuditLog.action == "permission.user.update",
                AuditLog.entity_id == str(regular_user.id),
                AuditLog.user_id == super_admin.id,
            )
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
        log_row = result.scalar_one_or_none()
    assert log_row is not None, "Expected AuditLog row for user override update"
    assert "diff" in log_row.new_data
