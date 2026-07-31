"""staff:view permission registration.

Run inside api container:
    docker compose exec api pytest tests/test_staff_permission.py -v
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.main import app  # noqa: F401  (registers all ORM mappers)
from app.shared.core.rbac import Permission
from app.shared.db.session import AsyncSessionLocal
from app.domains.permissions.models import PermissionCatalog, RolePermission

pytestmark = pytest.mark.asyncio


async def test_staff_view_in_permission_enum():
    assert Permission.STAFF_VIEW.value == "staff:view"


async def test_staff_view_seeded_in_catalog():
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(
                select(PermissionCatalog).where(PermissionCatalog.key == "staff:view")
            )
        ).scalar_one_or_none()
    assert row is not None, "staff:view missing from permissions catalog"
    assert row.category == "staff"
    assert row.label_uz


async def test_staff_view_granted_to_no_role():
    """Spec decision #8 — default-deny. No role may inherit this key."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(RolePermission).where(RolePermission.permission_key == "staff:view")
            )
        ).scalars().all()
    assert rows == [], f"staff:view must not be role-granted, found {rows}"
