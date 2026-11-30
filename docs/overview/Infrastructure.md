---
title: Infrastructure & DevOps
tags: [infrastructure, docker, nginx, deployment]
date: 2026-05-07
status: current
---

# Infrastructure

> [!note] Dev vs prod
> This note covers **dev** compose (`docker-compose.yml`). Production uses a separate `docker-compose.prod.yml` with different image-build strategy, networking, and healthchecks — see [[Deploy — Production Compose]].

## Docker Compose

**File:** `docker-compose.yml` at repo root.

All services on external network `hokimiyat_network`. Create it before first run:
```bash
docker network create hokimiyat_network
```

### Service startup order

```
postgres, redis, zookeeper
    → kafka
        → api
            → celery-worker → celery-beat
            → next-app
                → nginx
```

### Port map (host)

| Port | Service |
|---|---|
| 5432 | PostgreSQL |
| 6379 | Redis |
| 2181 | Zookeeper |
| 9092 | Kafka |
| 8080 | Kafka UI (dev profile) |
| 9000 | MinIO API |
| 9001 | MinIO Console |
| 8000 | FastAPI (direct, bypass nginx) |
| 3000 | Next.js (direct, bypass nginx) |
| 80/443 | Nginx (production entry) |

## Nginx

**Config:** `nginx/nginx.conf`
**SSL certs:** `nginx/ssl/`
**Well-known:** `nginx/well-known/` (ACME challenge)
**Fixed IP:** `172.21.0.100`

Nginx routes:
- `/api/v1/*` → FastAPI `:8000`
- `/ws/*` → FastAPI WebSocket `:8000`
- `/*` → Next.js `:3000`

## Database

**PostgreSQL 16.** Init scripts in `postgres/init/`.
Migrations managed by Alembic (`backend/alembic/`, `backend/alembic.ini`).

```bash
# Run migrations
cd backend && alembic upgrade head
```

## File storage

**MinIO** (S3-compatible). Default bucket: `hokimiyat-files`.
Backup bucket: `backups` (Celery beat job, configurable retention).

## Env vars

Copy `.env.example` → `.env` and fill:
```
POSTGRES_DB / POSTGRES_USER / POSTGRES_PASSWORD
REDIS_PASSWORD
SECRET_KEY          # JWT signing — change in production
MINIO_ROOT_USER / MINIO_ROOT_PASSWORD
FCM_SERVER_KEY      # Firebase push
SMTP_*              # Email delivery
EXPO_PUBLIC_API_URL # Domain for frontend env vars
```

## Celery jobs

| Job | Schedule | Description |
|---|---|---|
| DB backup | Daily | Dump PostgreSQL → MinIO backup bucket |
| Deadline reminders | Periodic | Notify assignees of approaching deadlines |
| Escalation check | Periodic | Escalate overdue tasks |
| Recurrence spawn | Periodic | Create tasks from recurring templates |

## Dev workflow

```bash
# Start all services
docker compose up -d

# Dev profile (includes Kafka UI)
docker compose --profile dev up -d

# View logs
docker compose logs -f api

# Run migrations
docker compose exec api alembic upgrade head

# Frontend dev (local, no docker)
cd frontend && pnpm dev
```
