---
title: System Architecture
tags: [architecture, infrastructure, stack]
date: 2026-05-07
status: current
---

# System Architecture

## Stack

```
[Android App]  [Next.js Browser]
      │                │
      └────────┬───────┘
               ▼
          [Nginx :443]
         /            \
    /api/v1         /ws
      │               │
  [FastAPI]      [Kafka WS Bridge]
      │               │
  [PostgreSQL]   [Kafka + Zookeeper]
  [Redis]        [Celery Worker/Beat]
  [MinIO]        [Firebase FCM]
```

## Services (docker-compose)

| Service | Image | Port | Role |
|---|---|---|---|
| `postgres` | postgres:16-alpine | 5432 | Primary DB |
| `redis` | redis:7-alpine | 6379 | Cache + Celery broker |
| `zookeeper` | cp-zookeeper:7.5.0 | 2181 | Kafka coord |
| `kafka` | cp-kafka:7.5.0 | 9092 | Event bus |
| `kafka-ui` | provectuslabs/kafka-ui | 8080 | Dev only (profile=dev) |
| `minio` | minio/minio | 9000/9001 | File storage (S3-compat) |
| `api` | ./backend | 8000 | FastAPI REST + WS |
| `celery-worker` | ./backend | — | Async task runner |
| `celery-beat` | ./backend | — | Scheduled jobs |
| `next-app` | ./frontend | 3000 | Next.js web app |
| `nginx` | nginx:alpine | 80/443 | Reverse proxy, SSL |

## Network

All services on `hokimiyat_network` (external). Nginx IP fixed at `172.21.0.100`.

## Data flows

- **REST**: Browser/App → Nginx → FastAPI → PostgreSQL
- **Events**: FastAPI domain → Kafka producer → Kafka topic
- **Notifications**: Kafka consumer (notifications domain) → FCM / in-app
- **Audit**: Domain events → Kafka → audit consumer → PostgreSQL
- **Realtime**: Kafka WS bridge pushes to frontend WebSocket connections
- **Scheduled**: Celery Beat → Celery Worker → async tasks (backups, reminders)
- **Files**: FastAPI → MinIO (S3-compatible bucket `hokimiyat-files`)

## Auth

- JWT tokens (python-jose), RBAC in `shared/core/rbac.py`
- TOTP 2FA via `pyotp`
- Password change enforced on first login

## Key env vars

```
DATABASE_URL     postgresql+asyncpg://...
REDIS_URL        redis://:...@redis:6379/0
KAFKA_BOOTSTRAP_SERVERS  kafka:29092
SECRET_KEY       JWT signing key
MINIO_*          S3-compatible file storage
FCM_SERVER_KEY   Firebase push notifications
SMTP_*           Email delivery
```
