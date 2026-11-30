"""Unit tests for the dynamic permission resolver (projects-srl1).

Tests: super_admin bypass, role-only grant, user grant, user deny over role grant,
missing perm, cache hit, cache miss → set, invalidate_user clears key.

Uses mocked DB and Redis — no real DB/network required.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.domains.permissions.service import (
    _cache_key,
    get_effective_permissions,
    has_permission,
    invalidate_user,
    invalidate_role,
)
from app.domains.permissions.nav import DEFAULT_NAV_KEYS
from app.shared.core.rbac import Permission, Role


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(role: Role, user_id=None, department_id=None):
    u = MagicMock()
    u.id = user_id or uuid4()
    u.role = role
    # Explicit, because a bare MagicMock attribute is truthy — that would make
    # the resolver run its department query and consume a canned result the
    # test did not intend for it. Department layering is covered separately in
    # test_permissions_nav.py.
    u.department_id = department_id
    return u


def make_db(role_keys=None, overrides=None, dept_overrides=None):
    """Build a mock AsyncSession that returns preset data.

    Call order in the resolver: role_permissions, then (only when the user has
    a department) department_permission_overrides, then user overrides.
    """
    db = AsyncMock()

    role_rows = MagicMock()
    role_rows.scalars.return_value.all.return_value = role_keys or []

    override_rows = MagicMock()
    # overrides is list of (key, allow)
    override_rows.all.return_value = overrides or []

    results = [role_rows]
    if dept_overrides is not None:
        dept_rows = MagicMock()
        dept_rows.all.return_value = dept_overrides
        results.append(dept_rows)
    results.append(override_rows)

    db.execute.side_effect = results
    return db


def make_redis(cached=None):
    """Build a mock Redis client."""
    r = AsyncMock()
    r.get = AsyncMock(return_value=json.dumps(list(cached)) if cached is not None else None)
    r.setex = AsyncMock()
    r.delete = AsyncMock()
    return r


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

async def test_super_admin_bypass():
    """SUPER_ADMIN must return True for any permission without hitting DB cache."""
    user = make_user(Role.SUPER_ADMIN)
    db = AsyncMock()
    # super_admin path queries the catalog table once
    catalog_result = MagicMock()
    catalog_result.scalars.return_value.all.return_value = ["task:create", "admin:permissions"]
    db.execute.return_value = catalog_result

    redis = make_redis()

    result = await has_permission(user, Permission.TASK_CREATE, db=db, redis=redis)
    assert result is True
    # Redis.get should NOT be called for super_admin
    redis.get.assert_not_called()


async def test_role_only_grant():
    """User gets permission from role set when no overrides exist."""
    user = make_user(Role.XODIM)
    db = make_db(role_keys=["task:read", "task:update", "blocker:create"])
    redis = make_redis()  # cache miss

    result = await has_permission(user, Permission.TASK_READ, db=db, redis=redis)
    assert result is True


async def test_role_missing_perm():
    """User does NOT have a permission not in their role set."""
    user = make_user(Role.XODIM)
    db = make_db(role_keys=["task:read"])
    redis = make_redis()

    result = await has_permission(user, Permission.TASK_DELETE, db=db, redis=redis)
    assert result is False


async def test_user_grant_over_role_miss():
    """User override (allow=True) grants permission even if role set lacks it."""
    user = make_user(Role.XODIM)
    db = make_db(role_keys=["task:read"], overrides=[("task:delete", True)])
    redis = make_redis()

    result = await has_permission(user, Permission.TASK_DELETE, db=db, redis=redis)
    assert result is True


async def test_user_deny_over_role_grant():
    """User override (allow=False) removes permission that role provides."""
    user = make_user(Role.RAHBAR)
    db = make_db(
        role_keys=["task:delete", "admin:users"],
        overrides=[("task:delete", False)],
    )
    redis = make_redis()

    # task:delete denied by override
    result = await has_permission(user, Permission.TASK_DELETE, db=db, redis=redis)
    assert result is False

    # admin:users still granted (no deny for it)
    # Reset DB mock for second call
    db2 = make_db(
        role_keys=["task:delete", "admin:users"],
        overrides=[("task:delete", False)],
    )
    redis2 = make_redis()
    result2 = await has_permission(user, Permission.ADMIN_USERS, db=db2, redis=redis2)
    assert result2 is True


async def test_cache_miss_sets_cache():
    """On a cache miss the effective set is persisted to Redis via SETEX."""
    user = make_user(Role.BOLIM_BOSHLIGHI)
    db = make_db(role_keys=["task:read", "task:create"])
    redis = make_redis()  # None from .get → cache miss

    await get_effective_permissions(user, db=db, redis=redis)

    redis.setex.assert_called_once()
    key, ttl, payload = redis.setex.call_args[0]
    assert key == _cache_key(user.id)
    assert ttl == 60
    stored = set(json.loads(payload))
    # This role grants no nav key, so the default sidebar is filled in before
    # caching — the cached set is what /me/permissions will serve.
    assert stored == {"task:read", "task:create"} | DEFAULT_NAV_KEYS


async def test_cache_hit_no_db():
    """On a cache hit the DB is NOT queried."""
    user = make_user(Role.XODIM)
    cached = {"task:read", "report:view"}
    redis = make_redis(cached=cached)
    db = AsyncMock()

    result = await get_effective_permissions(user, db=db, redis=redis)

    assert result == cached
    db.execute.assert_not_called()


async def test_invalidate_user_clears_key():
    """invalidate_user deletes exactly the user's cache key."""
    uid = uuid4()
    redis = make_redis()

    await invalidate_user(uid, redis)

    redis.delete.assert_called_once_with(_cache_key(uid))


async def test_invalidate_role_clears_all_users_with_role():
    """invalidate_role fans out to all users with that role."""
    uid1, uid2 = uuid4(), uuid4()
    db = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [uid1, uid2]
    db.execute.return_value = result_mock
    redis = make_redis()

    await invalidate_role("xodim", db, redis)

    redis.delete.assert_called_once_with(_cache_key(uid1), _cache_key(uid2))
