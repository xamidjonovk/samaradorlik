---
title: RBAC — Dynamic Permissions Plan
tags: [rbac, permissions, plan, security, admin]
date: 2026-05-12
status: planned
---

# RBAC — Dynamic Permissions Plan

## Problem

Permissions are currently hardcoded in `backend/app/shared/core/rbac.py` (`Permission` enum + static `ROLE_PERMISSIONS` dict). Any change requires a code deploy. Need admin-managed permissions assignable **by role** or **per user**.

Also: hardcoded `current_user.role == Role.X` / `role in (...)` checks are scattered across ~10 backend files and ~9 frontend files. Those bypass the permission system and must be migrated to `has_permission`.

Related: [[Audio System — Plan]] (existing domain pattern), [[Startup Module — Plan]] (admin module precedent), [[Startup Module — Status]] (first consumer of dynamic startup:* permission keys).

## Goals

1. Catalog of permission keys persisted in DB, seeded from current enum.
2. Role → permissions matrix editable in admin UI (Tab A).
3. Per-user grant/deny overrides on top of role defaults (Tab B).
4. `has_permission(user, perm)` resolves DB-backed effective set with cache.
5. `SUPER_ADMIN` cannot be locked out — escape hatch always allowed.
6. Frontend gating via `usePermissions()` hook, no role-string compares.
7. All permission writes audited.

## Non-goals (this phase)

- Department-scoped permissions (e.g. "can edit tasks only in dept X"). Stays in domain logic.
- Object-level ACLs (per-task ownership). Stays in domain logic.
- Permission groups / hierarchies beyond role + user override.
- Migration of every hardcoded `user.role ==` site in one swing — that's a follow-up audit task.

## Stack decisions

| Decision | Choice | Tradeoff |
|---|---|---|
| Storage | PostgreSQL via SQLAlchemy 2.x async + Alembic | matches existing stack — no new tech |
| Cache | Redis with 60s TTL per user, key `perms:user:{id}` | one network hop per request; explicit invalidation on write; survives process restarts (unlike LRU). Sacrifices micro-latency for correctness and multi-worker safety |
| Cache invalidation | Write path deletes `perms:user:{id}` for affected users; role write fans out by querying all users with that role | Bounded fanout; acceptable since role writes are admin-rare |
| Permission key shape | `category:action` string (e.g. `task:create`) — already the enum format | Stable contract for code; can extend without enum changes |
| Effective resolution | `role_perms ∪ user_grants \ user_denies`, then SUPER_ADMIN bypass | Predictable; admin can both grant and deny on top of role |
| Frontend state | `@tanstack/react-query` for `/v1/me/permissions` (already in repo). No zustand for this — single source via query cache | Reuses existing pattern (see `frontend/src/lib/auth.ts`) |

## Schema

Three new tables, chained off `cc03dd04ee05_decouple_startups_from_users`.

```sql
-- catalog of all permission keys known to the system
CREATE TABLE permissions (
    key VARCHAR(64) PRIMARY KEY,            -- e.g. "task:create"
    category VARCHAR(32) NOT NULL,          -- e.g. "task" (derived from key for grouping)
    label_uz VARCHAR(128) NOT NULL,
    label_ru VARCHAR(128) NOT NULL,
    label_en VARCHAR(128) NOT NULL,
    description TEXT,
    is_system BOOLEAN NOT NULL DEFAULT TRUE,  -- TRUE = seeded from enum, cannot delete via UI
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX ix_permissions_category ON permissions(category);

-- role → permission mapping (replaces ROLE_PERMISSIONS dict)
CREATE TABLE role_permissions (
    role VARCHAR(32) NOT NULL,                -- matches Role enum values
    permission_key VARCHAR(64) NOT NULL REFERENCES permissions(key) ON DELETE CASCADE,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    granted_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    PRIMARY KEY (role, permission_key)
);
CREATE INDEX ix_role_permissions_role ON role_permissions(role);

-- per-user grants and denies on top of role defaults
CREATE TABLE user_permission_overrides (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    permission_key VARCHAR(64) NOT NULL REFERENCES permissions(key) ON DELETE CASCADE,
    allow BOOLEAN NOT NULL,                   -- TRUE = grant, FALSE = deny
    reason TEXT,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    granted_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    PRIMARY KEY (user_id, permission_key)
);
CREATE INDEX ix_user_permission_overrides_user ON user_permission_overrides(user_id);
```

> [!note]
> `role` is a plain `VARCHAR(32)` not an enum FK — keeps Alembic migrations decoupled from the `Role` Python enum. Service layer validates against `Role`.

## Resolution flow

```mermaid
flowchart TD
    A[has_permission user, perm] --> B{user.role == SUPER_ADMIN?}
    B -- yes --> Z[Allow]
    B -- no --> C[Redis GET perms:user:id]
    C -- hit --> D{perm in cached set?}
    C -- miss --> E[Load from DB:<br/>role_permissions WHERE role=user.role<br/>UNION user_permission_overrides WHERE user_id=user.id]
    E --> F[Apply: role_set ∪ grants \ denies]
    F --> G[Redis SETEX perms:user:id 60 effective_set]
    G --> D
    D -- yes --> Z
    D -- no --> Y[Deny 403]
```

Write path invalidation:

```mermaid
flowchart LR
    W1[PUT /admin/permissions/users/id] --> I1[DEL perms:user:id]
    W2[PUT /admin/permissions/roles/role] --> Q[Query users WHERE role=role]
    Q --> I2[DEL perms:user:id for each]
```

## API

All under `backend/app/domains/permissions/` (new domain module, mirrors `domains/audit/` layout).

| Method | Path | Gate | Purpose |
|---|---|---|---|
| GET | `/v1/admin/permissions` | `admin:permissions` | Catalog list (key, category, labels, description) |
| GET | `/v1/admin/permissions/roles` | `admin:permissions` | Matrix: `{role: [keys...]}` for all roles |
| PUT | `/v1/admin/permissions/roles/{role}` | `admin:permissions` | Body `{keys: [...]}` — replaces role's set atomically |
| GET | `/v1/admin/permissions/users/{user_id}` | `admin:permissions` | `{role_defaults: [...], overrides: [{key, allow, reason}], effective: [...]}` |
| PUT | `/v1/admin/permissions/users/{user_id}` | `admin:permissions` | Body `{overrides: [{key, allow, reason?}]}` — replaces user's overrides |
| GET | `/v1/me/permissions` | authenticated | Flat `{permissions: [keys...]}` for the current user |

New permission key: `admin:permissions` — initially granted only to `SUPER_ADMIN`.

## Permission resolution service

`backend/app/shared/core/rbac.py` evolves:

```python
async def has_permission(user: User, permission: str, *, db: AsyncSession, redis) -> bool: ...
def require_permission(permission: str): ...  # FastAPI Depends factory
```

- `Permission` enum is kept as the **source of system permission keys** for seeding and type hints — code calls `has_permission(user, Permission.TASK_CREATE)` (enum→string).
- Old sync `has_permission(role, perm)` is removed. Call sites migrate.
- `require_permission` becomes an `async def` dependency that resolves `db` + `redis` from FastAPI deps.

> [!warning]
> Removing the sync signature is a breaking change across 10 backend files. The migration task (BD-3 below) is gated by the resolver task (BD-2) and must update all call sites in one PR to keep main green.

## Frontend

### Route

`frontend/src/app/(app)/admin/permissions/page.tsx` with two tabs:

> [!note]
> The permission matrix table groups rows by category using `Array.from(grouped.entries()).map(([category, perms]) => ...)`. The outer map element must use `<Fragment key={category}>` — shorthand `<>` cannot carry a `key` prop, which causes React to silently read the key from the inner `<tr>` and emit unkeyed-child warnings. Fixed `1d79523`. Use `Fragment` (named import) for any future keyed wrapper in this file.

- **Tab A — Roles**: table, rows = permissions grouped by category, columns = roles. Checkbox per cell. "Save" per row (one PUT per role touched) or bulk.
- **Tab B — Users**: user picker → effective view: role defaults (read-only with role badge) + grant/deny chips per permission. Save = PUT overrides.

Sidebar entry in `frontend/src/app/(app)/layout.tsx` under admin, gated by `useHasPermission("admin:permissions")`.

### Hook

`frontend/src/hooks/use-permissions.ts`:

```ts
export function usePermissions(): { data: Set<string>; isLoading: boolean }
export function useHasPermission(key: string): boolean
```

- Backed by `useQuery({ queryKey: ["me", "permissions"], staleTime: 60_000 })`.
- Invalidate on login/logout (already wired via auth store).

### Migration of existing hardcoded role checks

Audit task lists the 19 frontend + 36 backend sites. Migration is **incremental** and split into batches; this plan only commits to migrating admin pages as proof in Phase 1.

## Safety rails (enforced in service layer)

1. SUPER_ADMIN role's permission set **always** includes `admin:permissions` and `admin:users` — service rejects PUTs that remove them.
2. Cannot delete or demote the **last** active `SUPER_ADMIN` user (existing user-delete code may already enforce; the audit task confirms).
3. All permission writes append an `AuditLog` row with `action=permission.role.update` or `permission.user.update`, including diff (added/removed keys).
4. PUT role endpoint validates `role` value against `Role` enum strings → 400 if unknown.
5. PUT user overrides validates every `key` exists in `permissions` table → 400 if unknown.

## Seeding

Alembic data migration in the same revision as the schema:

1. Insert one row per `Permission` enum value into `permissions` with `is_system=TRUE` (labels seeded uz=key for now; admin can edit later — separate epic).
2. Insert `admin:permissions` row (the new system perm).
3. For each `(role, set)` in `ROLE_PERMISSIONS`, insert into `role_permissions`.
4. Insert `(SUPER_ADMIN, admin:permissions)` into `role_permissions`.
5. Idempotent: `ON CONFLICT DO NOTHING`.

## Phase plan

**Phase 1 (this epic):**

1. DB schema + Alembic migration + seed
2. Resolver service + Redis cache
3. Backend API (admin + me)
4. Audit-of-existing-call-sites task (output: inventory + follow-up issues)
5. `/admin/permissions` route skeleton + sidebar entry
6. Role matrix UI (Tab A)
7. User overrides UI (Tab B)
8. `usePermissions` hook
9. Migrate admin pages (5 sites) as proof
10. Safety-rail unit tests
11. E2E smoke

**Phase 2 (out of scope here, file as epic later):**

- Migrate remaining frontend role-string checks (per batch from audit)
- Migrate remaining backend role-string checks (per batch from audit)
- Department-scoped permissions
- Permission groups / hierarchies if requested

## Open questions

- Should `KUZATUVCHI` (observer) be able to receive grants that elevate them? Current design says yes — overrides work for any role. Service layer doesn't restrict by role.
- Label localization workflow: do we want a separate `/admin/permissions/labels` editor, or just seed labels and edit via DB? Phase 2 decision.

## BD issues

Filed in dependency order — first ready is the DB schema task. See `bd ready` after seeding.
