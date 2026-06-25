---
title: Database — Bootstrap & Seed Migration
tags: [database, migrations, deployment, initialization]
date: 2026-06-25
status: implemented
---

# Database — Bootstrap & Seed Migration

> [!success] Idempotent seed migration for fresh database initialization
> Automatically runs on first deployment. Makes the app usable out of the box
> without manual SQL or post-deployment setup.

## Problem Solved

When deploying to a fresh server, `alembic upgrade head` creates all schema tables but leaves operational tables **empty**:
- No admin account to log in with
- `system_config` singleton missing (work hours, timezone)
- No root department hierarchy
- Assignment policy is default-deny, so even Rahbar cannot assign tasks
- App is **completely broken** without manual intervention

## Solution: Idempotent Seed Migration

**Migration ID:** `m6n7o8p9q0r1` (Revises: `k5l6m7n8o9p0`)

### What It Seeds

1. **`system_config`** (id=1)
   - work_start_hour: 9
   - work_end_hour: 18
   - work_days: [0, 1, 2, 3, 4] (Mon–Fri)
   - timezone: Asia/Tashkent

2. **`departments`** — root "Hokimiyat"
   - id: `00000000-0000-0000-0000-0000000000d1` (stable UUID)
   - code: "HQ" (unique, idempotent guard)

3. **`users`** — SUPER_ADMIN bootstrap account
   - id: `00000000-0000-0000-0000-0000000000a1` (stable UUID)
   - username, email, password: **env-overridable** (see below)
   - must_change_password: `true` (force operator to rotate on first login)
   - Credentials guarded by username (re-runs never duplicate or re-hash)

4. **`task_flow_rules`** — default permissive rules
   - **RAHBAR:** org-wide assignment (allow_cross_dept=true)
   - **BO'LIM BOSHLIG'I:** own department only (allow_cross_dept=false)
   - Guarded by name (re-runs do not duplicate)
   - Without these rules, default-deny policy blocks all assignment

### Idempotence Guarantees

Every insert uses `ON CONFLICT ... DO NOTHING` or conditional `WHERE NOT EXISTS`:
- Re-running `alembic upgrade head` on an already-seeded database is a **no-op**
- Cross-server deploys **preserve referential identity** via stable UUIDs
- Safe to re-apply in CI/CD or troubleshooting workflows

### Environment Variables

Bootstrap admin credentials are **environment-configurable**:

| Variable | Default | Example |
|---|---|---|
| `ADMIN_USERNAME` | admin | `operator@hokimiyat` |
| `ADMIN_EMAIL` | admin@hokimiyat.uz | `ops@hokimiyat.uz` |
| `ADMIN_PASSWORD` | Admin1234! | (custom strong password) |

Override in docker-compose or k8s deployment before first `alembic upgrade head`.

## Integration with Deployment

### Docker Compose

`docker-compose.yml` **api** service now runs migrations on startup:

```yaml
command: sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
```

- Migrations execute **before** the app server starts
- Confined to **api service only** (celery-worker does not race)
- Health check waits for migrations + server readiness

### Where Permissions Come From

Permissions and role definitions are already seeded by **migration `dd04ee05ff06`**. This migration intentionally does NOT touch them—only bootstrap operational rows.

## Downgrade Behavior

The migration provides a safe `downgrade()` that deletes:
- Both default task_flow_rules (by name)
- The bootstrap SUPER_ADMIN user
- The Hokimiyat root department
- The system_config singleton

Downgrading is **only for development** (reversing to test schema evolution).

## Related

- [[Task Flow — Assignment Rules]] (the default rules seeded here)
- [[RBAC — Migration Inventory]] (permissions already in place)
- Database schema migrations live in `backend/alembic/versions/`
