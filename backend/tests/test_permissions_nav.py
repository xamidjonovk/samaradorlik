"""Nav permission resolution: role -> department -> user layering.

Covers the precedence rules the admin UI promises:
  * a department deny can be re-allowed for one user inside that department
  * a deny beats an allow within the same layer
  * a user with no nav key at all falls back to the default sidebar
"""

import json
from uuid import uuid4

import pytest

from app.domains.permissions import service as perm_service
from app.domains.permissions.nav import DEFAULT_NAV_KEYS, NAV_KEYS, nav_key
from app.shared.core.rbac import Role


# ---------------------------------------------------------------------------
# _apply_layer — one layer on top of another
# ---------------------------------------------------------------------------

def test_layer_allow_adds_and_deny_removes():
    base = {"a", "b"}
    assert perm_service._apply_layer(base, [("c", True), ("a", False)]) == {"b", "c"}


def test_deny_beats_allow_within_one_layer():
    """Same key allowed and denied in one layer — deny wins."""
    assert perm_service._apply_layer(set(), [("a", True), ("a", False)]) == set()


def test_empty_layer_changes_nothing():
    base = {"a", "b"}
    assert perm_service._apply_layer(base, []) == base


# ---------------------------------------------------------------------------
# _with_default_navs — the lock-out guard
# ---------------------------------------------------------------------------

def test_default_navs_granted_when_no_nav_key_present():
    effective = perm_service._with_default_navs({"task:create"})
    assert effective == {"task:create"} | DEFAULT_NAV_KEYS


def test_default_navs_not_added_when_a_nav_key_already_present():
    """One explicit nav key means the setup is intentional — do not top it up."""
    effective = perm_service._with_default_navs({nav_key("region")})
    assert effective == {nav_key("region")}


def test_default_navs_are_real_catalog_keys():
    assert DEFAULT_NAV_KEYS <= NAV_KEYS


# ---------------------------------------------------------------------------
# Full resolution through get_effective_permissions
# ---------------------------------------------------------------------------

class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def __iter__(self):
        return iter(self._rows)


class _FakeDB:
    """Returns canned rows per query, in the order the resolver issues them.

    The resolver runs: role_permissions, then department overrides (only when
    the user has a department), then user overrides.
    """

    def __init__(self, *results):
        self._results = list(results)
        self.query_count = 0

    async def execute(self, _stmt):
        self.query_count += 1
        return _FakeResult(self._results.pop(0))


class _FakeRedis:
    def __init__(self):
        self.store = {}

    async def get(self, key):
        return self.store.get(key)

    async def setex(self, key, _ttl, value):
        self.store[key] = value


class _FakeUser:
    def __init__(self, role=Role.XODIM, department_id=None):
        self.id = uuid4()
        self.role = role
        self.department_id = department_id


async def _resolve(user, db, redis):
    return await perm_service.get_effective_permissions(user, db=db, redis=redis)


@pytest.mark.asyncio
async def test_department_deny_is_re_allowed_for_a_single_user():
    """The headline requirement: dept-wide deny, one user exempted."""
    user = _FakeUser(department_id=uuid4())
    db = _FakeDB(
        [nav_key("tasks"), nav_key("kanban")],   # role grants both
        [(nav_key("kanban"), False)],            # department denies kanban
        [(nav_key("kanban"), True)],             # this user gets it back
    )

    effective = await _resolve(user, db, _FakeRedis())

    assert nav_key("kanban") in effective
    assert nav_key("tasks") in effective


@pytest.mark.asyncio
async def test_department_deny_applies_when_user_has_no_override():
    user = _FakeUser(department_id=uuid4())
    db = _FakeDB(
        [nav_key("tasks"), nav_key("kanban")],
        [(nav_key("kanban"), False)],
        [],
    )

    effective = await _resolve(user, db, _FakeRedis())

    assert nav_key("kanban") not in effective
    assert nav_key("tasks") in effective


@pytest.mark.asyncio
async def test_department_can_grant_a_key_the_role_lacks():
    user = _FakeUser(department_id=uuid4())
    db = _FakeDB(
        [nav_key("tasks")],
        [(nav_key("region"), True)],
        [],
    )

    effective = await _resolve(user, db, _FakeRedis())

    assert nav_key("region") in effective


@pytest.mark.asyncio
async def test_department_layer_skipped_when_user_has_no_department():
    """No department_id means only two queries — role and user."""
    user = _FakeUser(department_id=None)
    db = _FakeDB(
        [nav_key("tasks")],
        [],
    )

    effective = await _resolve(user, db, _FakeRedis())

    assert db.query_count == 2
    assert nav_key("tasks") in effective


@pytest.mark.asyncio
async def test_user_with_no_permissions_falls_back_to_default_sidebar():
    user = _FakeUser(department_id=None)
    db = _FakeDB([], [])

    effective = await _resolve(user, db, _FakeRedis())

    assert effective == DEFAULT_NAV_KEYS


@pytest.mark.asyncio
async def test_result_is_cached_after_resolution():
    user = _FakeUser(department_id=None)
    redis = _FakeRedis()
    db = _FakeDB([nav_key("tasks")], [])

    effective = await _resolve(user, db, redis)

    cached = json.loads(redis.store[f"perms:user:{user.id}"])
    assert set(cached) == effective


@pytest.mark.asyncio
async def test_cache_hit_skips_the_database_entirely():
    user = _FakeUser(department_id=None)
    redis = _FakeRedis()
    redis.store[f"perms:user:{user.id}"] = json.dumps([nav_key("region")])
    db = _FakeDB()  # any query would IndexError

    effective = await _resolve(user, db, redis)

    assert effective == {nav_key("region")}
    assert db.query_count == 0
