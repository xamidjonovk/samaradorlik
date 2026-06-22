---
title: Task Flow — Assignment Rules
tags: [tasks, rbac, admin, assignment]
date: 2026-06-22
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

## Related

- [[RBAC — Migration Inventory]]
- [[Platform]]
