---
title: Task Flow — Assignment Rules
tags: [tasks, rbac, admin, assignment]
date: 2026-07-02
status: implemented
---

# Task Flow — Assignment Rules

> [!success] projects-o9i1
> Admin-configurable gating layer that decides **who may assign tasks to whom**.
> Layered on top of the existing [[RBAC — Migration Inventory|RBAC]] roles,
> department hierarchy, and seniority levels.

## Goal

- Only **super admin** configures the flow (`taskflow:config` permission).
- Web + mobile task-create pickers list **only** users the assigner may target.
- A **department head** can assign only within **its own department subtree**.
- The **task creator is always excluded** from the assignee list (unless a rule opts in).
- Backend is the **authoritative boundary**; UI filtering is a convenience mirror.

## Model — `task_flow_rules`

A rule matches an *assigner* (the creator) when **both** scope fields match
(`NULL` = wildcard). The most specific enabled rule wins.

| Field | Meaning |
|---|---|
| `scope_role` | rule applies to assigners with this role (NULL = any) |
| `scope_department_id` | rule applies to assigners in this dept (NULL = any) |
| `min_level` / `max_level` | allowed assignee seniority band (1=highest … 9=lowest) |
| `allow_cross_dept` | false ⇒ assignees restricted to assigner's dept subtree |
| `allow_assign_creator` | false (default) ⇒ creator excluded from own list |
| `enabled` | toggle without deleting |
| `priority` | lower wins among equally-specific rules |

### Default policy (no rule matches)

```mermaid
flowchart TD
  A[Assigner creates task] --> B{Role?}
  B -->|super_admin / rahbar| C[Any active user, any level, cross-dept]
  B -->|everyone else incl. dept head| D[Own department subtree only]
  C --> E[Exclude creator]
  D --> E
  E --> F[Assignable list]
```

## Where it lives

- **Backend domain:** `backend/app/domains/taskflow/`
  - `models.py` — `TaskFlowRule`
  - `service.py` — `get_assignable_users()` + `validate_assignment()` (single source of truth)
  - `api.py` — `GET /task-flow/assignable-users` (any assigner) + `/task-flow/rules` CRUD (super admin)
- **Enforcement:** `tasks/api.py::create_task` calls `validate_assignment()` → `422` on illegal assignee.
- **Permission:** `taskflow:config` in `shared/core/rbac.py` (super admin gets all enum keys).
- **Migration:** `alembic/versions/k5l6m7n8o9p0_add_task_flow_rules.py`.
- **Web:** admin panel `frontend/src/app/(app)/admin/task-flow/page.tsx`; `CreateTaskForm` now reads `taskFlowApi.assignableUsers()`.
- **Mobile:** `UserApi.assignableUsers()` → `UserRepository.listAssignable()` → `TaskNewViewModel.loadUsers()`.

> [!note] Override
> `super_admin` bypasses the assignee gate (full override) but the
> creator-exclusion rule still holds unless the active policy allows
> self-assignment.

## Gate coverage — ALL creation paths (samaradorlik-89i)

> [!success] samaradorlik-89i
> Originally the gate fired on only the manual `POST /tasks` endpoint (2 of 8
> creation paths). Every task-creation path now honours the admin task-flow
> config.

Two enforcement styles, chosen per path:

- **Hard-reject** (`validate_assignment` → `422`) — direct, interactive edits by
  a logged-in user. Matches manual create.
- **Review flow** (`split_assignees` + `flag_task_for_review`) — automated /
  AI / cloned paths where hard-failing the whole batch is wrong. The task is
  created with the **allowed subset**; rejected assignees are recorded on
  `tasks.needs_review` + `tasks.review_reason`, and a `task_needs_review`
  notification goes to the creator **and every REVIEWER in the creator's dept
  subtree** (`find_reviewers`). The reviewer reassigns to an allowed user or
  coordinates with an admin. **No new `TaskStatus`** — a task with no allowed
  assignee stays `CREATED`.

| Path | File | Style |
|---|---|---|
| Manual create / subtask | `tasks/api.py::create_task` | hard-reject |
| Reassignment (added-only) | `tasks/api.py::update_assignees` | hard-reject |
| V-office chat/audio/document | `virtual_office/service.py::_create_task_for_member` | review flow |
| AI candidate approval | `audio/api.py::approve_candidate` | review flow |
| AI task agent worker (Kafka) | `celery/tasks/ai_task_agent_worker.py::_process_command` | review flow (originator = `creator` from msg `user_id`) |
| Recurring materialization | `celery/tasks/recurring.py::materialize_one` | review flow (re-validates cloned assignees vs template creator's **current** rules) |

### Shared helpers (`taskflow/service.py`)

- `split_assignees(db, assigner, ids) -> (allowed, rejected)` — non-raising
  partition; order-preserving, de-duplicated. super_admin → all but self.
- `find_reviewers(db, creator) -> list[User]` — active `REVIEWER`-role users in
  the creator's dept subtree (falls back to any active reviewer if creator has
  no dept, so a flagged task is never orphaned).
- `flag_task_for_review(db, task, *, creator, rejected_ids, context)` — sets the
  flag + reason and publishes `task_needs_review` to creator + reviewers.

### Schema + review queue

- `tasks.needs_review` (bool, default false) + `tasks.review_reason` (text) —
  migration `x1a000review01`. Surfaced in `TaskOut`.
- `GET /tasks?needs_review=true` — reviewer's queue filter.
- `NotificationType.TASK_NEEDS_REVIEW` enum member + PG `ALTER TYPE` migration
  `x2a000review02` (notif type column is a Postgres enum).

## Related

- [[RBAC — Migration Inventory]]
- [[Platform]]
