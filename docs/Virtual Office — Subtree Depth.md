---
title: Virtual Office — Sub-department Subtree Depth
tags: [virtual-office, rbac, departments, membership]
date: 2026-06-29
status: implemented
---

# Virtual Office — Sub-department Subtree Depth

Extends the dynamic membership rule from [[Virtual Office — Merge]] so a
department head's office spans the **full sub-department subtree**, with an
admin-configurable per-department depth cap.

> [!note] Problem
> The old dept-head scope only collected the head's own department + departments
> they directly head (`departments.head_id == me`). The org tree
> (`departments.parent_id`, adjacency list — no path/depth column) was never
> walked, so members of **sub-departments** (children, grandchildren, …) were
> missing from the office and from Gemini's assignable set.

## Rule (updated)

- **Raxbar** (`RAHBAR`/`SUPER_ADMIN` or `level<=1`) office → all active `level==2`
  users. **Unchanged.**
- **Bo'lim boshlig'i** (`level==2`) office → users across the **subtree** of the
  department(s) they head/own, with `level > owner.level`. The subtree is bounded
  by each seed department's `office_view_depth`:
  - `NULL` (default) → unlimited (full subtree)
  - `0` → own department only (old behavior)
  - `N` → N levels below the seed

## Implementation

- **Column**: `departments.office_view_depth INTEGER NULL`
  ([[Virtual Office — Merge|models.py]] — `backend/app/domains/departments/models.py`).
- **Schema**: `office_view_depth: Optional[int] = Field(ge=0)` on
  `DepartmentCreate`/`DepartmentUpdate`/`DepartmentOut`. Flows through the existing
  `model_dump`/`setattr` admin loops — no endpoint code change. PATCH guarded by
  `ADMIN_DEPARTMENTS`.
- **Resolution**: `_subtree_dept_ids` in `virtual_office/membership.py` — a
  Postgres `WITH RECURSIVE` CTE over `parent_id`, seeded at depth 0 with each
  seed's `office_view_depth` as the cap, propagated down its branch; stops a branch
  when `depth+1 > cap` (NULL = no cap). Shared `_scope_dept_ids` is used by both
  `get_office` and `assignable_members` to avoid drift.

> [!warning] Migration heads
> `v1a000voffice03_office_view_depth` adds the column **and merges 3 forked
> migration heads** (`u1a000orgtree01`, `a2b3c4d5e6f7`, `e5f6a7b8c9d0`) into a
> single linear head so `alembic upgrade head` resolves.

> [!note] API limitation
> `update_department` uses `model_dump(exclude_none=True)`, so depth cannot be
> reset back to `NULL` (unlimited) via PATCH once set — consistent with all other
> dept fields. Add explicit "clear" support if needed.

## Tests

`backend/tests/test_virtual_office_membership.py` — head→child→grandchild tree:
default = full subtree, `depth=0` = own-only, `depth=1` = children-not-grandchildren,
raxbar unchanged, `assignable_members` spans subtree. 5/5 pass.

Frontend `OfficeOut` shape (`scope`, `owner`, `members[]`) is unchanged — `members[]`
just carries more entries.
