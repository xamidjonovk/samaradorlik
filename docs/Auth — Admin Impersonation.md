---
title: Auth — Admin Impersonation
tags: [auth, admin, security, rbac, audit, users]
date: 2026-09-21
status: shipped
---

# Auth — Admin Impersonation

Super admin enters the system **as another user** from the admin users panel
("Hisobiga kirish"), to see exactly what that user sees.

| Question | Answer |
|---|---|
| Who may start one | `Role.SUPER_ADMIN` only |
| Who may be targeted | any active non-`super_admin` user |
| Permissions inside | **full** — same as the target, no read-only mode |
| Token TTL | normal (not shortened) |
| How it ends | explicit terminate control, or token expiry |

> [!warning] ADMIN_USERS is deliberately NOT enough
> `Permission.ADMIN_USERS` is held by `rahbar` too. Impersonation is gated on
> the **role**, not that permission, so a rahbar cannot assume another account.
> Do not "harmonise" this with the rest of the users panel.

## Refusals

| Case | Code | Why |
|---|---|---|
| Target is `super_admin` | 403 | No lateral move at the top privilege level — the audit trail would be unreadable exactly where it matters most |
| Target is self | 400 | Nothing to impersonate |
| Already impersonating | 400 | Would nest `imp` claims and lose the original actor |
| Target missing / inactive | 404 | — |

## Token model — `sub` stays the target

The whole design rests on one decision: the impersonated token's `sub` is the
**target**, so every downstream permission check naturally sees the target and
no domain code needs to know impersonation exists. The acting admin is carried
alongside in an optional `imp` claim.

```
access/refresh JWT
  sub = target user id      ← all authz reads this
  imp = acting admin id     ← audit + UI banner only (absent on normal sessions)
```

Helper: `get_impersonator_id(token)` in `app/shared/core/security.py`.

> [!note] Refresh preserves `imp`
> `/auth/refresh` carries the claim across rotation. Without this a rotated
> session would silently shed its marking and the admin would keep acting as
> the target with no banner and no audit linkage. Refresh also returns **401**
> if the acting admin was since deleted, deactivated or demoted.

## Endpoints

| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/v1/auth/impersonate` | `{user_id, mobile?}` | Returns normal `TokenResponse` + `impersonator` |
| POST | `/v1/auth/impersonate/stop` | `{refresh_token}` | Revokes the impersonated refresh token, writes closing audit event |

> [!note] Why stop authenticates by refresh token
> `/impersonate/stop` deliberately does **not** use `get_current_user`. It
> authenticates with the impersonated *refresh* token so it still works after
> the impersonated access token has expired — otherwise the admin could be
> stranded inside the target's view.

`GET /v1/users/me` re-derives an `impersonator` field from the bearer token on
every call, so the banner survives a page reload (cookies alone cannot be
trusted for it).

## Audit

| Action | entity_type | user_id | entity_id |
|---|---|---|---|
| `impersonate_start` | `auth` | acting admin | target |
| `impersonate_stop` | `auth` | acting admin | target |

> [!warning] Residual risk — writes are recorded under the target
> Full write access was chosen deliberately, so actions taken inside an
> impersonated session are audited under the **target's** name. They can only
> be correlated back to the admin by timestamp against `impersonate_start`;
> individual audit rows carry no `acting_user_id`.
>
> Future improvement: thread the `imp` claim into the audit publisher so every
> row records who really acted.

## Frontend

`frontend/src/hooks/use-impersonation.ts` is the single client entry point.

```mermaid
flowchart TD
    A[Admin clicks Hisobiga kirish] --> B[stash admin tokens in sessionStorage]
    B --> C[POST /auth/impersonate]
    C --> D[swap cookies to impersonated pair]
    D --> E[full page reload]
    E --> F[target's view + warning banner]
    F --> G[Impersonatsiyani tugatish]
    G --> H[POST /auth/impersonate/stop]
    H --> I[restore stashed admin tokens]
    I --> J[reload back to /admin/users]
```

- The admin's own tokens are stashed **before** the cookie swap, otherwise the
  swap would overwrite the only copy.
- The reload is deliberate: react-query cache, the zustand store and open
  WebSockets all belong to the previous user. Rebuilding the page is more
  reliable than selectively invalidating them.
- The admin's own session is **not** revoked server-side — checking a user's
  view should not log the admin out of their own account.
- Full logout clears the stash, so a leftover stash cannot make the app think
  it is still impersonating.

| Surface | File |
|---|---|
| Row action + confirm dialog | `frontend/src/app/(app)/admin/users/page.tsx` |
| Warning banner | `frontend/src/app/(app)/layout.tsx` |
| Terminate control | `frontend/src/app/(app)/profile/page.tsx` (Xavfsizlik) |
| Session stash helpers | `frontend/src/lib/auth.ts` |

The row action is rendered only for `super_admin`, and hidden for
`super_admin` / self / inactive targets — the backend enforces the same rules
regardless.

## Tests

```bash
docker compose exec api pytest tests/test_auth_impersonation.py -q   # 7 passed
```

Covers: start succeeds, super_admin target refused, self refused, non-super_admin
caller refused, refresh preserves `imp`, stop revokes the token, stop rejects a
plain (non-impersonated) refresh token.

## Related gotcha found while testing this feature

Shipped in the same commit, surfaced while testing impersonation logins, but
it is a separate first-login/Telegram-gate issue, not impersonation itself —
see [[Auth — First-Login Gate Redirect Trap]] for the full writeup (the
`telegram_linked` / `password_changed_at` OR-gate, the per-user `localStorage`
dismissal fix, and the baked-prod-image debugging trap).

See also [[Session Auth — Plan]], [[Token TTL Policy — Admin Control]],
[[Users — Role Description]].
