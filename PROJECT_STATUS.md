# Hokimiyat Topshiriqlar Samaradorlik Tizimi — Project Status

**Date:** 2026-04-15
**Stack:** Next.js 15 · FastAPI · PostgreSQL · Redis · Kafka · Docker
**Task list:** See `TASKS.md` for full checklist with done/todo per item
**Phase 1 completion:** ~80% (55/95 tasks done) — updated session 2

---

## One Step Before `docker compose up`

All infra blockers fixed. One manual step remains:

```bash
docker compose up -d postgres
docker compose exec api alembic revision --autogenerate -m "initial"
docker compose exec api alembic upgrade head
docker compose exec api python scripts/seed.py
docker compose up -d
```

Next session start point: **TASKS.md → remaining Phase 1 items** (tasks list page, TaskDrawer, CreateTaskForm, notif_dispatch consumer)

---

## What Was Built

### Infrastructure

| File                 | Status | Notes                                                                                                             |
| -------------------- | ------ | ----------------------------------------------------------------------------------------------------------------- |
| `docker-compose.yml` | DONE   | 10 services: postgres, redis, zookeeper, kafka, kafka-ui, minio, api, celery-worker, celery-beat, next-app, nginx |
| `.env.example`       | DONE   | All env vars documented                                                                                           |
| `nginx/nginx.conf`   | DONE   | Reverse proxy, rate limiting, WS upgrade, file upload 50MB                                                        |

### Backend — FastAPI

#### Core (`backend/app/core/`)

| File          | Status | Notes                                                                                                    |
| ------------- | ------ | -------------------------------------------------------------------------------------------------------- |
| `config.py`   | DONE   | Pydantic Settings, all env vars, score weights, deadlines                                                |
| `security.py` | DONE   | JWT access+refresh, bcrypt, TOTP/2FA                                                                     |
| `rbac.py`     | DONE   | 5 roles (super_admin, rahbar, bolim_boshlighi, xodim, kuzatuvchi), Permission enum, ROLE_PERMISSIONS map |

#### Database (`backend/app/db/`)

| File             | Status | Notes                                                               |
| ---------------- | ------ | ------------------------------------------------------------------- |
| `session.py`     | DONE   | Async SQLAlchemy engine, AsyncSessionLocal, Base, get_db dependency |
| `alembic.ini`    | DONE   | Config                                                              |
| `alembic/env.py` | DONE   | Async alembic setup, imports all models                             |

#### Models (`backend/app/models/`)

| File              | Status | Notes                                                                                                     |
| ----------------- | ------ | --------------------------------------------------------------------------------------------------------- |
| `user.py`         | DONE   | User (id, email, phone, role, score, totp, fcm_token), UserDevice                                         |
| `department.py`   | DONE   | Self-referential tree (parent_id, head_id)                                                                |
| `task.py`         | DONE   | Task, TaskAssignee, TaskDependency, TaskComment, TaskFile, TaskTemplate. Includes STATUS_TRANSITIONS dict |
| `blocker.py`      | DONE   | Blocker with 4 types, pause/resume deadline tracking                                                      |
| `notification.py` | DONE   | Notification, NotificationPreference (per user per event per channel)                                     |
| `audit.py`        | DONE   | AuditLog — append-only, JSONB old/new data                                                                |
| `score.py`        | DONE   | ScoreHistory (delta, score_after snapshot)                                                                |
| `__init__.py`     | DONE   | Imports all models                                                                                        |

#### Schemas (`backend/app/schemas/`)

| File      | Status | Notes                                                                          |
| --------- | ------ | ------------------------------------------------------------------------------ |
| `auth.py` | DONE   | LoginRequest, TokenResponse, UserBrief, Setup2FA, Verify2FA                    |
| `task.py` | DONE   | TaskCreate, TaskUpdate, TaskStatusUpdate, TaskOut, TaskListFilter, AssigneeOut |

**MISSING schemas:**

- `user.py` — UserCreate, UserUpdate, UserOut, UserProfileOut
- `department.py` — DepartmentCreate, DepartmentOut (tree)
- `blocker.py` — (currently inline in blockers.py)
- `notification.py` — NotificationOut, PreferenceUpdate
- `report.py` — ReportFilter, ReportOut

#### API (`backend/app/api/v1/`)

| File          | Status | Notes                                                                                                             |
| ------------- | ------ | ----------------------------------------------------------------------------------------------------------------- |
| `auth.py`     | DONE   | Login (brute-force protection), refresh (token rotation), logout, 2FA setup/verify, `get_current_user` dependency |
| `tasks.py`    | DONE   | Create, list (filtered+paginated), get, update, status transition (validates STATUS_TRANSITIONS)                  |
| `blockers.py` | DONE   | Create blocker (pauses deadline), resolve blocker (calculates paused_minutes, resumes task)                       |
| `ws.py`       | DONE   | WebSocket `/ws/{user_id}?token=...` — auth, register/unregister in connection registry                            |
| `router.py`   | DONE   | Wires all routers. Stub routers for users, departments, notifications, reports, admin, calendar                   |

**MISSING API endpoints:**

- `users.py` — CRUD, FCM token update, score profile
- `departments.py` — CRUD, tree structure
- `notifications.py` — list, mark read, preferences
- `reports.py` — analytics queries, PDF/Excel export
- `admin.py` — system settings, templates, audit log viewer
- `calendar.py` — calendar queries, .ics export

#### Kafka (`backend/app/kafka/`)

| File                        | Status | Notes                                                                                                                                                      |
| --------------------------- | ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `producer.py`               | DONE   | AIOKafka singleton producer, all topic constants, helpers: publish_task_created/status_changed/blocker_created/resolved/notification/score_update          |
| `consumers/dashboard_ws.py` | DONE   | Consumes task.status_changed, task.overdue, blocker.created/resolved, task.created, score.update → broadcasts to WebSocket registry by user_id and dept_id |

**MISSING Kafka consumers:**

- `consumers/score_calc.py` — listens task.status_changed + task.overdue → calculates score delta → calls score service
- `consumers/notif_dispatch.py` — listens notification.dispatch → routes to FCM / email / SMS based on channels list

#### Celery (`backend/app/celery/`)

| File                      | Status | Notes                                                                                                                                  |
| ------------------------- | ------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| `app.py`                  | DONE   | Celery app, beat schedule: overdue check (15min), 48h reminders (hourly), 24h reminders (30min), weekly digest (Monday 09:00 Tashkent) |
| `tasks/deadline_check.py` | DONE   | Scans overdue tasks, sets status=overdue, publishes Kafka events                                                                       |
| `tasks/notifications.py`  | DONE   | send_deadline_reminders (48h/24h windows), send_weekly_digest                                                                          |

**MISSING Celery tasks:**

- `tasks/reports.py` — async PDF/Excel generation (ReportLab + openpyxl)

**App entry point:**
| File | Status | Notes |
|------|--------|-------|
| `main.py` | DONE | FastAPI app, CORS, lifespan (starts Kafka consumer on startup), /health endpoint |

---

### Frontend — Next.js 15

| File                            | Status | Notes                                                                                                                                                                               |
| ------------------------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Dockerfile`                    | DONE   | 3-stage: development, builder, production (standalone)                                                                                                                              |
| `package.json`                  | DONE   | Next.js 15, TanStack Query, Zustand, @dnd-kit, Recharts, Radix UI, Tailwind, Zod, react-hook-form                                                                                   |
| `next.config.ts`                | DONE   | standalone output, API rewrite to api:8000                                                                                                                                          |
| `tsconfig.json`                 | DONE   | strict mode, `@/*` path alias                                                                                                                                                       |
| `src/types/index.ts`            | DONE   | All TypeScript types: User, Task, Blocker, Notification, WsEvent, Role, enums                                                                                                       |
| `src/lib/api.ts`                | DONE   | Axios instance, auto-refresh interceptor (401 → refresh → retry), authApi, tasksApi, blockersApi, notificationsApi                                                                  |
| `src/lib/ws.ts`                 | DONE   | WebSocket singleton, auto-reconnect with backoff, ping/pong heartbeat, `on(event, handler)` pub/sub                                                                                 |
| `src/store/taskStore.ts`        | DONE   | Zustand store: tasks map, setTasks, upsertTask, updateTaskStatus, byStatus (sorted by priority+deadline)                                                                            |
| `src/app/layout.tsx`            | DONE   | Root layout with metadata                                                                                                                                                           |
| `src/app/providers.tsx`         | DONE   | QueryClientProvider + WsProvider (connects WS on mount, listens task.status_changed → updates Zustand)                                                                              |
| `src/app/globals.css`           | DONE   | Tailwind base, CSS vars for dark mode                                                                                                                                               |
| `src/app/(app)/kanban/page.tsx` | DONE   | Kanban board: 5 columns (assigned/in_progress/blocker/review/done), TaskCard (priority colors, overdue ring, deadline pulse, assignee avatars), fetches from API, driven by Zustand |

---

## What Is Missing (Remaining Work)

### Phase 1 Remaining (MVP — must finish before demo)

#### Backend

- [ ] `app/schemas/user.py` — UserCreate, UserOut schemas
- [ ] `app/schemas/department.py`
- [ ] `app/api/v1/users.py` — CRUD (create user, list, update, assign role, update FCM token)
- [ ] `app/api/v1/departments.py` — CRUD + tree endpoint
- [ ] `app/kafka/consumers/score_calc.py` — score calculation on task done/overdue
- [ ] `alembic/versions/001_initial.py` — first migration (all tables)
- [ ] `postgres/init/01_extensions.sql` — enable pgcrypto, uuid-ossp
- [ ] `backend/app/api/v1/__init__.py` — empty init file (missing)
- [ ] `backend/app/celery/tasks/__init__.py` — empty init (missing)
- [ ] Seed script `scripts/seed.py` — create super_admin, sample dept, sample users

#### Frontend

- [ ] `src/app/(auth)/login/page.tsx` — login form with 2FA input
- [ ] `src/app/(app)/layout.tsx` — sidebar navigation, notification bell
- [ ] `src/app/(app)/dashboard/page.tsx` — manager KPI dashboard (donut chart, bar chart, overdue list)
- [ ] `src/app/(app)/tasks/page.tsx` — list view of tasks (table)
- [ ] `src/components/tasks/TaskDrawer.tsx` — slide-over for task detail + status update
- [ ] `src/components/tasks/CreateTaskForm.tsx` — form with Zod validation
- [ ] `src/components/notifications/NotificationCenter.tsx` — dropdown bell with unread count
- [ ] `tailwind.config.ts` — Tailwind config (missing, needed for styles to work)
- [ ] `postcss.config.js` — PostCSS config (missing)

### Phase 2 (Core Features — ~2 months)

- [ ] `app/api/v1/notifications.py` — list, mark read, preferences CRUD
- [ ] `app/kafka/consumers/notif_dispatch.py` — FCM + email + SMS dispatch
- [ ] `app/api/v1/calendar.py` — calendar queries (tasks by date range), .ics export
- [ ] `app/api/v1/reports.py` — analytics endpoints, PDF/Excel export
- [ ] `app/celery/tasks/reports.py` — async report generation
- [ ] `src/app/(app)/calendar/page.tsx` — calendar view
- [ ] `src/app/(app)/reports/page.tsx` — analytics + export buttons
- [ ] `src/app/profile/page.tsx` — user score history, KPI
- [ ] Gantt/Timeline view component

### Phase 3 (Scale & Integrations — ~2 months)

- [ ] `app/kafka/consumers/score_calc.py` + score leaderboard API
- [ ] External system integration (electon doc system webhook receiver)
- [ ] Google Calendar .ics sync
- [ ] Admin panel pages (frontend)
- [ ] `app/api/v1/admin.py` — full system settings, templates, audit viewer, backup
- [ ] Performance: Redis cache warming middleware, query optimization
- [ ] Security: rate limiting per-user (not just per-IP), 2FA enforcement check on login

---

## How to Start Development

```bash
cd /home/UserPC/Work/code/gov/projects

# 1. Copy env
cp .env.example .env
# Edit .env with real values

# 2. Start all services
docker compose --profile dev up -d

# 3. Run migrations (once DB is up)
docker compose exec api alembic upgrade head

# 4. Seed initial data
# docker compose exec api python scripts/seed.py  (not yet created)

# 5. Access
# Frontend:    http://localhost:3000
# API docs:    http://localhost/api/docs  (DEBUG=true)
# Kafka UI:    http://localhost:8080
# MinIO:       http://localhost:9001
```

---

## Critical Files Quick Reference

| Need                   | File                                                                                    |
| ---------------------- | --------------------------------------------------------------------------------------- |
| Add a new API endpoint | `backend/app/api/v1/<module>.py` → register in `router.py`                              |
| Add a DB model         | `backend/app/models/<model>.py` → import in `models/__init__.py` → run alembic revision |
| Add a Celery job       | `backend/app/celery/tasks/<task>.py` → add to `beat_schedule` in `celery/app.py`        |
| Add a Kafka consumer   | `backend/app/kafka/consumers/<consumer>.py` → start in `main.py` lifespan               |
| New frontend page      | `frontend/src/app/(app)/<route>/page.tsx`                                               |
| New frontend store     | `frontend/src/store/<name>Store.ts` (Zustand pattern)                                   |
| Add a type             | `frontend/src/types/index.ts`                                                           |

---

## Known Issues / Gotchas

1. **`backend/app/api/v1/__init__.py` missing** — Python will throw ImportError. Create empty file.
2. **`tailwind.config.ts` missing** — Tailwind styles won't apply. Must create before running frontend.
3. **`postcss.config.js` missing** — Required by Tailwind.
4. **Alembic first migration not generated** — Run `alembic revision --autogenerate -m "initial"` inside container after models are stable.
5. **Celery beat scheduler** — `docker-compose.yml` uses `django_celery_beat.schedulers:DatabaseScheduler` which requires Django. Change to `celery.beat:PersistentScheduler` or remove `--scheduler` flag and use default file-based scheduler.
6. **2FA enforcement** — Currently only checked in login if `totp_enabled=True`. Rahbar/SuperAdmin without 2FA set up will be blocked at login. Onboarding flow (force 2FA setup on first login) not yet implemented.
7. **File upload** — MinIO bucket auto-creation not handled. Need startup script or `mc mb` command.
