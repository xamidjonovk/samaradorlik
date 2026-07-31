# Staff monitoring module — design

**Date:** 2026-07-31
**Permission key:** `staff:view`
**Status:** approved design, ready for implementation plan

## Problem

Department heads have no way to see how their staff actually use the system.
The org tree shows structure and in-progress task counts, but not effort over
time — whether a person acts on tasks steadily or lets them sit.

Two gaps block this:

1. **No user-to-user reporting relation.** Hierarchy today is strictly
   `user → department → parent department → head_of(parent)`. There is no
   `manager_id` anywhere. A department cannot express "these five people report
   to Karimov" without inventing a fake sub-department.
2. **No activity aggregation.** `audit_logs` records task events with
   `(user_id, created_at)` but logins are not audited at all, there is no
   aggregation endpoint, and no composite index to make a per-user time series
   cheap.

## Scope

A sidebar module showing a department hierarchy of expandable blocks. Each
block is a head; expanding reveals their staff and sub-departments,
recursively. Every person and every subtree carries a GitHub-style activity
heatmap driven by a weighted KPI score.

Out of scope for v1: weights admin UI, per-square drill-down to underlying
audit rows, CSV export, low-activity alerting.

## Decisions

| # | Decision | Rationale |
|---|---|---|
| 1 | `User.manager_id` self-FK, not sub-departments | Sub-depts would force fake org units to express informal reporting. Multiple heads per dept = multiple users with `manager_id IS NULL`. |
| 2 | Weighted KPI score, not raw event count | Answers "effort vs lazy", which raw counts cannot — one login ≠ one completed task. |
| 3 | Weights in a DB table, seeded, no admin UI | Real numbers are unknowable until real data exists. `UPDATE activity_weights` today; UI later only if tuning actually happens. |
| 4 | Unknown action → weight 0 | Explicit opt-in. Excludes `*_auto`, `ai_created`, `auto_created` with no blocklist to maintain. |
| 5 | Dept-subtree scoping, not permission-only | Limits blast radius of a grant. Heads see down, never sideways. |
| 6 | Range toggle 30/90/365, default 90 | A year of gov task data is sparse; the useful signal is recent. |
| 7 | Collapsed block shows rolled-up subtree heatmap | Lets a viewer scan eight departments, spot the pale grid, then drill in. |
| 8 | Permission defaults to nobody | Explicit requirement. Surveillance-adjacent capability should be granted deliberately, not inherited by role. |
| 9 | Staff can see their own strip | People being measured should see the measure. Costs one branch in `resolve_scope`. |

## Data model

All changes additive.

### `User.manager_id`

Nullable self-FK to `users.id`, indexed, `ondelete=SET NULL`.

- `NULL` = reports to nobody within the department; renders as a dept-level head block.
- Multiple heads per department = multiple users in it with `manager_id IS NULL`.
- **Cycle guard** enforced in service on write: walk the chain upward, reject if
  the subject appears.
- **Same-subtree constraint** enforced in service, not the database: a manager
  must belong to the same department subtree as their report.

This is independent of `Department.head_id`, which stays as-is and continues to
be auto-derived from role by `users/head_sync.py`.

### `activity_weights`

| Column | Type | Notes |
|---|---|---|
| `action` | String(50) | PK, matches `audit_logs.action` |
| `category` | String(20) | `task` \| `auth` \| `other` |
| `weight` | Integer | contribution to daily score |
| `label_uz` | String(255) | for the future admin UI and tooltips |
| `is_active` | Boolean | soft-disable without deleting the row |

Seeded by migration. An action absent from this table contributes nothing,
because the aggregation query inner-joins against it.

### Login audit emission

`AuditLog(entity_type="auth", action="login", ...)` at the three call sites in
`backend/app/domains/auth/api.py` (:174, :249, :309). Today those lines only
stamp `User.last_login_at`, a single overwritten timestamp rather than an event
stream. Nothing existing changes; this is new emission alongside it.

### Index

Composite `(user_id, created_at)` on `audit_logs`. Currently `user_id` is not
indexed at all and `created_at` is indexed separately, so a per-user year query
would scan.

## Backend

New domain `backend/app/domains/staff/`, copying the structure of the reference
module `backend/app/domains/calendar/`: `models.py` + `schemas.py` +
`service.py` + `api.py`.

`models.py` holds `ActivityWeight` only. `manager_id` belongs on the existing
`User` model.

### `service.py`

Business logic lives here; `api.py` carries none.

**`resolve_scope(viewer) -> set[user_id]`**

| Viewer | Sees |
|---|---|
| `super_admin`, `rahbar` | all users |
| department head (`Department.head_id` points at them) | own department subtree, walked via `Department.parent_id` |
| has reports via `manager_id` but is not a dept head | own `manager_id` subtree |
| anyone else | self only |

Precedent for walking the department chain upward:
`backend/app/domains/initiative/service.py:11-17, 89-94`.

**`build_hierarchy(dept_id, user_ids)`** — department tree nodes, each carrying
its heads (members with `manager_id IS NULL`) and their recursive report chains.

**`activity_series(user_ids, from, to)`** — a single grouped query:

```
audit_logs JOIN activity_weights ON audit_logs.action = activity_weights.action
WHERE user_id IN (...) AND created_at BETWEEN ... AND activity_weights.is_active
GROUP BY user_id, date(created_at), category
```

Returns weighted sum and raw count per user per day per category. The inner
join is what implements decision #4.

### `api.py`

`router = APIRouter(prefix="/staff", tags=["staff"])`. Every route guarded by
`require_permission(Permission.STAFF_VIEW)`.

| Route | Returns |
|---|---|
| `GET /staff/tree` | department tree, heads, reports — scoped |
| `GET /staff/activity?user_ids=&range=90` | per-user daily series |
| `GET /staff/activity/rollup?dept_id=&range=90` | subtree-aggregated series |
| `PATCH /staff/users/{id}/manager` | set/clear `manager_id`; cycle-guarded, audited |

Rollup is a distinct route rather than a flag on `/staff/activity`, so the
collapsed view fetches one cheap aggregated row per department and expansion
lazily fetches individual series.

`PATCH /staff/users/{id}/manager` additionally requires `admin:users`.

### Permission registration

Three-step contract, matching how every existing module ships:

1. `STAFF_VIEW = "staff:view"` added to the `Permission` enum in
   `backend/app/shared/core/rbac.py`. This avoids repeating the existing
   `initiative:*` drift, where DB catalog keys have no enum member and are
   therefore invisible to anything iterating `Permission`.
2. Alembic seed inserts the `permissions` catalog row with `category = "staff"`.
3. **Zero `role_permissions` rows seeded** — decision #8. Super admin still
   reaches the module via the enum floor at
   `backend/app/domains/permissions/service.py:46-52`; everyone else needs an
   explicit per-user grant.

No admin UI work is required. `UserOverridesTab` renders whatever the catalog
contains, grouped by `category`, so the module appears in the permission
manager automatically.

### Migration

One revision, `down_revision = "zz01merge_roledesc_form"` (the current single
head — the repo must keep exactly one). Contents: `users.manager_id`,
`activity_weights` table and seed rows, the composite `audit_logs` index, and
the `staff:view` catalog row.

## Frontend

### Sidebar

One entry appended to the `NAV` array in
`frontend/src/app/(app)/layout.tsx:97-181`, with
`permissionKey: "staff:view"` and label "Xodimlar nazorati". The existing gate
at `layout.tsx:443-454` treats `permissionKey` as a hard veto checked first, so
there is no gating code to write.

### Page

`frontend/src/app/(app)/staff/page.tsx` plus `_components/`, following the
reference page `frontend/src/app/(app)/calendar/page.tsx`.

- **`page.tsx`** — `useHasPermission("staff:view")` gate with a lock screen on
  deny (the `org-tree/page.tsx:10,19` pattern); range toggle 30/90/365;
  column toggle 1/2 defaulting to 1, persisted to `localStorage`.
- **`StaffTree.tsx`** — recursive department blocks. Collapsed: head identity,
  rolled-up subtree heatmap, staff and sub-department counts. Expanded: staff
  rows each with their own heatmap strip, then nested sub-department blocks,
  recursing.
- **`ActivityHeatmap.tsx`** — the squares. Seven-row grid, one column per week,
  five intensity buckets keyed off weighted score.
- **`ManagerAssignDialog.tsx`** — assign a manager to a user; visible only with
  `admin:users`.

Two-column mode is `grid-template-columns` on the block list. No second layout
tree.

### Heatmap color

Not literal GitHub green. A green-only ramp conflates "no data" with "low
activity" and reads as a verdict on a named person. Instead: a single-hue
sequential ramp, with the empty state visually distinct from the lightest ramp
step (neutral outline rather than palest fill), and a tooltip carrying raw
count alongside weighted score so a pale square reads as fact rather than
accusation. Build against the `dataviz` skill for an accessible ramp that holds
up in both light and dark themes.

## Testing

`backend/tests/test_staff_*.py`, following the `test_calendar_*.py` convention.

- scope resolution per viewer class: super_admin, dept head, mid-manager, plain `xodim`
- `manager_id` cycle rejection
- `manager_id` cross-department rejection
- weighted aggregation: known actions summed correctly
- unknown action contributes 0
- `*_auto` and `ai_created` excluded from series
- `GET /staff/tree` returns 403 without `staff:view`
- rollup equals the sum of the subtree's individual series

## Definition of done

- `bash .claude/verify.sh` → PASS
- `ui-verifier` subagent PASS: no console errors, 390px mobile intact
- Real `curl` output shown for each new endpoint
- `reviewer` subagent → MERGE OK
- `bd close` + commit

## Open considerations

This module makes per-person productivity legible to a management chain, which
is a real change in what the system exposes about named staff. Three choices
above are deliberate hedges rather than incidental defaults, and should survive
any future simplification pass: default-deny on the permission (#8),
dept-subtree scoping so one grant does not expose the whole organisation (#5),
and self-visibility so measured staff can see their own measure (#9).
