---
title: Users — Department Head Auto-Sync
date: 2026-07-02
status: shipped
tags: [users, departments, rbac, feature]
---

## Overview

Auto-sync reconciles `departments.head_id` whenever a user's role is set to or changed from `BOLIM_BOSHLIGHI` (department head). Ensures department head pointers always reflect the current user state without manual intervention.

## Behavior

- **Set role to BOLIM_BOSHLIGHI** → `department.head_id = user.id` (overwrites any existing head; last-write-wins)
- **Change head to different role** → old department's `head_id` is cleared
- **Move head to new department** → old department cleared, new department set
- **BOLIM_BOSHLIGHI without department** → rejected with HTTP 400 (required invariant)

## Implementation

### Files

- **`backend/app/domains/users/head_sync.py`** (new)
  - `sync_head_for_user(db, user)` — idempotent reconciliation; loads current user state and dept, updates dept.head_id if needed; no commit (caller owns transaction)
  - `require_dept_for_head(role, dept_id)` — raises HTTPException 400 if role is `BOLIM_BOSHLIGHI` and `dept_id` is None

- **`backend/app/domains/users/api.py`** (modified)
  - `POST /users` (create) — calls `require_dept_for_head()`, flushes to materialize `user.id`, then syncs
  - `PATCH /users/{id}` (update) — syncs after assignment
  - `PATCH /users/{id}/role` — syncs after role change

- **`backend/tests/test_head_sync.py`** (new, 5/5 passing)
  - Tests: set head, move head, remove head, reject head without dept, idempotent sync

## Commit

```
7c3802e feat(users): auto-sync department head_id when user role is BOLIM_BOSHLIGHI
```

## Related

- [[RBAC — Dynamic Permissions Plan.md]] — broader RBAC design and role hierarchy
