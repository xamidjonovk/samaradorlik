# Hokimiyat Topshiriqlar Samaradorlik Tizimi — Demo Guide

Project: Toshkent viloyati hokimiyati task-management & performance platform.
Stack: Next.js 15 · FastAPI · PostgreSQL 16 · Redis 7 · Kafka · MinIO · Celery · Docker Compose.

---

## 1. Quick Start

```bash
cd /home/shehzayn/Work/code/gov/projects

# 1. Copy env template (first time only)
cp .env.example .env

# 2. Start all services
docker compose up -d

# 3. Apply DB migrations (first time only)
docker compose exec api alembic upgrade head

# 4. Seed demo data (first time only)
docker compose exec api python scripts/seed.py

# 5. Open the app
# → http://localhost:3000
```

To stop: `docker compose down` · Full reset (drops volumes): `docker compose down -v`

---

## 2. Access Endpoints

| Surface              | URL                                        | Notes                      |
| -------------------- | ------------------------------------------ | -------------------------- |
| Frontend (Next.js)   | http://localhost:3000                      | Main UI                    |
| API (direct uvicorn) | http://localhost:8000                      | Bypass nginx               |
| API via nginx        | http://localhost/api/v1                    | Production-like path       |
| Swagger / OpenAPI    | http://localhost:8000/api/docs             | Only when `DEBUG=true`     |
| ReDoc                | http://localhost:8000/api/redoc            | Only when `DEBUG=true`     |
| WebSocket            | ws://localhost:8000/ws/{user_id}?token=... | Live task + blocker events |
| Kafka UI             | http://localhost:8080                      | Only with `--profile dev`  |
| MinIO Console        | http://localhost:9001                      | File storage admin         |
| MinIO S3 API         | http://localhost:9000                      |                            |
| Postgres             | localhost:5432                             |                            |
| Redis                | localhost:6379                             | Password required          |
| Health check         | http://localhost:8000/health               | Returns `{"status":"ok"}`  |

---

## 3. Demo Credentials

### Application Users (seeded via `scripts/seed.py`)

All accounts are active. Passwords are bcrypt-hashed in DB.

| Role               | Email                     | Password       | Department                 | Notes                                     |
| ------------------ | ------------------------- | -------------- | -------------------------- | ----------------------------------------- |
| 🏛️ super_admin     | `admin@hokimiyat.uz`      | `Admin1234!`   | —                          | **Requires 2FA setup before first login** |
| 👔 rahbar (Hokim)  | `hokim@hokimiyat.uz`      | `Hokim1234!`   | Hokimiyat boshqarmasi (HB) | **Requires 2FA setup before first login** |
| 📋 bolim_boshlighi | `boshlik@hokimiyat.uz`    | `Boshlik1234!` | Iqtisodiyot bo'limi (IQ)   | Can login directly                        |
| 🧑‍💼 xodim           | `xodim1@hokimiyat.uz`     | `Xodim1234!`   | Iqtisodiyot bo'limi (IQ)   | Can login directly                        |
| 🧑‍💼 xodim           | `xodim2@hokimiyat.uz`     | `Xodim1234!`   | Qurilish bo'limi (QU)      | Can login directly                        |
| 👁️ kuzatuvchi      | `kuzatuvchi@hokimiyat.uz` | `Kuzat1234!`   | —                          | Read-only                                 |

**First login for `super_admin` / `rahbar`:** 2FA is mandatory (TZ §11). Flow:

1. POST `/v1/auth/login` with email + password → response is `{setup_2fa_required: true, bootstrap_token, user}` (HTTP 200, short-lived token valid 5 min, scoped to setup/verify only).
2. Frontend auto-redirects to `/setup-2fa`, calls `POST /v1/auth/2fa/setup` with the bootstrap token → receives `{secret, qr_uri}`, renders QR.
3. User scans QR in Google Authenticator / Authy / 1Password → types the 6-digit code.
4. `POST /v1/auth/2fa/verify` with bootstrap token + code → backend enables `totp_enabled=true` on the user AND returns a full `{access_token, refresh_token}` pair. Bootstrap token is consumed (single-use).
5. Every subsequent login requires the TOTP code alongside email + password.

`xodim`, `bolim_boshlighi`, `kuzatuvchi` can log in directly without 2FA (they may self-enroll via `/v1/auth/2fa/setup` + `/v1/auth/2fa/verify` using their access token).

To reset 2FA on a user (demo / testing):

```sql
UPDATE users SET totp_enabled=false, totp_secret=NULL WHERE email='hokim@hokimiyat.uz';
```

### Infrastructure Credentials (from `.env`)

| Service          | User         | Password                                                   | Database / Notes                                                |
| ---------------- | ------------ | ---------------------------------------------------------- | --------------------------------------------------------------- |
| PostgreSQL       | `hokimiyat`  | `hokimiyat_secret`                                         | DB: `hokimiyat` · host: `localhost:5432`                        |
| Redis            | —            | `redis_secret`                                             | DB 0 (app cache) · DB 1 (Celery broker) · DB 2 (Celery results) |
| MinIO            | `minioadmin` | `minio_secret`                                             | Bucket: `hokimiyat-files`                                       |
| App `SECRET_KEY` | —            | `changeme_in_production_very_long_secret_key_min_32_chars` | JWT signing — **rotate before production**                      |

### Connecting to Postgres from Host

```bash
# Via docker exec
docker exec -it hokimiyat_postgres psql -U hokimiyat -d hokimiyat

# Or from host tools (psql, DBeaver, pgAdmin)
host=localhost  port=5432  user=hokimiyat  password=hokimiyat_secret  db=hokimiyat
```

Useful SQL for demo:

```sql
\dt                                         -- list tables
SELECT email, role, score FROM users;       -- see seeded users
SELECT title, status, deadline FROM tasks;  -- tasks created
SELECT * FROM score_history ORDER BY id DESC LIMIT 10;  -- score events
```

---

## 4. REST API — Full Route Map

Base URL: `http://localhost:8000/v1` (or via nginx: `http://localhost/api/v1`)

All non-auth endpoints require `Authorization: Bearer <access_token>`.

### Auth (`/v1/auth`)

| Method | Path               | Purpose                                                                 |
| ------ | ------------------ | ----------------------------------------------------------------------- |
| POST   | `/auth/login`      | Email + password → access + refresh token. Returns `402` if 2FA needed. |
| POST   | `/auth/refresh`    | Refresh token → new access + rotated refresh.                           |
| POST   | `/auth/logout`     | Revoke refresh token.                                                   |
| POST   | `/auth/2fa/setup`  | Generate TOTP secret + QR URI.                                          |
| POST   | `/auth/2fa/verify` | Verify TOTP code + enable 2FA on account.                               |

### Tasks (`/v1/tasks`)

| Method | Path                      | Purpose                                                                                                                                                     |
| ------ | ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| POST   | `/tasks`                  | Create task (multi-assignee, priority, deadline, tags, predecessors).                                                                                       |
| GET    | `/tasks`                  | List with filters: `status`, `priority`, `type`, `department_id`, `assignee_id`, `tag`, `deadline_before`, `deadline_after`, `search`, `page`, `page_size`. |
| GET    | `/tasks/{task_id}`        | Task detail with assignees + counts.                                                                                                                        |
| PATCH  | `/tasks/{task_id}`        | Update title/description/priority/deadline/tags.                                                                                                            |
| POST   | `/tasks/{task_id}/status` | Status transition (validated against `STATUS_TRANSITIONS` state machine).                                                                                   |

### Blockers (`/v1/blockers`)

| Method | Path                             | Purpose                                                       |
| ------ | -------------------------------- | ------------------------------------------------------------- |
| POST   | `/blockers`                      | Create blocker (pauses task deadline).                        |
| POST   | `/blockers/{blocker_id}/resolve` | Resolve blocker (accumulates `paused_minutes`, resumes task). |

### Users (`/v1/users`)

| Method | Path                       | Purpose                                                          |
| ------ | -------------------------- | ---------------------------------------------------------------- |
| GET    | `/users/me`                | Current user profile (score counters).                           |
| GET    | `/users`                   | List (filter: `department_id`, `role`, `is_active`). Admin only. |
| POST   | `/users`                   | Create user. Admin only.                                         |
| PATCH  | `/users/{user_id}`         | Update profile. Admin only.                                      |
| PATCH  | `/users/{user_id}/role`    | Change role. Super admin only.                                   |
| DELETE | `/users/{user_id}`         | Soft-deactivate user. Admin only.                                |
| GET    | `/users/{user_id}/profile` | Public profile w/ KPI.                                           |
| GET    | `/users/leaderboard`       | Top-N by score.                                                  |
| POST   | `/users/me/fcm-token`      | Register FCM token for push notifications.                       |

### Departments (`/v1/departments`)

| Method | Path                     | Purpose                                           |
| ------ | ------------------------ | ------------------------------------------------- |
| GET    | `/departments`           | Flat list with member counts.                     |
| GET    | `/departments/tree`      | Self-referential hierarchy.                       |
| GET    | `/departments/{dept_id}` | Detail.                                           |
| POST   | `/departments`           | Create. Admin only.                               |
| PATCH  | `/departments/{dept_id}` | Update. Admin only.                               |
| DELETE | `/departments/{dept_id}` | Delete (fails if has active members). Admin only. |

### Notifications (`/v1/notifications`)

| Method | Path                         | Purpose                                                                                       |
| ------ | ---------------------------- | --------------------------------------------------------------------------------------------- |
| GET    | `/notifications`             | Paginated list, returns `{items, total, unread, page, page_size}`. Query: `unread_only=true`. |
| POST   | `/notifications/{id}/read`   | Mark single notification read.                                                                |
| POST   | `/notifications/read-all`    | Bulk mark-read.                                                                               |
| GET    | `/notifications/preferences` | List per-event / per-channel opt-in flags.                                                    |
| PATCH  | `/notifications/preferences` | Toggle a preference. `DEADLINE_MISSED` cannot be disabled.                                    |

### WebSocket

| Path                              | Purpose                                                                                                                                                                                                   |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ws://…/ws/{user_id}?token=<jwt>` | Live stream of: `task.created`, `task.status_changed`, `task.overdue`, `blocker.created`, `blocker.resolved`, `score.update`, `notification.created`. Broadcasts to the target user AND their department. |

### Misc

| Method | Path        | Purpose                  |
| ------ | ----------- | ------------------------ |
| GET    | `/health`   | Liveness (no auth).      |
| GET    | `/api/docs` | Swagger UI (DEBUG only). |

---

## 5. Demo Walkthrough

Recommended click-path to showcase the app:

1. **Login** — open http://localhost:3000 → enter `xodim1@hokimiyat.uz` / `Xodim1234!` → lands on Kanban.
2. **Create a task** — click **+ Topshiriq qo'shish** → fill form (title, type=Tezkor, priority=Yuqori, assign self + xodim2, pick a dept, set deadline +1 day) → submit.
3. **See it on Kanban** — card appears under "Yangi" column with priority color + deadline.
4. **Move status** — (once TaskDrawer lands, currently via API)
   ```bash
   # get access token first, then:
   curl -X POST http://localhost:8000/v1/tasks/<id>/status \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"status":"in_progress"}'
   ```
5. **Notification bell** — top-right bell shows unread count, fetched every 30s. Badge 🔔 in app shell.
6. **Dashboard** — `/dashboard` shows Rahbar KPI (status donut, employee load, overdue list, near-deadlines, ranking).
7. **Kill a task's deadline** — set deadline to past in DB and wait 15 min → Celery `check_overdue_tasks` flips it to `overdue`, fires Kafka event → `score_calc` consumer applies penalty (`-5` / `-15` / `-30` based on lateness), `dashboard_ws` pushes update to WebSocket → dashboard reflects live.
8. **Create a blocker** — via API `POST /v1/blockers` with `{task_id, type: "technical", description: "..."}` → deadline pauses, rahbar gets notified, task shows 🚧 marker.
9. **Resolve blocker** — `POST /v1/blockers/{id}/resolve` → `paused_minutes` added to task, deadline effectively extended.

---

## 6. Architecture — Service Map

```
            ┌─────────────┐
            │   Browser   │
            └──────┬──────┘
                   │  80 / 443
            ┌──────▼──────┐
            │    nginx    │  TLS, rate-limit, 50 MB upload cap
            └──┬──────┬───┘
         /api  │      │  /  (+ /_next)
               │      │
        ┌──────▼──┐  ┌▼─────────┐
        │ FastAPI │  │ Next.js  │
        │   api   │  │ next-app │
        │ :8000   │  │  :3000   │
        └──┬──┬──┬┘  └──────────┘
  producer │  │  │  async consumers
           │  │  └──────┐
    ┌──────▼┐ │  ┌──────▼─────┐
    │ Kafka │ │  │ WS router  │
    │ :9092 │ │  │ /ws/{uid}  │
    └───┬───┘ │  └────────────┘
        │     │
   ┌────▼─────┴──────┐
   │   Postgres :5432 │  ←── alembic migrations
   │   Redis    :6379 │  ←── cache + celery broker (db 1)
   │   MinIO    :9000 │  ←── task file uploads
   └──────────────────┘

  Side processes:
    - celery-worker  (runs deadline_check, notifications tasks)
    - celery-beat    (scheduler — fires jobs on cron)
    - score_calc     (Kafka consumer, async task inside api lifespan)
    - dashboard_ws   (Kafka consumer → fan-out to WS clients)
```

### Container list

```
hokimiyat_postgres        postgres:16-alpine           5432
hokimiyat_redis           redis:7-alpine               6379
hokimiyat_zookeeper       confluentinc/cp-zookeeper    2181
hokimiyat_kafka           confluentinc/cp-kafka        9092 (host) / 29092 (internal)
hokimiyat_minio           minio/minio                  9000, 9001
hokimiyat_api             projects-api (FastAPI)       8000 (internal)
hokimiyat_celery_worker   projects-celery-worker       —
hokimiyat_celery_beat     projects-celery-beat         —
hokimiyat_frontend        projects-next-app            3000
hokimiyat_nginx           nginx:alpine                 80, 443
hokimiyat_kafka_ui        provectuslabs/kafka-ui       8080   (profile: dev)
```

---

## 7. Database Schema — Tables

Alembic migration head: `96d6e3d89657_initial`. 15 tables.

| Table                      | Purpose                                                                        |
| -------------------------- | ------------------------------------------------------------------------------ |
| `departments`              | Self-referential tree (`parent_id`, `head_id → users.id`).                     |
| `users`                    | Accounts: role, score, TOTP secret, FCM token.                                 |
| `user_devices`             | Per-device FCM registration.                                                   |
| `tasks`                    | Main entity: type, priority, status, deadline, paused_minutes, overdue_reason. |
| `task_assignees`           | Many-to-many: one user can be `is_responsible`.                                |
| `task_dependencies`        | Predecessor / successor edges.                                                 |
| `task_comments`            | Thread per task.                                                               |
| `task_files`               | MinIO object refs.                                                             |
| `task_templates`           | Reusable task presets (admin-managed).                                         |
| `blockers`                 | Pauses deadline — 4 types, `paused_minutes` accumulator.                       |
| `notifications`            | In-app feed.                                                                   |
| `notification_preferences` | Per user × event × channel opt-in (DEADLINE_MISSED locked).                    |
| `audit_logs`               | Append-only JSONB old/new snapshots.                                           |
| `score_history`            | Delta + `score_after` snapshot per event.                                      |
| `alembic_version`          | Migration tracking.                                                            |

### Enums

- `Role`: `SUPER_ADMIN` · `RAHBAR` · `BOLIM_BOSHLIGHI` · `XODIM` · `KUZATUVCHI`
- `TaskType`: `simple` · `linked` · `recurring` · `urgent` · `team`
- `TaskPriority`: `high` · `medium` · `low`
- `TaskStatus`: `created` · `assigned` · `in_progress` · `blocker` · `review` · `done` · `overdue` · `archived`
- `BlockerType`: `technical` · `missing_info` · `waiting_dept` · `resource` · `other`
- `NotificationType`: `TASK_ASSIGNED` · `TASK_STATUS_CHANGED` · `TASK_COMPLETED` · `DEADLINE_48H` · `DEADLINE_24H` · `DEADLINE_MISSED` · `BLOCKER_CREATED` · `BLOCKER_RESOLVED` · `NEW_COMMENT` · `WEEKLY_DIGEST` · `SCORE_CHANGED`
- `NotificationChannel`: `in_app` · `push` · `email` · `sms`

---

## 8. Scoring Rules (TZ §5)

Applied by `score_calc` Kafka consumer.

| Event                    | Delta | Reason                  |
| ------------------------ | ----- | ----------------------- |
| Task done on time        | `+10` | `O'z vaqtida bajarildi` |
| 1–3 days late            | `-5`  | `1–3 kun kechikdi`      |
| 3–7 days late            | `-15` | `3–7 kun kechikdi`      |
| 7+ days late             | `-30` | `7+ kun kechikdi`       |
| Blocker resolved in time | `0`   | Neutral — no penalty    |

Score floor: `0` (never negative). Configurable in `backend/app/core/config.py`.

---

## 9. Celery Beat Schedule

| Job                        | Cadence                 | What it does                                                                     |
| -------------------------- | ----------------------- | -------------------------------------------------------------------------------- |
| `check-overdue-tasks`      | every 15 min            | Scans tasks past deadline, sets status=`overdue`, emits `task.overdue` on Kafka. |
| `send-48h-reminders`       | every 60 min            | Push + email to assignees 48h before deadline.                                   |
| `send-24h-reminders`       | every 30 min            | Push + email + SMS to assignees + rahbar 24h before deadline.                    |
| `weekly-digest`            | Mon 09:00 Asia/Tashkent | Email rahbar the week's KPI digest.                                              |
| `generate-recurring-tasks` | every 60 min            | TZ §4: materialize due `TaskRecurrence` rows.                                    |
| `db-backup-6h`             | every 6h (00/06/12/18)  | TZ §11: pg_dump → MinIO. **Disabled by default** — see §9a.                      |

Scheduler state: file-based at `/tmp/celerybeat-schedule` inside the `celery-beat` container.

---

## 9a. Database Backups (TZ §11)

The backup job runs `pg_dump` against the `postgres` service, streams gzip-compressed output to the MinIO bucket `backups` (configurable via `MINIO_BACKUP_BUCKET`), and enforces retention.

**Layout inside the bucket:**

- `daily/db-<UTC-timestamp>.sql.gz` — every 6h run. Retention: `BACKUP_RETENTION_DAILY` (default **30**).
- `weekly/db-<ISO-year>W<week>-<UTC-timestamp>.sql.gz` — copy of the Monday 00:00–05:59 UTC run. Retention: `BACKUP_RETENTION_WEEKLY` (default **12**).

Prunes older objects above the retention count after each run.

### Start the schedule

The job is gated by `BACKUP_ENABLED`. Off by default so local/dev environments do not accidentally fill MinIO.

```bash
# 1. Flip the flag in .env (or export before bringing the stack up)
echo "BACKUP_ENABLED=true" >> .env

# 2. Restart celery-beat (picks up the env) and celery-worker (runs the task)
docker compose up -d --force-recreate celery-beat celery-worker

# 3. Verify the schedule is registered
docker compose logs celery-beat | grep db-backup-6h
# → "Scheduler: Sending due task db-backup-6h ..."
```

### Stop the schedule

```bash
# 1. Flip the flag off
sed -i 's/^BACKUP_ENABLED=.*/BACKUP_ENABLED=false/' .env
# or just remove the line

# 2. Restart celery-beat so the entry drops out of beat_schedule
docker compose up -d --force-recreate celery-beat

# Confirm no further runs fire
docker compose logs celery-beat | tail -20
```

### Run one backup on-demand (regardless of schedule)

```bash
docker compose exec celery-worker \
    celery -A app.celery.app call app.celery.tasks.backup.backup_database
# Returns an AsyncResult id; check logs:
docker compose logs -f celery-worker | grep backup
```

### Restore runbook

Destructive — verify target environment before running.

```bash
# 1. Pick a backup object from MinIO console (http://localhost:9001) or via mc:
docker compose exec minio mc alias set local http://localhost:9000 \
    "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD"
docker compose exec minio mc ls local/backups/daily/

# 2. Copy it to the postgres container
OBJ="daily/db-20260419T000000Z.sql.gz"   # choose one
docker compose exec minio mc cp "local/backups/$OBJ" /tmp/restore.sql.gz
docker cp hokimiyat_minio:/tmp/restore.sql.gz ./restore.sql.gz
docker cp ./restore.sql.gz hokimiyat_postgres:/tmp/restore.sql.gz

# 3. (Recommended) Stop writers so the restore is consistent
docker compose stop api celery-worker celery-beat next-app

# 4. Drop & recreate the target DB, then load the dump
docker compose exec postgres bash -lc '
    gunzip -c /tmp/restore.sql.gz |
    psql -U "$POSTGRES_USER" -d postgres \
         -v ON_ERROR_STOP=1
'
# The dump is produced with --clean --if-exists, so existing objects are
# dropped inside the target DB before re-creation.

# 5. Bring the app back up
docker compose start api celery-worker celery-beat next-app

# 6. Sanity check
docker compose exec api curl -fsS http://localhost:8000/health
```

### Tuning

| Env var                   | Default   | Effect                                          |
| ------------------------- | --------- | ----------------------------------------------- |
| `BACKUP_ENABLED`          | `false`   | Master switch for the beat entry.               |
| `MINIO_BACKUP_BUCKET`     | `backups` | Target bucket (auto-created).                   |
| `BACKUP_RETENTION_DAILY`  | `30`      | Newest-N `daily/` objects kept after each run.  |
| `BACKUP_RETENTION_WEEKLY` | `12`      | Newest-N `weekly/` objects kept after each run. |

---

## 10. Common Operational Commands

```bash
# Tail logs
docker compose logs -f api
docker compose logs -f celery-beat celery-worker
docker compose logs -f next-app

# Rerun migrations after a model change
docker compose exec api alembic revision --autogenerate -m "describe change"
docker compose exec api alembic upgrade head

# Drop all data + reseed
docker compose down -v
docker compose up -d
docker compose exec api alembic upgrade head
docker compose exec api python scripts/seed.py

# Open a Python shell with app context
docker compose exec api python

# Inspect Kafka topics (with --profile dev)
docker compose --profile dev up -d kafka-ui
# then http://localhost:8080

# psql shortcut
docker exec -it hokimiyat_postgres psql -U hokimiyat -d hokimiyat
```

---

## 11. Known Limitations (Demo Scope)

Tracked in `bd` (beads) issue tracker. Top items:

- **`projects-3ys`** — 2FA enforcement on first login for super_admin / rahbar not yet wired (those users currently cannot log in until a one-off setup is performed).
- **`projects-qop`** — Tasks list (table) view not yet built; only Kanban available.
- **`projects-udc`** — TaskDrawer (click-card detail panel) pending; status transitions + comments go through API for now.
- **`projects-8fg`** — 4+ "Jarayonda" soft warning on assign not yet surfaced in UI.
- **`projects-qk4`** — Recurring task generator (daily / weekly / monthly) — Phase 2.
- **`projects-apt`** — PWA + offline cache — Phase 2.
- **nginx health check** — currently reports unhealthy; not blocking traffic but should be investigated before production.
- **MinIO bucket auto-create** — must be provisioned manually on first boot if `MINIO_DEFAULT_BUCKETS` isn't honored.

Run `bd ready` to see the prioritized backlog.

---

## 12. Project Layout

```
projects/
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI routers (auth, tasks, blockers, users, departments, notifications, ws)
│   │   ├── core/                # config, security (JWT, bcrypt, TOTP), RBAC
│   │   ├── db/                  # async SQLAlchemy engine + Base
│   │   ├── models/              # ORM models
│   │   ├── schemas/             # Pydantic request/response
│   │   ├── kafka/               # producer + consumers (dashboard_ws, score_calc)
│   │   ├── celery/              # app + scheduled tasks (deadline_check, notifications)
│   │   └── main.py              # FastAPI entry + lifespan
│   ├── alembic/                 # migrations (head: 96d6e3d89657_initial)
│   └── scripts/seed.py          # demo data
├── frontend/
│   └── src/
│       ├── app/                 # Next.js 15 app router (login, kanban, dashboard, layout)
│       ├── components/          # tasks/CreateTaskForm, notifications/NotificationBell
│       ├── lib/                 # api (axios + auto-refresh), ws (WebSocket)
│       ├── store/               # Zustand — authStore, taskStore
│       └── types/               # shared TypeScript types
├── postgres/init/               # 01_extensions.sql (uuid-ossp, pgcrypto)
├── nginx/                       # reverse-proxy config
├── docker-compose.yml
├── .env                         # secrets (gitignored)
├── .env.example                 # template
├── PROJECT_STATUS.md            # project-status snapshot (may drift — check code)
├── TZ_Hokimiyat_Samaradorlik.html  # source technical spec (blueprint)
└── GUIDE.md                     # this file
```

---

## 13. Changing Credentials

```bash
# 1. Edit .env (rotate SECRET_KEY, change passwords)
# 2. Restart the stack to pick up new env:
docker compose down
docker compose up -d

# 3. If POSTGRES_PASSWORD changed, you must also re-init the volume:
docker compose down -v    # ⚠ destroys data
docker compose up -d
docker compose exec api alembic upgrade head
docker compose exec api python scripts/seed.py
```

**Before production:**

- Rotate `SECRET_KEY` to a 64+ char random value.
- Change all default passwords (`POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `MINIO_ROOT_PASSWORD`).
- Set real `SMTP_*`, `FCM_SERVER_KEY`, `SMS_GATEWAY_*`.
- Enable HTTPS in nginx (TLS 1.3 cert).
- Force 2FA for all `super_admin` / `rahbar` accounts (see `projects-3ys`).

---

## 14. Mobile APK Build

Expo SDK 52 + React Native 0.76 + pnpm workspace. The release variant uses
the auto-generated **debug keystore** so the APK is sideload-installable
without extra signing setup. Use it for on-device smoke tests; for store
upload, replace `signingConfigs.debug` in
`mobile/android/app/build.gradle` with a real release keystore.

### 14.1 One-time Toolchain Setup

Required on Arch (where system JDK is 26 and `/opt/android-sdk` is root-owned).

```bash
# JDK 17 (Gradle 8 requires 17; JDK 26 breaks the build)
mkdir -p ~/.local/opt
cd ~/.local/opt
curl -sL -o jdk17.tgz \
  "https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse"
tar xzf jdk17.tgz && mv jdk-17* jdk17 && rm jdk17.tgz

# User-writable Android SDK overlay (mirrors /opt/android-sdk, writable platforms/licenses)
mkdir -p ~/.local/opt/android-sdk/licenses
cd ~/.local/opt/android-sdk
for d in /opt/android-sdk/*; do
  n=$(basename "$d"); [ "$n" = "licenses" ] && continue
  ln -sfn "$d" "$n"
done
# Replace ndk/platforms symlinks with writable copies (Gradle installs here)
rm ndk platforms
mkdir -p ndk platforms
cp -r /opt/android-sdk/ndk/29.0.14206865 ndk/

# Pre-accept SDK licenses (hashes are well-known)
cat > licenses/android-sdk-license <<'EOF'

8933bad161af4178b1185d1a37fbf41ea5269c55
d56f5187479451eabf01fb78af6dfcb131a6481e
24333f8a63b6825ea9c5514f83c2829b004d1fee
EOF

cat > licenses/android-sdk-preview-license <<'EOF'

84831b9409646a918e30573bab4c9c91346d8abd
EOF
```

Environment overrides the build needs on every invocation:

```bash
export JAVA_HOME=~/.local/opt/jdk17
export PATH=$JAVA_HOME/bin:$PATH
export ANDROID_HOME=~/.local/opt/android-sdk
export ANDROID_SDK_ROOT=~/.local/opt/android-sdk
```

### 14.2 Firebase Credentials

Required once per project; files are gitignored.

```
mobile/google-services.json         # Android: Firebase Console → Project → Android app
mobile/GoogleService-Info.plist     # iOS:     Firebase Console → Project → iOS app
```

`app.json` bundle IDs **must match** the files above:

| `app.json` field             | Expected value                |
| ---------------------------- | ----------------------------- |
| `android.package`            | `uz.hokimiyat.mobile.android` |
| `ios.bundleIdentifier`       | `uz.hokimiyat.mobile.ios`     |
| `android.googleServicesFile` | `./google-services.json`      |
| `ios.googleServicesFile`     | `./GoogleService-Info.plist`  |

### 14.3 Prebuild (Expo → Native Android Project)

Runs on a clean checkout or after any `app.json` / plugin change.

```bash
cd mobile
EXPO_PUBLIC_API_URL="http://192.168.x.x/api/v1" \
EXPO_PUBLIC_WS_URL="ws://192.168.x.x/ws" \
  npx expo prebuild --platform android --clean
```

`prebuild --clean` regenerates `mobile/android/`. **Re-apply NDK override**
after every prebuild (prebuild overwrites `build.gradle`):

```bash
sed -i 's|ndkVersion = "26.1.10909125"|ndkVersion = "29.0.14206865"|' \
  mobile/android/build.gradle
```

One-time: add `pickFirsts` to `mobile/android/app/build.gradle`
`packagingOptions.jniLibs` block — `react-native-worklets` and
`react-native-reanimated` both ship `libworklets.so`:

```groovy
packagingOptions {
    jniLibs {
        useLegacyPackaging (findProperty('expo.useLegacyPackaging')?.toBoolean() ?: false)
        pickFirsts += ['lib/**/libworklets.so']
    }
}
```

### 14.4 Release APK (sideload-ready, JS bundled)

```bash
cd mobile/android
EXPO_PUBLIC_API_URL="https://ygfiw-92-63-204-48.run.pinggy-free.link/api/v1" \
EXPO_PUBLIC_WS_URL="wss://ygfiw-92-63-204-48.run.pinggy-free.link/ws" \
  ./gradlew :app:assembleRelease

# Output
ls -lh app/build/outputs/apk/release/app-release.apk
cp app/build/outputs/apk/release/app-release.apk ../../hokimiyat-release.apk
```

To force a re-bundle (gradle caches JS bundle and will skip on identical
inputs even when env vars change):

```bash
rm -rf app/build/generated/assets/createBundleReleaseJsAndAssets \
       app/build/outputs/apk/release
./gradlew :app:assembleRelease --rerun-tasks
```

### 14.5 Debug APK (metro-backed, for dev loop)

Needs a running metro server on the laptop; the APK connects back for the
JS bundle.

```bash
cd mobile/android
./gradlew :app:assembleDebug
ls -lh app/build/outputs/apk/debug/app-debug.apk

# then in mobile/
npx expo start --dev-client        # or: npx expo start --android
```

For a phone on LAN, set the metro host before starting the bundler:

```bash
export REACT_NATIVE_PACKAGER_HOSTNAME=192.168.x.x   # laptop LAN IP
npx expo start --dev-client
```

### 14.6 Install on Device

```bash
adb devices                                  # confirm phone visible
adb install -r ../../hokimiyat-release.apk   # -r = reinstall over existing
```

`-r` preserves the debug-keystore signature across rebuilds — no need to
uninstall between iterations.

### 14.7 Verify URL Is Baked In

```bash
cd /tmp && rm -rf verify && mkdir verify && cd verify
unzip -q /path/to/app-release.apk assets/index.android.bundle
strings assets/index.android.bundle | grep -oE 'https?://[^ "]+/api/v1|wss?://[^ "]+/ws' | sort -u
```

### 14.8 Configuration Files — Summary

| File                              | Why it matters                                                                                                                    |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `mobile/package.json`             | Expo SDK 52 versions; `"react-native-worklets": "0.3.0"` (reanimated 3.16 babel plugin references `react-native-worklets/plugin`) |
| `mobile/app.json`                 | Bundle IDs, Firebase plugins, deep-link intent filters                                                                            |
| `mobile/metro.config.js`          | `resolver.blockList = [/node_modules\/@types\/.*/]` — @types/react hoisted shadows real `react` otherwise                         |
| `mobile/babel.config.js`          | `babel-preset-expo` + `nativewind/babel`                                                                                          |
| `mobile/android/build.gradle`     | `ndkVersion = "29.0.14206865"` (local NDK); re-apply after `expo prebuild`                                                        |
| `mobile/android/app/build.gradle` | `packagingOptions.jniLibs.pickFirsts += ['lib/**/libworklets.so']`                                                                |
| `.npmrc` (root)                   | `public-hoist-pattern[]=*` with `!@types/react` excludes — Expo/metro don't understand pnpm's nested layout                       |

---

## 15. Public Tunnel (Pinggy)

For on-device tests over cellular or from networks outside the LAN, tunnel
nginx (`localhost:80`) to a public HTTPS URL. Pinggy free tier needs only
an SSH client and yields a random `*.pinggy-free.link` subdomain valid for
60 minutes.

### 15.1 Open Tunnel

```bash
ssh -p 443 \
    -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null \
    -o ServerAliveInterval=30 \
    -L4300:localhost:4300 \
    -R 0:localhost:80 a.pinggy.io \
  > /tmp/pinggy.log 2>&1 &

echo "pinggy pid=$!"
sleep 6 && grep -oE 'https://[a-z0-9-]+\.run\.pinggy-free\.link' /tmp/pinggy.log | head -1
```

Output example: `ygfiw-92-63-204-48.run.pinggy-free.link`

Route map (tunnel → laptop nginx → docker services):

| Public path | Internal target                       |
| ----------- | ------------------------------------- |
| `/api/v1/*` | `api:8000/api/v1/*`                   |
| `/ws/*`     | `api:8000/ws/*` (upgrade → websocket) |
| `/health`   | `api:8000/health`                     |

### 15.2 Verify

```bash
TUNNEL=https://ygfiw-92-63-204-48.run.pinggy-free.link # your URL

curl -sk -o /dev/null -w "health=%{http_code}\n"    $TUNNEL/health
curl -sk -o /dev/null -w "api=%{http_code}\n" \
     -X POST -H "Content-Type: application/json" -d '{}' \
     $TUNNEL/api/v1/auth/login
# expect: health=200, api=422 (empty body rejected — reachable)
```

### 15.3 Rebuild APK Bound to Tunnel

Rebuild any time the tunnel URL changes — baked into the JS bundle at
build time.

```bash
cd mobile/android
rm -rf app/build/generated/assets/createBundleReleaseJsAndAssets \
       app/build/outputs/apk/release

EXPO_PUBLIC_API_URL="$TUNNEL/api/v1" \
EXPO_PUBLIC_WS_URL="${TUNNEL/https/wss}/ws" \
  ./gradlew :app:assembleRelease
```

and

```
cd /home/shehzayn/Work/code/gov/projects/mobile/android && rm -rf app/build/generated/assets/createBundleReleaseJsAndAssets app/build/outputs/apk/release && JAVA_HOME=/home/shehzayn/.local/opt/jdk17 PATH=/home/shehzayn/.local/opt/jdk17/bin:$PATH ANDROID_HOME=/home/shehzayn/.local/opt/android-sdk ANDROID_SDK_ROOT=/home/shehzayn/.local/opt/android-sdk EXPO_PUBLIC_API_URL="https://ygfiw-92-63-204-48.run.pinggy-free.link/api/v1" EXPO_PUBLIC_WS_URL="wss://ygfiw-92-63-204-48.run.pinggy-free.link/ws" ./gradlew :app:assembleRelease 2>&1 | tail -8
```

to copy build file to root dir run this

```
cp /home/shehzayn/Work/code/gov/projects/mobile/android/app/build/outputs/apk/release/app-release.apk /home/shehzayn/Work/code/gov/projects/hokimiyat-debug.apk && cp /home/shehzayn/Work/code/gov/projects/mobile/android/app/build/outputs/apk/release/app-release.apk /home/shehzayn/Work/code/gov/projects/hokimiyat-tunnel.apk && md5sum /home/shehzayn/Work/code/gov/projects/hokimiyat-debug.apk && cd /tmp/apk_extract && rm -f assets/index.android.bundle && unzip -q /home/shehzayn/Work/code/gov/projects/hokimiyat-debug.apk assets/index.android.bundle && strings assets/index.android.bundle 2>/dev/null | grep -oE 'https?://ygfiw[^ "]+|wss?://ygfiw[^ "]+' | sort -u
```

Then `adb install -r app/build/outputs/apk/release/app-release.apk`.

### 15.4 Close Tunnel

```bash
# find pid written when opening
pgrep -af 'ssh.*pinggy.io'

# graceful close (also releases the public URL immediately)
kill $(pgrep -f 'ssh -p 443 .* a.pinggy.io')

# or, if you have the PID from 15.1
kill <pid>
```

### 15.5 Caveats

- **60-min TTL** on free tier. After expiry, open a new tunnel → **new
  random URL** → APK must be rebuilt (15.3) and reinstalled.
- **Interstitial banner** appears on browser `GET` of HTML pages but **not**
  on API / WebSocket requests (no cookie from app clients).
- Latency adds a transatlantic hop; expect 200–400 ms to `/api/v1/*`.
- For longer-lived testing, move to **Cloudflare Tunnel** (`cloudflared
tunnel run`) with a stable hostname, or a paid pinggy subdomain.
