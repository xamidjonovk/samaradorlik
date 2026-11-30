---
title: Backend — Test Suite
tags:
  - backend
  - testing
  - pytest
  - runbook
date: 2026-07-29
status: live
---

# Backend Test Suite

How to run `backend/tests/`, and the isolation rules that keep it green.

> [!warning] Running from the host needs `backend/.env.test`
> The defaults in `app/shared/core/config.py` are docker-compose **service
> names** (`postgres`, `redis`, `kafka`, `minio`). Those only resolve inside
> the compose network. From the host you must use the published localhost
> ports, or every DB test dies with
> `socket.gaierror: [Errno -2] Name or service not known`.

## Running

```bash
cd backend
docker compose up -d postgres redis kafka minio   # from repo root
set -a && . ./.env.test && set +a
python -m pytest tests/ -q
```

`.env.test` remaps the five service URLs (Postgres, Redis, Celery broker,
Kafka, MinIO) to `localhost`. Celery's broker is a **separate** setting from
`REDIS_URL` — miss it and task-creating tests hang on kombu connect retries
instead of failing fast.

Running inside the `hokimiyat_api` container needs none of this.

### Host dependencies

`requirements.txt` is the source of truth, but a few packages are easy to
miss locally and each one silently disables a slice of the suite:

- `pyotp`, `qrcode` — else `test_telegram_link` and friends fail to collect
- `celery`, `croniter` — else anything importing `app.main` fails
- `google-genai`, `firebase-admin`

(The Telegram bot needs no SDK — `app/domains/telegram/bot.py` long-polls the
HTTP API with plain `httpx`.)

> [!note] Alembic is not installed on the host
> Run migration commands in the container:
> `docker exec hokimiyat_api sh -c "cd /app && alembic check"`.
> On the host, `import alembic` picks up the local `backend/alembic/`
> **directory** instead of the package, which is a confusing failure.
> `backend/` is bind-mounted to `/app`, so model edits take effect with no
> rebuild or restart.

## Migration hygiene

`alembic check` is **clean** as of 2026-07-29 (`samaradorlik-dx7`) — keep it
that way, because a permanently-red check hides real drift.

Every index that exists in the database must also be declared on its ORM
model, or autogenerate will propose **dropping** it. When adding an index in
raw migration SQL, declare it on the model in the same commit, copying the
predicate, operator class and column order verbatim from `pg_indexes`:

```python
__table_args__ = (
    Index("uq_task_flags_active", "task_id", "flag_type",
          unique=True, postgresql_where=text("resolved_at IS NULL")),
    Index("ix_users_full_name_trgm", "full_name",
          postgresql_using="gin", postgresql_ops={"full_name": "gin_trgm_ops"}),
)
```

> [!warning] `unique=True` + `index=True` on one column is a single index
> SQLAlchemy collapses them into one unique index. If the DB has a separate
> UNIQUE **constraint** plus a plain index (as `pipeline_runs.session_id`
> does), declare the constraint in `__table_args__` and leave only
> `index=True` on the column.

> [!warning] Exactly one alembic head
> The backend must have a single head (currently `f1a2b3c4d5e6`). Chain new
> migrations off the true tip — a second head breaks fresh deploys. Check
> with `docker exec hokimiyat_api sh -c "cd /app && alembic heads"`.

## Async loop scope

`pytest.ini` sets:

```ini
asyncio_default_fixture_loop_scope = session
asyncio_default_test_loop_scope = session
```

The DB tests share the module-level engine in `app/shared/db/session.py`, so
every test and fixture must run on **one** event loop.

> [!warning] Do not reintroduce an `event_loop` fixture override
> pytest-asyncio **1.0 removed** that hook. An override is now *silently
> ignored* — each test gets a fresh loop while sharing one asyncpg pool, and
> the suite fails with `got Future attached to a different loop` /
> `InterfaceError: another operation is in progress`. The settings above are
> the supported mechanism. See [[Backend — Test Isolation Rules]].

## Isolation rules

See [[Backend — Test Isolation Rules]] for the `sys.modules` stubbing
contract that worker unit tests must follow.

## Known state (2026-07-29)

| Metric | Value |
|---|---|
| Collection errors | 0 |
| Full-suite | 193 failed, 262 passed, 7 skipped |
| Sum of per-file runs | ~48 failed |

The gap between those last two rows is the point: roughly **145 failures are
order-dependent**, not real defects. Dominant symptom is `403 Permission
denied` from the RBAC/permission-cache path, plus fixtures sharing one live
Postgres with no per-test rollback. Tracked as `samaradorlik-xfa`.

> [!note] Judge a change by per-file runs
> Until `xfa` is fixed, a full-suite red does not mean your change broke
> something. Run the affected file on its own to get a trustworthy signal.

## CI

`.github/workflows/backend-ci.yml` currently runs **only** `import-linter`.
The test suite has never run in CI, which is how the pytest-asyncio 1.x
breakage and the stub pollution went unnoticed. Wiring the suite into CI
should wait until `samaradorlik-xfa` lands, otherwise it starts permanently
red.
