"""Permissions admin API and /me endpoint.

Admin routes (/admin/permissions/*) gated by Permission.ADMIN_PERMISSIONS.
/me/permissions gated by authenticated user only.
"""
from __future__ import annotations

import uuid
from typing import Union
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.permissions import service as perm_service
from app.domains.permissions.models import (
    PermissionCatalog,
    RolePermission,
    UserPermissionOverride,
)
from app.domains.permissions.schemas import (
    MyPermissionsOut,
    PermissionOut,
    RoleMatrixOut,
    RolePermissionUpdate,
    UserOverridesUpdate,
    UserPermissionDetail,
    UserOverrideItem,
)
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission, Role
from app.shared.db.session import get_db

# Guard permission for all admin routes
_ADMIN_PERM = Permission.ADMIN_PERMISSIONS

router = APIRouter(tags=["permissions"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


async def _require_admin_perm(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency: user must have admin:permissions."""
    redis = _get_redis()
    allowed = await perm_service.has_permission(current_user, "admin:permissions", db=db, redis=redis)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing permission: admin:permissions")
    return current_user


def _build_diff(old_keys: set[str], new_keys: set[str]) -> dict:
    return {
        "added": sorted(new_keys - old_keys),
        "removed": sorted(old_keys - new_keys),
    }


# ---------------------------------------------------------------------------
# GET /admin/permissions — catalog list
# ---------------------------------------------------------------------------

@router.get("/admin/permissions", response_model=list[PermissionOut])
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_perm),
):
    result = await db.execute(
        select(PermissionCatalog).order_by(PermissionCatalog.category, PermissionCatalog.key)
    )
    return result.scalars().all()


# ---------------------------------------------------------------------------
# GET /admin/permissions/roles — role matrix
# ---------------------------------------------------------------------------

@router.get("/admin/permissions/roles", response_model=RoleMatrixOut)
async def get_role_matrix(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_perm),
):
    result = await db.execute(
        select(RolePermission.role, RolePermission.permission_key)
    )
    rows = result.all()

    matrix: dict[str, list[str]] = {r.value: [] for r in Role}
    for role, perm_key in rows:
        if role in matrix:
            matrix[role].append(perm_key)

    # Sort each list for stable output
    for role in matrix:
        matrix[role] = sorted(matrix[role])

    return RoleMatrixOut(roles=matrix)


# ---------------------------------------------------------------------------
# PUT /admin/permissions/roles/{role} — replace role's permission set
# ---------------------------------------------------------------------------

@router.put("/admin/permissions/roles/{role}", status_code=status.HTTP_200_OK)
async def update_role_permissions(
    role: str,
    body: RolePermissionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_perm),
):
    # Validate role is a known Role enum value
    valid_roles = {r.value for r in Role}
    if role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Unknown role: {role}. Must be one of {sorted(valid_roles)}")

    # Validate all keys exist in the permissions catalog
    if body.keys:
        result = await db.execute(
            select(PermissionCatalog.key).where(PermissionCatalog.key.in_(body.keys))
        )
        existing_keys = set(result.scalars().all())
        unknown = set(body.keys) - existing_keys
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown permission keys: {sorted(unknown)}")

    # Safety rail: SUPER_ADMIN must always keep core admin permissions
    if role == Role.SUPER_ADMIN.value:
        required = {"admin:permissions", "admin:users"}
        missing_required = required - set(body.keys)
        if missing_required:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot remove core admin permissions from super_admin: {sorted(missing_required)}",
            )

    new_keys = set(body.keys)

    # Load current set for diff
    old_result = await db.execute(
        select(RolePermission.permission_key).where(RolePermission.role == role)
    )
    old_keys = set(old_result.scalars().all())

    # Atomic replace: delete all existing, insert new
    await db.execute(delete(RolePermission).where(RolePermission.role == role))

    for perm_key in new_keys:
        db.add(RolePermission(
            role=role,
            permission_key=perm_key,
            granted_by_user_id=current_user.id,
        ))

    # Audit log
    diff = _build_diff(old_keys, new_keys)
    db.add(AuditLog(
        id=uuid.uuid4(),
        entity_type="role",
        entity_id=role,
        action="permission.role.update",
        old_data={"keys": sorted(old_keys)},
        new_data={"keys": sorted(new_keys), "diff": diff},
        user_id=current_user.id,
        user_email=current_user.email,
    ))

    await db.commit()

    # Cache invalidation
    redis = _get_redis()
    await perm_service.invalidate_role(role, db, redis)

    return {"role": role, "keys": sorted(new_keys), "diff": diff}


# ---------------------------------------------------------------------------
# GET /admin/permissions/users/{user_id}
# ---------------------------------------------------------------------------

@router.get("/admin/permissions/users/{user_id}", response_model=UserPermissionDetail)
async def get_user_permissions(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_perm),
):
    # Verify user exists
    target_user = (await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    # Role defaults
    role_result = await db.execute(
        select(RolePermission.permission_key).where(RolePermission.role == target_user.role.value)
    )
    role_defaults = sorted(role_result.scalars().all())

    # User overrides
    overrides_result = await db.execute(
        select(UserPermissionOverride).where(UserPermissionOverride.user_id == user_id)
    )
    override_rows = overrides_result.scalars().all()

    overrides_out = [
        UserOverrideItem(
            key=row.permission_key,
            allow=row.allow,
            reason=row.reason,
            granted_at=row.granted_at,
            granted_by_user_id=row.granted_by_user_id,
        )
        for row in override_rows
    ]

    # Effective permissions (use service — it will compute from DB same as resolution path)
    redis = _get_redis()
    # Invalidate to get fresh computation (not cached stale state for admin view)
    await perm_service.invalidate_user(user_id, redis)
    effective_set = await perm_service.get_effective_permissions(target_user, db=db, redis=redis)

    return UserPermissionDetail(
        role_defaults=role_defaults,
        overrides=overrides_out,
        effective=sorted(effective_set),
    )


# ---------------------------------------------------------------------------
# PUT /admin/permissions/users/{user_id} — replace overrides
# ---------------------------------------------------------------------------

@router.put("/admin/permissions/users/{user_id}", status_code=status.HTTP_200_OK)
async def update_user_overrides(
    user_id: UUID,
    body: UserOverridesUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_perm),
):
    # Verify user exists
    target_user = (await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )).scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    # Validate all keys exist
    if body.overrides:
        incoming_keys = [o.key for o in body.overrides]
        result = await db.execute(
            select(PermissionCatalog.key).where(PermissionCatalog.key.in_(incoming_keys))
        )
        existing_keys = set(result.scalars().all())
        unknown = set(incoming_keys) - existing_keys
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown permission keys: {sorted(unknown)}")

    # Load current overrides for diff
    old_result = await db.execute(
        select(UserPermissionOverride).where(UserPermissionOverride.user_id == user_id)
    )
    old_overrides = {row.permission_key: row.allow for row in old_result.scalars().all()}

    # Atomic replace
    await db.execute(delete(UserPermissionOverride).where(UserPermissionOverride.user_id == user_id))

    for override in body.overrides:
        db.add(UserPermissionOverride(
            user_id=user_id,
            permission_key=override.key,
            allow=override.allow,
            reason=override.reason,
            granted_by_user_id=current_user.id,
        ))

    new_overrides = {o.key: o.allow for o in body.overrides}
    diff = {
        "added": sorted(k for k in new_overrides if k not in old_overrides),
        "removed": sorted(k for k in old_overrides if k not in new_overrides),
        "changed": sorted(k for k in new_overrides if k in old_overrides and new_overrides[k] != old_overrides[k]),
    }

    # Audit log
    db.add(AuditLog(
        id=uuid.uuid4(),
        entity_type="user",
        entity_id=str(user_id),
        action="permission.user.update",
        old_data={"overrides": {k: v for k, v in old_overrides.items()}},
        new_data={"overrides": {k: v for k, v in new_overrides.items()}, "diff": diff},
        user_id=current_user.id,
        user_email=current_user.email,
    ))

    await db.commit()

    # Cache invalidation
    redis = _get_redis()
    await perm_service.invalidate_user(user_id, redis)

    return {"user_id": str(user_id), "overrides": len(body.overrides), "diff": diff}


# ---------------------------------------------------------------------------
# GET /me/permissions — effective permissions for current user
# ---------------------------------------------------------------------------

@router.get("/me/permissions", response_model=MyPermissionsOut)
async def my_permissions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    redis = _get_redis()
    effective = await perm_service.get_effective_permissions(current_user, db=db, redis=redis)
    return MyPermissionsOut(permissions=sorted(effective))
