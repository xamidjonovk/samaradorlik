---
title: Session Auth — Status
tags: [auth, session, jwt, refresh, status]
date: 2026-05-13
status: active
---

# Session Auth — Status (2026-05-13)

Living status doc for the session-auth refactor. Architecture and rationale live in [[Session Auth — Plan]].

## Issue table

| Issue | Title | Priority | Status | Depends on |
|---|---|---|---|---|
| projects-77o8 | Backend: HTTPBearer auto_error=False, return 401 not 403 for missing token | P1 | shipped | — |
| projects-ouio | Frontend: central apiClient with single-flight refresh interceptor | P1 | shipped | projects-77o8 |
| projects-q7i3 | Frontend: proactive refresh timer + visibility-aware re-validation | P1 | **closed** | projects-ouio |
| projects-lvco | Frontend: WS reconnect refresh-on-403, audio SW token postMessage bridge | P1 | **closed** | projects-q7i3 |
| projects-78n3 | Frontend: idle-too-long forced re-login policy | P3 | **deferred** | projects-q7i3 |

## What's shipped

### 2026-05-13 — projects-77o8, projects-ouio

Backend `HTTPBearer(auto_error=False)` patch and frontend central `apiClient` with single-flight 401 interceptor. All `*Api.ts` calls now funnel through `apiFetch`.

### 2026-05-13 — projects-lvco

WS reconnect token refresh + audio SW token postMessage bridge:

- `ws.ts` — `ensureFreshToken()` awaited before every reconnect; backend close code `4001` triggers immediate refresh+reconnect; dead session (`accessExpiresAt === null`) stops the loop.
- `use-meeting-heartbeat.ts` — same `ensureFreshToken()` pattern via `_openWS(sid, token)` extracted helper.
- `apiClient.ts` — `onTokenRefreshed(cb)` pub/sub: fires inside `doRefresh()` success path; used by audio SW bridge to push tokens without a second refresh path.
- `audioUploadSW.ts` (main thread) — subscribes to `onTokenRefreshed`; handles `auth/refresh-needed` from SW (triggers refresh, posts `auth/token` back); unsubscribes on `unregisterAudioUploadSW`.
- `public/audio-upload-sw.js` (SW) — handles `auth/token` message (stores token, promotes `pending_auth` → `pending`, resumes upload); on 401/403 marks chunk `pending_auth`, posts `auth/refresh-needed`, clears `authToken`.
- `audioUploadTauri.ts` — on 401 in the upload loop, calls `refreshAccessToken()`, retries once with fresh token.

### 2026-05-13 — projects-q7i3

Proactive refresh timer + visibility-aware re-validation:

- `authStore.scheduleRefresh(expiresInSec)` — arms a module-scoped `setTimeout` 60 s before expiry (5 s floor). Stores `accessExpiresAt` in state. Timer cleared on logout.
- `apiClient.refreshAccessToken()` — exported public entry-point sharing the same `refreshPromise` single-flight gate; called by both the proactive timer and the new visibility hook.
- Login / change-password / setup-2fa pages call `scheduleRefresh(expires_in)` after `setTokens()`.
- `src/hooks/use-visibility-refresh.ts` — re-validates on `visibilitychange` if `accessExpiresAt - now < 2 min`.
- Hook mounted once in `(app)/layout.tsx`.

> [!success] tsc --noEmit passes with no errors.

## Per-issue ship state

All P1 issues shipped 2026-05-13. P3 deferred. Original 403-on-expiry bug closed; 2h-idle meeting now safe.

### ~~projects-77o8~~ — shipped 2026-05-13

Missing `Authorization` header now correctly returns 401 (was 403). Interceptor keys reliably on a single signal.

### ~~projects-ouio~~ — shipped 2026-05-13

All `src/lib/*Api.ts` callers migrated to `apiFetch`. Token expiry now triggers silent single-flight refresh + retry; refresh failure redirects to `/login?reason=expired`.

### ~~projects-q7i3~~ — shipped 2026-05-13

Proactive timer + visibility hook landed. Token is refreshed 60 s before expiry and re-validated on tab focus.

### ~~projects-lvco~~ — shipped 2026-05-13

> [!success] Data-loss risk during long meetings is now closed.
> The audio SW token bridge is live. When a chunk POST returns 401/403, the SW marks the chunk `pending_auth` (not deleted), posts `auth/refresh-needed` to the main thread, and pauses. The main thread calls `refreshAccessToken()` through the existing single-flight gate and posts a fresh `{ type: "auth/token" }` back to the SW, which promotes all `pending_auth` chunks to `pending` and resumes the upload loop. No chunks are dropped on auth failure.

> [!success] WS reconnect auth loop is now closed.
> Both `ws.ts` and `use-meeting-heartbeat.ts` call `ensureFreshToken()` before every reconnect attempt. If `accessExpiresAt` is null (logged out), the reconnect loop stops. If the token is within 60 s of expiry, the shared single-flight `refreshAccessToken()` fires first. Backend auth-failure close code `4001` triggers an immediate refresh+reconnect rather than waiting for the backoff timer.

### projects-78n3 — deferred 2026-05-13

> [!note] Deferred pending compliance signal. Not blocking.
> Auth works correctly without it; refresh tokens still expire after 30 d. Idle timeout is **gov-compliance hardening**, not a correctness fix. Revisit when any of these trigger:
> - Compliance/legal request (CERT.UZ, ministry baseline, internal infosec audit).
> - Devices shared between users.
> - Stolen-device or session-persistence incident report from prod.
>
> Paired observation: `mandatory_2fa = False` at [backend/app/domains/auth/api.py:94](../backend/app/domains/auth/api.py) disables 2FA for `rahbar` / `super_admin` despite the scaffold being in place. Same gov-compliance bucket — revisit together. Not filed as a bd issue yet; mention to project owner.

## Rollout order

Ship in strict dependency order. Each issue gates the next.

```
1. projects-77o8  →  backend deploy (shipped)
2. projects-ouio  →  frontend: apiClient, migrate all *Api.ts (shipped)
3. projects-q7i3  →  frontend: tokenManager proactive timer (shipped)
4. projects-lvco  →  frontend: ws.ts + audioUploadSW.ts token bridge (shipped 2026-05-13)
5. projects-78n3  →  frontend: idle policy (deferred 2026-05-13 — gov-compliance hardening, revisit on demand)
```

> [!note] projects-77o8 can go out as a standalone backend patch with no coordination needed. It is non-breaking: callers that expected 403 will now receive 401 — still an error, just the correct one.

## Related

- [[Session Auth — Plan]]
- [[Audio System — Operations]]
- [[Audio System — Plan]]
- [[RBAC — Dynamic Permissions Plan]]
