---
title: Backend — Test Isolation Rules
tags:
  - backend
  - testing
  - pytest
  - conventions
date: 2026-07-29
status: live
---

# Test Isolation Rules

The contract worker unit tests must follow when they fake modules. Companion
to [[Backend — Test Suite]].

## The problem

Worker tests (`test_stt_worker`, `test_ai_analysis_worker`,
`test_ai_task_agent_worker`, `test_audio_reaper`, `test_audio_gemini_e2e`,
`test_analyze_response_worker`, `test_audio_api`) run without infrastructure
by injecting fake `app.*` and third-party modules into `sys.modules`, then
loading the module under test via `importlib`.

Injecting is fine. **Not restoring is the bug.** The stubs then persist for
the whole pytest session, so every *real* test module imported afterwards
gets the fakes:

```
ModuleNotFoundError: No module named 'app.domains.auth'
TypeError: 'coroutine' object is not subscriptable
sqlalchemy.exc.ArgumentError: Executable SQL or text() construct expected,
                              got <MagicMock ...>
```

The `coroutine` ones come from a stubbed `app.shared.db.session` handing out
an `AsyncMock`, so `db.execute()` returns a coroutine instead of a `Result`.

This cost the suite **186 collection errors** (`samaradorlik-u7n`).

## The rule

Never write `sys.modules[...] = stub` directly in a test. Use
`tests/_stub_isolation.StubRecorder`, which snapshots and undoes everything.

```python
from tests._stub_isolation import StubRecorder

_stubs = StubRecorder()

def _inject_stubs():
    _stubs.set("celery", celery_mod)          # setdefault semantics
    _stubs.force("app.shared.db.session", m)  # unconditional overwrite
    _stubs.ensure_package("app.shared.db")    # placeholder parent package
    _stubs.patch_attr(sqlalchemy, "select", mock)  # in-place attr on a REAL module

_inject_stubs()

try:
    _spec.loader.exec_module(_mod)
finally:
    _stubs.restore()          # MUST be in finally


@pytest.fixture(autouse=True)
def _stub_modules():
    """Stubs live only while a test in THIS module runs."""
    _stubs.reinstall()
    try:
        yield
    finally:
        _stubs.restore()
```

The autouse fixture is required because these tests also reach into
`sys.modules` at runtime — `patch("app.shared.db.session.AsyncSessionLocal")`,
`sys.modules["app.shared.core.config"].settings`. The stubs must be live
during their own tests but absent while other modules import.

## Three non-obvious traps

> [!warning] 1. Restoring `sys.modules` is only half of it
> `from pkg import sub` reads the **attribute** `sub` on the parent package
> object, which the import machinery binds independently. Restore both, or a
> later `import app.shared.db.session` keeps the AsyncMock.

> [!warning] 2. Placeholder parents must be removed — but only yours
> A placeholder `app.domains.auth` left behind makes a later real
> `import app.domains.auth.deps` fail with *"is not a package"*. Remove only
> the ones you created; leave a genuinely-imported package alone.

> [!warning] 3. In-place writes to real modules leak too
> `sqlalchemy.select = MagicMock()` is not a `sys.modules` swap, so
> snapshotting `sys.modules` misses it entirely — and it corrupts real
> SQLAlchemy for every later DB test. Use `StubRecorder.patch_attr`.

## Rejected approach

> [!danger] Do not add a conftest hook that deletes `app.*` stubs
> A `pytest_collectstart` hook that deletes stubs between modules has correct
> *timing* (it does observe all 12 leaked entries) but modules already
> imported keep references to the deleted objects. Suite errors went
> **152 → 201**. This was tried; don't retry it.

## Prefer real modules over hand-mirrored stubs

`test_audio_api.py` used to hand-copy `app/domains/audio/api.py`'s Pydantic
schemas. They rotted whenever `api.py` grew an import, and a drift-guard
`pytest.skip(allow_module_level=True)` silently disabled the entire file
(`samaradorlik-16q`).

It now imports the **real** `app.domains.audio.schemas` — that module only
needs pydantic plus three enums, so there is one copy of the contract and
schema drift cannot recur. Only genuine infrastructure stays stubbed: MinIO,
Kafka, db session, auth deps, and ORM classes used for `select()`.

> [!note] Never silently skip on ImportError
> A module-level skip that hides a broken import turns a loud failure into
> invisible zero coverage. Let it fail.

## Fixtures and the shared database

DB tests run against one live Postgres with no per-test rollback.

- Make fixture rows unique (uuid-suffixed usernames/emails).
- Delete exactly what you inserted, tracked **by id**, in teardown.
- Never blanket-delete a table — e.g. `task_flow_rules` holds a real seeded
  "Hokim" row that must survive.
- Seeding global singleton rows can make *other* files pass or fail
  spuriously. Scope narrowly (see `samaradorlik-ai4`: role-scoped
  `TaskFlowRule`s, never a `scope_role=NULL` wildcard).

Remaining cross-test contention is tracked as `samaradorlik-xfa`.
