---
title: Backend Structure
tags: [backend, fastapi, python, domains]
date: 2026-05-07
status: current
---

# Backend — FastAPI

**Path:** `backend/`
**Framework:** FastAPI 0.115 + SQLAlchemy async + Alembic

## Entry point

`backend/app/main.py` — FastAPI app, mounts all domain routers

## Layout

```
backend/app/
├── main.py                  # App factory, router registration
├── domains/                 # Business domains (DDD bounded contexts)
│   ├── auth/                # JWT + 2FA login, password change
│   ├── users/               # User CRUD, profiles, roles
│   ├── departments/         # Department hierarchy
│   ├── tasks/               # Core task lifecycle (largest domain)
│   ├── blockers/            # Task blocker management
│   ├── deadline_requests/   # Formal deadline extension requests
│   ├── recurrences/         # Recurring task scheduling (cron)
│   ├── notifications/       # In-app + FCM push notifications
│   ├── calendar/            # Business calendar (holidays, working days)
│   ├── saved_views/         # Saved filter/view presets
│   ├── audit/               # Audit log consumer + API
│   └── reports/             # KPI reports, audit exports (xlsx/pdf)
└── shared/                  # Cross-cutting infrastructure
    ├── core/
    │   ├── config.py        # Pydantic settings from env
    │   ├── security.py      # Password hashing, JWT
    │   └── rbac.py          # Role-based access control
    ├── db/session.py        # Async SQLAlchemy session factory
    ├── kafka/
    │   ├── producer.py      # Async Kafka event publisher
    │   └── ws_client.py     # WebSocket bridge (Kafka → frontend)
    ├── notifications/       # Shared notification publisher + query
    ├── audit/               # Shared audit event publisher
    ├── identity/lookup.py   # User identity lookup helper
    ├── storage/minio_client.py  # MinIO file storage client
    └── task_flow/
        ├── coordinator.py   # Task state machine coordinator
        ├── flags.py         # Task flag logic
        └── queries.py       # Shared task queries
```

## Domain file convention

Each domain follows:
```
domain/
├── models.py     # SQLAlchemy ORM models
├── schemas.py    # Pydantic request/response schemas
├── service.py    # Business logic
├── api.py        # FastAPI router (mounted in main.py)
└── consumer.py   # Kafka consumer (audit, notifications only)
```

## Celery

- `celery/app.py` — Celery app factory
- `celery/tasks/` — async jobs (backups, scheduled reminders)
- Broker: Redis db=1
- Beat schedule: cron-based via `croniter`

## Import linter

`backend/.importlinter` enforces DDD boundaries — domains must not import each other directly; use shared layer.

## Testing

`pytest` + `pytest-asyncio`. Tests at `backend/tests/`.
