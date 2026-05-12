---
title: Business Domains
tags: [domains, ddd, business-logic]
date: 2026-05-07
status: current
---

# Business Domains

All domain code lives in `backend/app/domains/`. Import linter enforces no cross-domain imports — use `shared/` layer for cross-cutting concerns.

## Domain map

```mermaid
graph TD
    AUTH[auth] --> USERS[users]
    USERS --> DEPT[departments]
    TASKS[tasks] --> BLOCKERS[blockers]
    TASKS --> DEADLINE[deadline_requests]
    TASKS --> RECUR[recurrences]
    TASKS --> AUDIT[audit]
    TASKS --> NOTIF[notifications]
    NOTIF --> CALENDAR[calendar]
    REPORTS[reports] --> TASKS
    REPORTS --> AUDIT
    SAVED[saved_views] --> TASKS
    DIST[districts] --> STARTUPS[startups]
    STARTUPS --> AUDIT
    PERMS[permissions] --> USERS
```

## Domain responsibilities

### `auth`
- JWT login/logout
- TOTP 2FA setup + verification
- Password change (forced on first login)
- Deps: `auth/deps.py` — FastAPI dependency injectors for current user

### `users`
- User CRUD (admin)
- Role assignment (RBAC roles defined in `shared/core/rbac.py`)
- Profile management

### `departments`
- Department hierarchy
- User-department assignment

### `tasks` ← core domain
- Full task lifecycle: draft → assigned → in_progress → done → closed
- Sub-files:
  - `models.py` — Task ORM (status, priority, assignee, deadline, etc.)
  - `service.py` — create, assign, update, complete logic
  - `api.py` — REST endpoints
  - `approvals.py` — task completion approval flow
  - `escalation.py` — overdue task escalation
  - `dependencies.py` — task-to-task dependency graph
  - `aggregation.py` — bulk queries for dashboard
  - `flags.py` — flag/priority marking
  - `events.py` — Kafka event publishing
  - `removal_requests.py` — task deletion with approval

### `blockers`
- Attach blockers to tasks (external or internal)
- Blocker resolution tracking

### `deadline_requests`
- Formal request to extend task deadline
- Approval workflow (manager → admin)

### `recurrences`
- Recurring task templates (cron expressions via `croniter`)
- Auto-spawn tasks on schedule

### `notifications`
- Consumer: reads Kafka notification events
- Delivers: in-app notifications + FCM push
- Policy: `policy.py` — per-event delivery rules

### `calendar`
- Business calendar (working days, public holidays)
- Used by deadline calculations

### `saved_views`
- User-defined filter presets for task list
- Persisted server-side

### `audit`
- Kafka consumer for audit events emitted by all domains
- REST API to query audit log
- Export via `reports/audit_export.py`

### `reports`
- KPI calculations: `kpi.py`
- Audit log export: `audit_export.py`
- Output formats: xlsx (openpyxl), PDF (reportlab)

### `startups`
- Registry of institution-wide startups (idea → mvp → dev → prod)
- Sub-resources: links, files (MinIO), members (free-text roster), status timeline
- RBAC: 7 `startup:*` permission keys wired into dynamic permission system
- See [[Startup Module — Status]] for as-built data model and gotchas

### `districts`
- Read-only seeded table: 14 Toshkent viloyati tumanlar
- Used as FK from `startups.district_id`
- API: `GET /v1/districts` (any authenticated user)

### `permissions`
- Dynamic admin-managed permission system
- Tables: `permissions` (catalog), `role_permissions`, `user_permission_overrides`
- Resolution: role set ∪ user grants \ user denies; Redis 60s cache per user
- Admin UI: `/admin/permissions` — Role matrix tab + User overrides tab
- See [[RBAC — Dynamic Permissions Plan]] for schema and resolution flow

## Shared layer (`shared/`)

| Module | Purpose |
|---|---|
| `core/config.py` | Pydantic settings (env vars) |
| `core/security.py` | JWT encode/decode, password hash |
| `core/rbac.py` | Role permission matrix |
| `db/session.py` | Async DB session factory |
| `kafka/producer.py` | Publish events to Kafka |
| `kafka/ws_client.py` | WebSocket → Kafka bridge |
| `notifications/publisher.py` | Emit notification events |
| `audit/publisher.py` | Emit audit events |
| `identity/lookup.py` | Resolve user IDs to names |
| `storage/minio_client.py` | File upload/download |
| `task_flow/coordinator.py` | Task state machine (status transitions) |
| `task_flow/queries.py` | Shared task query helpers |

## RBAC roles (approximate)

Defined in `shared/core/rbac.py`:
- **Admin** — full system access
- **Manager/Hokim** — create/assign tasks, approve deadlines
- **Employee** — view and complete assigned tasks
- **Viewer** — read-only dashboard access
