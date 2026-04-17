# Hokimiyat Samaradorlik Tizimi — Task List
**Last updated:** 2026-04-15 (session 2)
**Workflow:** Phase 1 → Phase 2 → Phase 3 (see TZ for full spec)

---

## PHASE 1 — MVP Foundation (~2 months, Sprint 1–4)

### Infrastructure & DevOps
- [x] `docker-compose.yml` — 10 services (postgres, redis, zookeeper, kafka, kafka-ui, minio, api, celery-worker, celery-beat, next-app, nginx)
- [x] `.env.example` — all env vars documented
- [x] `nginx/nginx.conf` — reverse proxy, rate limiting, WS upgrade, 50MB file upload
- [x] `backend/Dockerfile` — python:3.12-slim
- [x] `frontend/Dockerfile` — 3-stage (dev, builder, prod standalone)
- [x] `backend/app/api/v1/__init__.py`
- [x] `backend/app/celery/__init__.py`
- [x] `backend/app/celery/tasks/__init__.py`
- [x] `backend/app/kafka/__init__.py`
- [x] `backend/app/kafka/consumers/__init__.py`
- [x] `postgres/init/01_extensions.sql`
- [x] Fix `docker-compose.yml` celery-beat command
- [x] MinIO bucket init (`MINIO_DEFAULT_BUCKETS`)
- [x] `frontend/tailwind.config.ts`
- [x] `frontend/postcss.config.js`

### Backend — Database & Migrations
- [x] `backend/app/db/session.py` — async SQLAlchemy, Base, get_db
- [x] `backend/alembic.ini`
- [x] `backend/alembic/env.py` — async alembic
- [ ] `backend/alembic/versions/001_initial.py` — generate via `alembic revision --autogenerate -m "initial"` (run inside container after fixing all models)

### Backend — Core
- [x] `backend/app/core/config.py` — Pydantic Settings, all vars, score weights
- [x] `backend/app/core/security.py` — JWT, bcrypt, TOTP 2FA
- [x] `backend/app/core/rbac.py` — 5 roles, Permission enum, ROLE_PERMISSIONS map

### Backend — Models (all 7 done)
- [x] `backend/app/models/user.py` — User, UserDevice
- [x] `backend/app/models/department.py` — self-referential tree
- [x] `backend/app/models/task.py` — Task, TaskAssignee, TaskDependency, TaskComment, TaskFile, TaskTemplate + STATUS_TRANSITIONS
- [x] `backend/app/models/blocker.py` — Blocker (4 types, deadline pause tracking)
- [x] `backend/app/models/notification.py` — Notification, NotificationPreference
- [x] `backend/app/models/audit.py` — AuditLog (append-only, JSONB)
- [x] `backend/app/models/score.py` — ScoreHistory
- [x] `backend/app/models/__init__.py`

### Backend — Schemas
- [x] `backend/app/schemas/auth.py` — LoginRequest, TokenResponse, UserBrief, Setup2FA, Verify2FA
- [x] `backend/app/schemas/task.py` — TaskCreate, TaskUpdate, TaskStatusUpdate, TaskOut, AssigneeOut, TaskListFilter
- [x] `backend/app/schemas/user.py` — UserCreate, UserUpdate, UserOut, UserProfileOut
- [x] `backend/app/schemas/department.py` — DepartmentCreate, DepartmentUpdate, DepartmentOut, DepartmentTree
- [x] `backend/app/schemas/__init__.py`
- [ ] `backend/app/schemas/blocker.py` — extract inline BlockerCreate/BlockerOut from blockers.py
- [ ] `backend/app/schemas/notification.py` — NotificationOut, PreferenceUpdate

### Backend — API Endpoints
- [x] `backend/app/api/v1/auth.py` — login (brute-force), refresh (token rotation), logout, 2FA setup/verify, `get_current_user` dep
- [x] `backend/app/api/v1/tasks.py` — CRUD + status transitions + workload warning + audit log + Kafka publish
- [x] `backend/app/api/v1/blockers.py` — create (pause deadline), resolve (calc paused_minutes, resume task)
- [x] `backend/app/api/v1/ws.py` — WebSocket `/ws/{user_id}?token=...`
- [x] `backend/app/api/v1/router.py` — wires all routers (stubs for unimplemented)
- [x] `backend/app/main.py` — FastAPI app, CORS, lifespan, /health
- [x] `backend/app/api/v1/users.py` — list, get, create, update, delete, assign-role, update-fcm-token, score-profile, leaderboard
- [x] `backend/app/api/v1/departments.py` — CRUD + GET /departments/tree (in-memory recursive build)
- [x] `backend/app/api/v1/deps.py` — get_current_user, require_roles, require_permission, get_redis_client
- [x] Refactor auth.py — imports get_current_user from deps.py, no circular import
- [ ] `backend/app/api/v1/notifications.py` — list (paginated), mark-read, mark-all-read, GET/PUT preferences

### Backend — Kafka
- [x] `backend/app/kafka/producer.py` — AIOKafka singleton, all topic helpers
- [x] `backend/app/kafka/consumers/dashboard_ws.py` — broadcasts to WS registry (user + dept scope)
- [x] `backend/app/kafka/consumers/score_calc.py` — +10 on done, penalty by days late, updates User.score + ScoreHistory
- [x] Wire score_calc into `main.py` lifespan
- [ ] `backend/app/kafka/consumers/notif_dispatch.py` — listens `notification.dispatch` → FCM / email / SMS

### Backend — Celery
- [x] `backend/app/celery/app.py` — Celery + beat schedule (overdue 15min, reminders 48h/24h, digest Monday 09:00)
- [x] `backend/app/celery/tasks/deadline_check.py` — scan overdue, set status, publish Kafka
- [x] `backend/app/celery/tasks/notifications.py` — deadline reminders + weekly digest
- [ ] `backend/app/celery/tasks/reports.py` — async PDF (ReportLab) + Excel (openpyxl) generation, save to MinIO, notify requester

### Backend — Services (business logic layer)
- [ ] `backend/app/services/score_service.py` — `apply_score(user_id, task_id, delta, reason)`, leaderboard query
- [ ] `backend/app/services/notification_service.py` — `create_notification(user_id, type, ...)`, check preferences before dispatch
- [ ] `backend/app/services/file_service.py` — MinIO upload/download helpers, presigned URL generation
- [ ] `backend/app/services/calendar_service.py` — tasks-by-date-range query, overlap detection, .ics generation

### Backend — Seed & Scripts
- [ ] `backend/scripts/seed.py` — create super_admin user, sample departments (hokimiyat tree), sample users per role

---

### Frontend — Config & Setup
- [x] `frontend/package.json` — Next.js 15, TanStack Query, Zustand, @dnd-kit, Recharts, Radix UI, Tailwind, Zod, react-hook-form
- [x] `frontend/next.config.ts` — standalone output, API rewrite
- [x] `frontend/tsconfig.json` — strict, @/* alias
- [x] `frontend/src/app/globals.css` — Tailwind base + dark mode CSS vars
- [ ] `frontend/tailwind.config.ts` — content paths, custom colors matching TZ design (--accent orange, --accent2 blue)
- [ ] `frontend/postcss.config.js`

### Frontend — Types & Utilities
- [x] `frontend/src/types/index.ts` — all types: User, Task, Blocker, Notification, WsEvent, all enums
- [x] `frontend/src/lib/api.ts` — Axios + auto-refresh interceptor, authApi, tasksApi, blockersApi, notificationsApi
- [x] `frontend/src/lib/ws.ts` — WS singleton, reconnect backoff, ping/pong, pub/sub
- [ ] `frontend/src/lib/auth.ts` — helpers: getStoredUser(), isAuthenticated(), logout(), cookie helpers
- [ ] `frontend/src/lib/utils.ts` — cn() (clsx+twMerge), formatDeadline(), getDeadlineStatus(), getPriorityColor()

### Frontend — Stores (Zustand)
- [x] `frontend/src/store/taskStore.ts` — tasks map, setTasks, upsertTask, updateTaskStatus, byStatus
- [ ] `frontend/src/store/authStore.ts` — user, isAuthenticated, setUser, logout
- [ ] `frontend/src/store/notifStore.ts` — notifications[], unreadCount, markRead, addNotification

### Frontend — App Shell
- [x] `frontend/src/app/layout.tsx` — root layout + metadata
- [x] `frontend/src/app/providers.tsx` — QueryClientProvider + WsProvider
- [x] `frontend/src/app/(auth)/login/page.tsx` — email+password+conditional 2FA, Zod, brute-force error
- [x] `frontend/src/app/(auth)/layout.tsx` — centered card layout
- [x] `frontend/src/app/(app)/layout.tsx` — sidebar, role-filtered nav, score, logout, NotificationBell
- [x] `frontend/src/app/page.tsx` — redirect to /dashboard
- [x] `frontend/src/lib/auth.ts` — setTokens, clearTokens, getStoredUser, isAuthenticated
- [x] `frontend/src/store/authStore.ts` — user, setUser, logout, hydrate
- [x] `frontend/src/components/notifications/NotificationBell.tsx` — bell, unread badge, dropdown, mark-all-read

### Frontend — Pages
- [x] `frontend/src/app/(app)/kanban/page.tsx` — 5-column Kanban, TaskCard (priority colors, overdue ring, deadline pulse, assignee avatars)
- [ ] `frontend/src/app/(app)/dashboard/page.tsx` — KPI cards (total/in-progress/overdue/done), donut chart (Recharts), bar chart (employee workload), overdue list table
- [ ] `frontend/src/app/(app)/tasks/page.tsx` — full table view (sortable columns: deadline/priority/status), filters, search
- [ ] `frontend/src/app/(app)/calendar/page.tsx` — Phase 2
- [ ] `frontend/src/app/(app)/reports/page.tsx` — Phase 2
- [ ] `frontend/src/app/(app)/profile/page.tsx` — Phase 2
- [ ] `frontend/src/app/(app)/admin/page.tsx` — Phase 2/3

### Frontend — Components
- [ ] `frontend/src/components/tasks/TaskDrawer.tsx` — slide-over: task details, comment thread, file list, status change buttons, blocker button
- [ ] `frontend/src/components/tasks/CreateTaskForm.tsx` — Zod form: title, description, type, priority, assignees (multi-select), department, deadline picker, tags input
- [ ] `frontend/src/components/tasks/StatusBadge.tsx` — colored badge per TaskStatus
- [ ] `frontend/src/components/tasks/PriorityDot.tsx` — colored dot per priority
- [ ] `frontend/src/components/notifications/NotificationCenter.tsx` — dropdown bell, unread badge, notification list, mark-all-read
- [ ] `frontend/src/components/ui/` — Button, Input, Select, Dialog, Drawer, Badge, Avatar, Tooltip (Radix UI wrappers)

---

## PHASE 2 — Extended Features (~2 months, Sprint 5–8)

### Backend
- [ ] `backend/app/api/v1/calendar.py` — GET /calendar (tasks by date range, filters), GET /calendar/export.ics
- [ ] `backend/app/api/v1/reports.py` — GET /reports/summary, GET /reports/employee/{id}, GET /reports/department/{id}, POST /reports/export (triggers Celery)
- [ ] `backend/app/api/v1/admin.py` — GET/PUT /admin/settings, CRUD /admin/templates, GET /admin/audit-logs, POST /admin/backup
- [ ] `backend/app/celery/tasks/reports.py` — PDF (ReportLab) + Excel (openpyxl) generation
- [ ] Task comments API — POST /tasks/{id}/comments, GET /tasks/{id}/comments
- [ ] Task files API — POST /tasks/{id}/files (multipart upload → MinIO), GET /tasks/{id}/files, DELETE /tasks/{id}/files/{file_id}
- [ ] Recurring task auto-creation — Celery beat task: check repeat_config, clone task on schedule
- [ ] Workload overlap detection — endpoint GET /departments/{id}/workload (for calendar view)
- [ ] Penalty score full flow — score_calc Kafka consumer + leaderboard endpoint GET /users/leaderboard

### Frontend
- [ ] Calendar view — FullCalendar or custom grid, day/week/month toggle, color-coded by priority, pulsing ≤24h deadlines
- [ ] Reports page — date range picker, department filter, Recharts charts, PDF/Excel download buttons
- [ ] Gantt / Timeline view component
- [ ] Admin panel — employee management table, department tree editor, system settings form, audit log viewer
- [ ] Score / leaderboard widget on dashboard
- [ ] Notification preferences page — toggle per event per channel
- [ ] Task dependency visualization (linked tasks)
- [ ] File attachment UI in TaskDrawer — upload, preview, download

---

## PHASE 3 — Scale & Integrations (~2 months, Sprint 9–12)

### Backend
- [ ] External integration — webhook receiver for elektron hujjat aylanmasi (document flow system)
- [ ] Google Calendar sync — OAuth2, push tasks as gcal events, sync back
- [ ] SSO integration — SAML/OAuth with hokimiyat identity provider
- [ ] Per-user rate limiting (Redis sliding window, not just per-IP)
- [ ] 2FA enforcement onboarding — redirect Rahbar/SuperAdmin to /setup-2fa on first login
- [ ] Redis cache middleware — cache GET /tasks, GET /dashboard/metrics with 30-60s TTL, invalidate on Kafka events
- [ ] Query optimization — add composite indexes (status+department_id, deadline+status)
- [ ] Horizontal scaling notes — Kafka consumer groups, stateless API

### Mobile (React Native — separate repo)
- [ ] Init React Native + Expo project
- [ ] Auth screens (login + 2FA)
- [ ] Task list + Kanban view
- [ ] Push notification handler (FCM)
- [ ] Offline mode — AsyncStorage cache for task list
- [ ] Biometric auth for 30-day session

### DevOps
- [ ] GitHub Actions CI — lint + type-check + test on PR
- [ ] Docker health checks verification
- [ ] Kubernetes manifests (if needed beyond single VPS)
- [ ] Automated DB backup to MinIO (pg_dump Celery task every 6h)
- [ ] Monitoring — add Prometheus metrics to FastAPI (prometheus-fastapi-instrumentator)

---

## IMMEDIATE NEXT SESSION CHECKLIST
> Fix blockers first, then continue Phase 1 features in order

1. [x] Create empty `__init__.py` files (api/v1, celery, celery/tasks, kafka, kafka/consumers, schemas, services)
2. [x] Create `postgres/init/01_extensions.sql`
3. [x] Fix celery-beat command in docker-compose (use `-s /tmp/celerybeat-schedule`)
4. [x] Add MinIO bucket init (`MINIO_DEFAULT_BUCKETS` env var)
5. [x] Create `frontend/tailwind.config.ts`
6. [x] Create `frontend/postcss.config.js`
7. [x] Create `backend/app/api/v1/deps.py` (get_current_user, require_roles, require_permission, get_redis_client)
8. [x] Create `backend/app/schemas/user.py` + `backend/app/api/v1/users.py` (CRUD, role update, FCM token, leaderboard, profile)
9. [x] Create `backend/app/schemas/department.py` + `backend/app/api/v1/departments.py` (CRUD, tree endpoint)
10. [ ] Generate first Alembic migration — **run manually:** `docker compose exec api alembic revision --autogenerate -m "initial"` then `alembic upgrade head`
11. [x] Create `frontend/src/app/(auth)/login/page.tsx` (email+password+conditional 2FA, brute-force error, Zod)
12. [x] Create `frontend/src/app/(app)/layout.tsx` (sidebar, role-filtered nav, user score, logout)
13. [x] Create `frontend/src/app/(app)/dashboard/page.tsx` (KPI cards, donut chart, deadline alerts, overdue table)
14. [x] Create `backend/app/kafka/consumers/score_calc.py` (+10 on done, penalty on overdue by days)
15. [x] Create `backend/scripts/seed.py` (super_admin + 5 sample depts + 6 users with credentials)

---

## Stats
| | Count |
|-|-------|
| Total tasks | ~95 |
| Done | 55 |
| In Progress / Partial | 0 |
| Todo | ~40 |
| Phase 1 completion | ~80% |

### Session 2 additions (2026-04-15)
- 7 `__init__.py` + postgres ext + docker-compose fixes (5 blockers cleared)
- `deps.py`, `users.py`, `departments.py` + their schemas
- auth.py refactored (no circular import)
- `score_calc.py` Kafka consumer + wired into main.py
- Frontend: login page, app layout (sidebar), dashboard, NotificationBell, authStore, lib/auth, page.tsx redirect
- `scripts/seed.py`
- **Still needs:** `alembic revision` (manual), notif_dispatch consumer, tasks list page, TaskDrawer, CreateTaskForm
