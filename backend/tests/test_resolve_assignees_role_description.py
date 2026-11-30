"""_resolve_assignees step 3 — pg_trgm match against role descriptions.

_resolve_assignees is typed `db: Any` and only ever calls `db.execute()`, so a
fake db that returns canned result objects exercises the resolution ORDER,
which is the actual logic under test. Real trgm scoring is Postgres's job.
"""
from __future__ import annotations

import uuid

import pytest

from app.celery.tasks.ai_task_agent_worker import _resolve_assignees

pytestmark = pytest.mark.asyncio

CREATOR = uuid.uuid4()


class _Row:
    """Stands in for a (User, score) row."""

    def __init__(self, uid, score):
        self._u = type("U", (), {"id": uid})()
        self._s = score

    def __iter__(self):
        return iter((self._u, self._s))

    def __getitem__(self, i):
        return (self._u, self._s)[i]


class _Result:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def first(self):
        return self._scalar

    def scalar_one_or_none(self):
        return self._scalar


class _FakeDb:
    """Returns queued results in order, one per execute() call."""

    def __init__(self, results):
        self._results = list(results)
        self.calls = 0

    async def execute(self, *_a, **_kw):
        self.calls += 1
        if self._results:
            return self._results.pop(0)
        return _Result()


async def test_description_match_resolves_assignee():
    """Role enum + Department both miss → description match wins.

    "hr" is a recognized _ROLE_ALIASES key (→ "bolim_boshlighi"), so step 1
    issues its query (and misses here) before falling through to Department
    and then description matching — exercising all three prior steps.
    """
    target = uuid.uuid4()
    db = _FakeDb([
        _Result(),                            # 1. Role enum → miss
        _Result(),                            # 2. Department.name → miss
        _Result(rows=[_Row(target, 0.80)]),   # 3. description → single hit
    ])
    assert await _resolve_assignees(db, "hr", CREATOR) == [target]


async def test_ambiguous_description_falls_back_to_creator():
    """Two near-equal scores (delta <= 0.05) → no confident pick."""
    a, b = uuid.uuid4(), uuid.uuid4()
    db = _FakeDb([
        _Result(),
        _Result(),
        _Result(rows=[_Row(a, 0.70), _Row(b, 0.68)]),
    ])
    assert await _resolve_assignees(db, "noaniq rol", CREATOR) == [CREATOR]


async def test_clear_winner_among_two_description_matches():
    """Delta > 0.05 → top scorer wins."""
    a, b = uuid.uuid4(), uuid.uuid4()
    db = _FakeDb([
        _Result(),
        _Result(),
        _Result(rows=[_Row(a, 0.90), _Row(b, 0.50)]),
    ])
    assert await _resolve_assignees(db, "moliya", CREATOR) == [a]


async def test_no_description_match_falls_back_to_creator():
    db = _FakeDb([_Result(), _Result(), _Result(rows=[])])
    assert await _resolve_assignees(db, "umuman mos kelmaydi", CREATOR) == [CREATOR]


async def test_description_step_skipped_when_role_is_none():
    """No assignee_role at all → straight to the creator fallback."""
    db = _FakeDb([])
    assert await _resolve_assignees(db, None, CREATOR) == [CREATOR]
