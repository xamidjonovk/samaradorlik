---
title: Token TTL Policy — Admin Control
tags: [auth, admin, security, tokens]
date: 2026-07-03
status: implemented
---

# Token TTL Policy — Admin Control

Admin-controllable session token lifetimes (TTL), editable from the admin panel
instead of `.env` + redeploy.

> [!note] Scope
> Only **session-length** TTLs are admin-editable: access token, web refresh,
> mobile refresh. The short-lived security tokens (bootstrap 2FA,
> password-change) stay fixed env constants — shown read-only in the panel.

## Storage

New singleton table `token_policy` (id=1), mirroring [[Audio System — Docker Services|SystemConfig]] pattern.

| Column | Default | Editable |
|---|---|---|
| `access_token_ttl_min` | 60 | ✅ (5–1440) |
| `refresh_token_ttl_days` | 30 | ✅ (1–365) |
| `mobile_refresh_ttl_days` | 90 | ✅ (1–365) |

Defaults mirror `Settings.*` env constants → behaviour unchanged until an admin edits.

## Flow

```mermaid
flowchart LR
  A[login/refresh/verify_2fa/change_password] --> B[get_token_policy db]
  B -->|cached 30s| C[ResolvedTokenPolicy]
  B -->|DB read| D[token_policy row]
  D -->|missing/error| E[env-constant fallback]
  C --> F[_issue_session_tokens]
  F --> G[JWT exp + Redis setex + expires_in]
```

- `backend/app/domains/auth/policy.py` — `get_token_policy(db)` loader: 30s
  in-process cache, `invalidate_cache()` on PUT, **hard fallback to env
  constants** on missing row or DB error (with `db.rollback()` so a failed read
  never poisons the caller's session → login can't 500 on a policy fault).
- `backend/app/domains/auth/api.py` — `_issue_session_tokens()` is the single
  source of truth so JWT `exp`, Redis `setex`, and `expires_in` never drift.

## Mobile vs web

The `mobile` flag on `LoginRequest`/`RefreshRequest` selects the TTL:

- Mobile Kotlin client (`AuthApi.LoginRequest`, `RefreshApi.RefreshRequest`)
  defaults `mobile = true` → gets `mobile_refresh_ttl_days`.
- Web omits it (`false`) → `refresh_token_ttl_days`.

> [!warning] Pre-existing dead code fixed
> Before this change `create_refresh_token(mobile=...)` had **no caller** — the
> `MOBILE_REFRESH_TOKEN_EXPIRE_DAYS` constant was dead. Mobile detection is now
> wired end-to-end via the request flag.

## API

- `GET /admin/token-policy` — read-only (returns env defaults if row missing;
  never INSERTs, avoiding a concurrent-first-read PK race).
- `PUT /admin/token-policy` — update + invalidate cache. Gated on
  `admin:settings` permission.

Applies to **newly-issued** tokens only. For an immediate kill-switch use the
per-user `token_version` bump (revoke sessions on the Users page).

## Frontend

`frontend/src/app/(app)/admin/token-policy/page.tsx` — react-query form, guarded
by `useHasPermission("admin:settings")` (deny-by-default + super_admin escape
hatch), Uzbek labels, live human-readable preview, read-only card for the fixed
security-token lifetimes.

## Migration & alembic head merge

`a8d1e2f3c4b5_token_policy_table.py` creates + seeds the table **and doubles as
a merge migration**: the repo had drifted to **6 alembic heads**, which breaks
`alembic upgrade head` (singular) — the exact command `scripts/init_db.py` runs
on deploy. This revision lists all six as `down_revision`, collapsing them back
to a single head. See [[Alembic single-head rule]].

> [!success] Fresh-deploy fix
> Before: `alembic upgrade head` → "Multiple head revisions are present".
> After: single head, deploy applies cleanly.
