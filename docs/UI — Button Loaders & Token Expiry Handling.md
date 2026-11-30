---
title: UI — Button Loaders & Token Expiry Handling
tags: [frontend, ux, auth, tokens]
date: 2026-06-29
status: done
---

# Button Loaders & Token Expiry Handling

Press-feedback on every async submit/action button + reliable auto-refresh/logout on token expiry. bd: `samaradorlik-uqr`.

## Button loading primitive

`frontend/src/components/ui/button.tsx` gained a `loading?: boolean` prop.

- When `loading` → renders a spinning `Loader2`, sets `disabled`, sets `aria-busy`, keeps the label children.
- Ignored when `asChild` (Slot needs a single child).
- Usage: `<Button loading={mutation.isPending}>Saqlash</Button>`.

> [!note] Convention
> Split combined conditions: `loading={pending}` for in-flight state, keep validation in `disabled` (e.g. `loading={saving} disabled={!name.trim()}`). Cancel/close buttons use `disabled={pending}`, not `loading` — they should grey out, not spin.

Swept across **34 files / 60 buttons** (auth flows, task create/drawer, admin pages, startups, meetings, review, region).

## Login "stuck" fix

`react-hook-form`'s `isSubmitting` drops the instant `onSubmit` returns, but `router.push("/dashboard")` then takes seconds to render → button looked idle. Fix: a `redirecting` state set right before every `router.push`, never reset (component unmounts on nav). Button stays `loading` through the transition. Same pattern in `login`, `change-password`, `setup-2fa`.

## Token expiry — auto refresh / logout

> [!warning] Root cause
> Two HTTP stacks: **axios** (`shared/src/api/index.ts`, used by most pages) and **fetch** (`frontend/src/lib/apiClient.ts`, audio/vo). The reactive axios 401-refresh updated only the cookies — it never re-armed `authStore.accessExpiresAt`. So the proactive refresh timer and `useVisibilityRefresh` stayed dead, and the session silently died on the next 401, forcing a **manual logout**.

Fixes in `shared/src/api/index.ts`:

- `TokenAdapter.setTokens(access, refresh, meta?)` — `meta` carries `expiresIn` + `user` from the refresh response.
- `webAdapter.setTokens` now persists the user + dispatches `window` event **`auth:refreshed`** (detail.expiresIn).
- `webAdapter.clearTokens` fully clears (access/refresh/user_id cookies + localStorage user) + dispatches **`auth:logout`**; `onUnauthorized` → `/login?reason=expired`.
- Queued 401 waiters now **reject** on refresh failure (previously hung forever on a perpetual loader).

Frontend bridge `frontend/src/hooks/use-auth-sync.ts` (mounted in `(app)/layout.tsx`):

- `auth:refreshed` → `authStore.scheduleRefresh(expiresIn)` — re-arms proactive timer + visibility refresh so the session self-heals.
- `auth:logout` → clears in-memory user (adapter handles redirect).

```mermaid
flowchart LR
  A[API 401] --> B[axios interceptor]
  B -->|refresh ok| C[setTokens + meta]
  C --> D[window: auth:refreshed]
  D --> E[useAuthSync → scheduleRefresh]
  E --> F[proactive timer re-armed]
  B -->|refresh fail| G[clearTokens + reject queue]
  G --> H[/login?reason=expired/]
```

Related: [[Audio System — Operations]], `lib/apiClient.ts`, `store/authStore.ts`.
