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
| projects-lvco | Frontend: WS reconnect refresh-on-403, audio SW token postMessage bridge | P1 | open | projects-q7i3 |
| projects-78n3 | Frontend: idle-too-long forced re-login policy | P3 | open | projects-q7i3 |

## What's shipped

### 2026-05-13 — projects-77o8, projects-ouio

Backend `HTTPBearer(auto_error=False)` patch and frontend central `apiClient` with single-flight 401 interceptor. All `*Api.ts` calls now funnel through `apiFetch`.

### 2026-05-13 — projects-q7i3

Proactive refresh timer + visibility-aware re-validation:

- `authStore.scheduleRefresh(expiresInSec)` — arms a module-scoped `setTimeout` 60 s before expiry (5 s floor). Stores `accessExpiresAt` in state. Timer cleared on logout.
- `apiClient.refreshAccessToken()` — exported public entry-point sharing the same `refreshPromise` single-flight gate; called by both the proactive timer and the new visibility hook.
- Login / change-password / setup-2fa pages call `scheduleRefresh(expires_in)` after `setTokens()`.
- `src/hooks/use-visibility-refresh.ts` — re-validates on `visibilitychange` if `accessExpiresAt - now < 2 min`.
- Hook mounted once in `(app)/layout.tsx`.

> [!success] tsc --noEmit passes with no errors.

## Known gaps until landed

The following user-visible failures exist in production today and will persist until the corresponding issue ships.

### projects-77o8 not yet landed

- Missing `Authorization` header returns **403** instead of 401. Any interceptor keying on 401 will miss silent-logout / cleared-cookie scenarios and leave the user stuck on a generic error page.

### projects-ouio not yet landed

- Every `src/lib/*Api.ts` makes raw `fetch` calls with no refresh or redirect logic. First request after token expiry fails with no recovery path.
- All *Api.ts files accumulate as tech debt until migrated to the central apiClient.

### ~~projects-q7i3~~ — shipped 2026-05-13

Proactive timer + visibility hook landed. Token is refreshed 60 s before expiry and re-validated on tab focus.

### projects-lvco not yet landed

> [!warning] Data-loss risk during meetings longer than 60 minutes
> Audio chunk uploads run inside a Service Worker (`src/lib/audioUploadSW.ts`). The SW holds no token refresh path. When the access token expires mid-recording, chunk POSTs return 403 and the SW retries them into IndexedDB. If the meeting continues past the 403 — or if the tab is backgrounded and the SW retries — the finalize step will see a gap in chunk sequence numbers and mark the session as failed. **All audio recorded after the first 403 is at risk of being lost.** This is fully resolved only when projects-lvco ships the `auth/token` postMessage bridge. See [[Audio System — Operations]] for the chunk-upload troubleshooting row.

- WS live transcript feed: after socket drop post-expiry, reconnect loop fires with stale token → 403 → loop forever. Meeting feed goes dark with no user-facing indicator.

### projects-78n3 not yet landed

- No idle timeout enforcement. A user who leaves a tab open for hours can resume and trigger confusing partial-auth states when background requests partially succeed before the interceptor handles the 401.

## Rollout order

Ship in strict dependency order. Each issue gates the next.

```
1. projects-77o8  →  backend deploy (no frontend change needed)
2. projects-ouio  →  frontend: apiClient, migrate all *Api.ts
3. projects-q7i3  →  frontend: tokenManager proactive timer
4. projects-lvco  →  frontend: ws.ts + audioUploadSW.ts token bridge
5. projects-78n3  →  frontend: idle policy (can lag behind lvco)
```

> [!note] projects-77o8 can go out as a standalone backend patch with no coordination needed. It is non-breaking: callers that expected 403 will now receive 401 — still an error, just the correct one.

## Related

- [[Session Auth — Plan]]
- [[Audio System — Operations]]
- [[Audio System — Plan]]
- [[RBAC — Dynamic Permissions Plan]]
