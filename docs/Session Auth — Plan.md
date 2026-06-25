---
title: Session Auth — Plan
tags: [auth, session, jwt, refresh, frontend, security]
date: 2026-05-13
status: active
---

# Session Auth — Plan (2026-05-13)

The frontend has no central token refresh mechanism. When a JWT expires after 60 minutes, every raw `fetch` call returns 403 (not 401 — a backend misconfiguration), the user sees a generic error, and long-running subsystems (WebSocket, audio Service Worker) enter failure loops that can cause data loss.

This note captures the current state, the root cause, the 2h-idle failure matrix, and the chosen architecture to fix it.

## Current state

### Token lifecycle

| Token | Storage | Expiry | Set by |
|---|---|---|---|
| `access_token` | js-cookie | 60 min (`ACCESS_TOKEN_EXPIRE_MINUTES=60`) | `frontend/src/lib/auth.ts` |
| `refresh_token` | js-cookie | 30 days (`REFRESH_TOKEN_EXPIRE_DAYS=30`) | `frontend/src/lib/auth.ts` |
| `user_id` | js-cookie | 30 days | `frontend/src/lib/auth.ts` |

Config source: `backend/app/shared/core/config.py:29-30`.

### Backend auth endpoints

`POST /auth/login` · `/auth/refresh` · `/auth/logout` · `/auth/2fa/setup` · `/auth/2fa/verify` · `/auth/change-password`

Source: `backend/app/domains/auth/api.py`.

### Token verification behaviour (backend)

`backend/app/domains/auth/deps.py` uses `HTTPBearer(auto_error=True)`.

| Condition | HTTP code returned |
|---|---|
| Missing `Authorization` header | **403** "Not authenticated" |
| Expired or invalid token | **401** |

> [!warning] The 403 vs 401 mismatch is the root bug (projects-77o8).
> `auto_error=True` on `HTTPBearer` makes FastAPI raise 403 for a missing header instead of 401. Frontend interceptors conventionally key on 401. This mismatch means a silent cookie clear (logout, browser clear, tab restore) looks like a permissions error — not an auth error — and the interceptor (once written) would miss it.

### Refresh token storage (backend)

Redis key `refresh:<first32chars>`. Rotated on each `/auth/refresh` call. Token version stored on user row for global revocation (logout-all).

### Frontend API call pattern

No central API client. Every `src/lib/*Api.ts` file calls raw `fetch()` with `authHeaders()`. No 401 interceptor, no automatic refresh, no redirect on expiry.

### WebSocket

`src/lib/ws.ts` + `src/hooks/use-meeting-heartbeat.ts`. Token is attached at handshake only. On reconnect the stored (possibly expired) cookie token is re-used — will receive 403 indefinitely after expiry.

### Audio Service Worker

`src/lib/audioUploadSW.ts` (browser SW) + `audioUploadTauri.ts` (native). Both use raw `fetch`. No token refresh path. On 403, chunks queue in IndexedDB and are never retried with a fresh token.

## 2h-idle failure matrix

Scenario: user opens a meeting tab, is away for 2+ hours, access token expires at the 1h mark.

| Scenario | Failure mode | User impact |
|---|---|---|
| No WS, no recording | Next API call returns 403, generic toast | Annoying but recoverable |
| WS open, no recording | Socket drops → reconnect loop → 403 forever | Meeting feed frozen; user unaware |
| Recording active | SW chunk uploads return 403 → chunks pile in IndexedDB → finalize sees gap | **Data loss risk** — see [[Audio System — Operations]] "Known issues" |
| Recording, background tab | Browser throttles `setTimeout` → naive refresh timer never fires | Refresh window missed even if timer was present |

## Chosen approach

### Architecture

```
┌─────────────────────────────────────────────────────┐
│  apiClient (src/lib/apiClient.ts)  — NEW             │
│  • wraps fetch                                       │
│  • on 401/403-from-bearer: enqueue to refreshQueue   │
│  • single in-flight /auth/refresh (single-flight)   │
│  • retry original request with new token             │
│  • on refresh failure: redirect to /login            │
└────────────────────┬────────────────────────────────┘
                     │ all *Api.ts migrate to apiClient
┌────────────────────▼────────────────────────────────┐
│  proactive refresh timer (src/lib/tokenManager.ts)  │
│  • fires at (expiry - 5 min)                        │
│  • Page Visibility API: re-validates on tab focus    │
│  • avoids background-tab throttle window            │
└────────────────────┬────────────────────────────────┘
                     │ posts token to SW + WS
┌────────────────────▼────────────────────────────────┐
│  WS reconnect (src/lib/ws.ts)                       │
│  • on close code 403/4003: fetch fresh token first  │
│  • reconnect with new token                         │
└─────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────┐
│  Audio SW token bridge (audioUploadSW.ts)           │
│  • main thread postMessage {type:'auth/token', …}   │
│  • SW stores token in-memory, uses for chunk POSTs  │
│  • main thread sends {type:'auth/expired'} on fail  │
└─────────────────────────────────────────────────────┘
```

### Alternatives considered and deferred

| Alternative | Why deferred |
|---|---|
| httpOnly cookies (no JS access) | Requires backend session cookie infra + CSRF handling — larger refactor than current JWT surface |
| Server-side sessions (Redis-backed) | Would invalidate the existing Redis refresh-token pattern; session affinity concerns with multiple API replicas |
| BFF (backend-for-frontend) token proxy | Cleanest long-term; deferred as it restructures the Next.js ↔ FastAPI boundary significantly |

> [!note] The chosen approach is the minimal viable fix that keeps the current JWT + js-cookie model intact. httpOnly cookies remain the recommended long-term target.

### Single-flight refresh sequence

```mermaid
sequenceDiagram
    participant A as Request A (401)
    participant B as Request B (401)
    participant C as apiClient
    participant R as /auth/refresh

    A->>C: fetch() → 401
    B->>C: fetch() → 401
    C->>C: refreshing=true, push A+B to queue
    C->>R: POST /auth/refresh
    R-->>C: 200 new access_token
    C->>C: store token, refreshing=false
    C-->>A: retry with new token
    C-->>B: retry with new token
```

Only one refresh call fires regardless of how many concurrent requests hit 401.

### SW ↔ main thread token message contract

| Message type | Direction | Payload |
|---|---|---|
| `auth/token` | main → SW | `{ token: string, expiresAt: number }` |
| `auth/expired` | main → SW | `{}` — SW should pause queue, wait for next `auth/token` |
| `auth/refresh-needed` | SW → main | `{}` — SW signals it received 403 on chunk POST |

## bd issue dependency chain

```mermaid
graph LR
    A[projects-77o8\nBackend: 401 not 403] --> B[projects-ouio\nFrontend: apiClient interceptor]
    B --> C[projects-q7i3\nFrontend: proactive timer]
    C --> D[projects-lvco\nFrontend: WS + SW token bridge]
    C --> E[projects-78n3\nFrontend: idle forced re-login]
```

| Issue | Title | Priority | Depends on |
|---|---|---|---|
| projects-77o8 | Backend: HTTPBearer auto_error=False, return 401 | P1 | — |
| projects-ouio | Frontend: central apiClient single-flight interceptor | P1 | projects-77o8 |
| projects-q7i3 | Frontend: proactive refresh timer + visibility re-validation | P1 | projects-ouio |
| projects-lvco | Frontend: WS reconnect refresh-on-403, audio SW postMessage | P1 | projects-q7i3 |
| projects-78n3 | Frontend: idle-too-long forced re-login policy | P3 | projects-q7i3 |

## Related

- [[Session Auth — Status]]
- [[Audio System — Operations]]
- [[Audio System — Plan]]
- [[RBAC — Dynamic Permissions Plan]]
