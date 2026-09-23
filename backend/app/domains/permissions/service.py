"""Permission resolution service — DB-backed with Redis cache.

Resolution order:
1. SUPER_ADMIN → always True (escape hatch).
2. Redis GET perms:user:{id} → if hit, check membership.
3. DB miss: load role_permissions, department_permission_overrides and
   user_permission_overrides, then layer them most-general to most-specific:

       role_set  →  apply department allow/deny  →  apply user allow/deny

   Within one layer a deny beats an allow. A more specific layer overrides a
   broader one outright, so a department-level deny can be re-allowed for a
   single user — which is exactly what the admin UI promises. Departments
   match exactly; a grant on a parent department does not reach its children.
4. If the result holds no nav:* key at all, grant DEFAULT_NAV_KEYS so an
   incomplete setup cannot lock a user out of every page.
5. SETEX perms:user:{id} 60 seconds.

Write-path helpers invalidate the cache so callers see fresh data within 60s.
"""
from __future__ import annotations

import json
from typing import Union
from uuid import UUID

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.permissions.nav import DEFAULT_NAV_KEYS, NAV_KEYS
from app.shared.core.rbac import Permission, Role

_CACHE_TTL = 60  # seconds
_KEY_PREFIX = "perms:user:"


def _cache_key(user_id: UUID) -> str:
    return f"{_KEY_PREFIX}{user_id}"


def _apply_layer(base: set[str], rows) -> set[str]:
    """Layer ``rows`` of ``(permission_key, allow)`` on top of ``base``.

    Within the layer a deny beats an allow for the same key; the layer as a
    whole overrides whatever the broader layer below it decided.
    """
    grants: set[str] = set()
    denies: set[str] = set()
    for perm_key, allow in rows:
        (grants if allow else denies).add(perm_key)
    return (base | grants) - denies


def _with_default_navs(effective: set[str]) -> set[str]:
    """Fall back to the default sidebar when no nav key survived resolution.

    Without this an empty or half-configured permission table would leave the
    user with a sidebar holding nothing to click.
    """
    if effective & NAV_KEYS:
        return effective
    return effective | DEFAULT_NAV_KEYS


async def get_effective_permissions(
    user,  # User model instance
    *,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> set[str]:
    """Return the effective permission set for the given user.

    SUPER_ADMIN always gets all known permission keys from the DB plus
    the full static Permission enum — so it never loses a permission
    even if DB state is wrong.
    """
    from app.domains.permissions.models import (
        DepartmentPermissionOverride,
        PermissionCatalog,
        RolePermission,
        UserPermissionOverride,
    )

    if user.role == Role.SUPER_ADMIN:
        # Escape hatch: load catalog so we get dynamic keys too.
        result = await db.execute(select(PermissionCatalog.key))
        db_keys: set[str] = set(result.scalars().all())
        # Always include the static enum values as a hard floor.
        enum_keys: set[str] = {p.value for p in Permission}
        return db_keys | enum_keys

    # 1. Try cache.
    raw = await redis.get(_cache_key(user.id))
    if raw is not None:
        return set(json.loads(raw))

    # 2. Load from DB.
    # Role-level grants.
    # user.role is a Role enum — use .value for the DB string comparison
    role_value = user.role.value if hasattr(user.role, "value") else str(user.role)
    role_result = await db.execute(
        select(RolePermission.permission_key).where(
            RolePermission.role == role_value
        )
    )
    role_set: set[str] = set(role_result.scalars().all())

    effective = set(role_set)

    # Department layer — exact match on the user's department, no tree walk.
    if getattr(user, "department_id", None) is not None:
        dept_result = await db.execute(
            select(
                DepartmentPermissionOverride.permission_key,
                DepartmentPermissionOverride.allow,
            ).where(DepartmentPermissionOverride.department_id == user.department_id)
        )
        effective = _apply_layer(effective, dept_result.all())

    # Per-user layer — the most specific, so it wins over the department.
    override_result = await db.execute(
        select(UserPermissionOverride.permission_key, UserPermissionOverride.allow).where(
            UserPermissionOverride.user_id == user.id
        )
    )
    effective = _apply_layer(effective, override_result.all())

    effective = _with_default_navs(effective)

    # 3. Cache for 60s.
    await redis.setex(_cache_key(user.id), _CACHE_TTL, json.dumps(list(effective)))

    return effective


async def has_permission(
    user,
    permission: Union[str, Permission],
    *,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> bool:
    """DB-backed permission check with Redis caching.

    SUPER_ADMIN always returns True regardless of DB state.
    """
    if user.role == Role.SUPER_ADMIN:
        return True

    perm_key = permission.value if isinstance(permission, Permission) else permission
    effective = await get_effective_permissions(user, db=db, redis=redis)
    return perm_key in effective


# ---------------------------------------------------------------------------
# Cache invalidation helpers (called by the API write path)
# ---------------------------------------------------------------------------

async def invalidate_user(user_id: UUID, redis: aioredis.Redis) -> None:
    """Remove cached permissions for a single user."""
    await redis.delete(_cache_key(user_id))


async def invalidate_department(
    department_id: UUID, db: AsyncSession, redis: aioredis.Redis
) -> None:
    """Invalidate cached permissions for every user in the given department.

    Exact match only, mirroring the resolution rule — child departments are
    unaffected because a parent's grants never reached them.
    """
    from app.domains.users.models import User

    result = await db.execute(
        select(User.id).where(
            User.department_id == department_id, User.deleted_at.is_(None)
        )
    )
    user_ids = result.scalars().all()
    if user_ids:
        await redis.delete(*[_cache_key(uid) for uid in user_ids])


async def invalidate_role(role: str, db: AsyncSession, redis: aioredis.Redis) -> None:
    """Invalidate permissions cache for every user that has the given role.

    Fans out by querying users table; acceptable because role writes are rare
    admin operations.
    """
    from app.domains.users.models import User
    from app.shared.core.rbac import Role as RoleEnum
    from sqlalchemy import select

    # Resolve role string to enum value for SQLAlchemy typed comparison
    try:
        role_enum = RoleEnum(role)
    except ValueError:
        return  # Unknown role — nothing to invalidate

    result = await db.execute(
        select(User.id).where(User.role == role_enum, User.deleted_at.is_(None))
    )
    user_ids = result.scalars().all()
    if user_ids:
        keys = [_cache_key(uid) for uid in user_ids]
        await redis.delete(*keys)
