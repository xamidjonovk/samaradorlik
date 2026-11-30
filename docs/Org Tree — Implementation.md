---
title: Org Tree — Implementation
tags:
  - org-tree
  - hierarchy
  - feature
date: 2026-06-29
status: shipped
---

# Org Tree Implementation (2026-06-29)

New organizational hierarchy tree view displaying department structure with employee workload metrics. Sidebar-gated by `org_tree:view` permission (default: admin-only). Real-time rendering with draggable nodes, bezier connectors, zoom controls, and inline profile previews.

## Architecture

```mermaid
graph LR
    FE["frontend/org-tree/page.tsx<br/>(permission gate)"]
    FE -->|useHasPermission| RBAC["RBAC check:<br/>org_tree:view"]
    FE -->|useQuery| API["GET /v1/org-tree"]
    API -->|FastAPI| BE["backend/app/domains/org_tree<br/>(hierarchy + member data)"]
    BE -->|SQL| DB[("postgres<br/>departments +<br/>employees")]
    FE -->|OrgTreeView.tsx| CANVAS["Custom LR Layout<br/>(SVG + React)"]
    CANVAS -->|drag + physics| COLLISION["Collision resolver<br/>(pushes overlapping<br/>nodes apart)"]
    CANVAS -->|ResizeObserver| HEIGHT["Per-card height<br/>measurement"]
    FE -->|ProfileDialog.tsx| PROFILE["GET /v1/users/{id}/profile<br/>(name, avatar, KPIs)"]
    CANVAS -->|right panel| PEOPLE["Dept info → head →<br/>employees → subs"]
```

## What shipped

### Backend (`backend/app/domains/org_tree/`)

- **`__init__.py`** — module entry point.
- **`schemas.py`** — Pydantic models:
  - `OrgEmployee` — `id`, `name`, `role`, `in_progress_count`, `score`
  - `OrgDeptNode` — `id`, `name`, `type`, `children` (recursive), `members`
  - `OrgTreeResponse` — root node, total node count.
- **`api.py`** — router with `GET /v1/org-tree`:
  - Role-scoped: `rahbar` + `super_admin` see all departments; others see own subtree.
  - Fetches department hierarchy from postgres.
  - Counts in-progress tasks per employee.
  - Fetches performance score from user profile.

### Backend (edits)

- **`backend/app/shared/core/rbac.py`** — added `Permission.ORG_TREE_VIEW = "org_tree:view"`.
- **`backend/app/main.py`** — registered org_tree router at `/v1`.
- **`backend/alembic/versions/u1a000orgtree01_seed_org_tree_permission.py`** — migration:
  - Seeds `org_tree:view` permission into `PermissionCatalog`.
  - Grants `org_tree:view` to `super_admin` role by default.
  - **MERGES prior alembic heads** (`i3j4k5l6m7n8` + `t1a000profile01`) into one.

### Frontend (`frontend/src/app/(app)/org-tree/`)

- **`page.tsx`** — entry point:
  - Permission gate: `useHasPermission("org_tree:view")`.
  - Fetches `/v1/org-tree` via `useQuery`.
  - Renders `<OrgTreeView>` with legend.
- **`OrgTreeView.tsx`** — custom hierarchy renderer:
  - **Layout**: Tidy LR (left-to-right) with SVG bezier connectors.
  - **Nodes**: Department cards (dept name + member count) and employee badges (name, role, in-progress count, score).
  - **Drag**: Click + drag to reposition; collision resolver pushes overlapping neighbors apart.
  - **Physics**: Frame-based velocity simulation; stable with early-stop on low velocity.
  - **Zoom**: Mouse wheel +/− or buttons; reset to fit-to-view.
  - **Lock**: Toggle to freeze all nodes (useful after manual arrangement).
  - **Fullscreen**: Expand canvas to viewport; top-left clamp + dynamic canvas growth.
  - **Right panel**: Click a node to show details (dept info → head → employees with scores → sub-departments).
- **`ProfileDialog.tsx`** — read-only profile popup:
  - Gradient header, avatar, KPI stat cards.
  - Fetches `GET /v1/users/{id}/profile`.
  - Modern modal with close button.

### Frontend (edits)

- **`frontend/src/lib/orgTreeApi.ts`** — new file:
  - `fetchOrgTree()` — GET /v1/org-tree.
  - `fetchUserProfile(userId)` — GET /v1/users/{id}/profile.
  - Type exports for schema alignment.
- **`frontend/src/app/(app)/layout.tsx`** — added sidebar NAV item:
  - Gated by `permissionKey: "org_tree:view"`.
  - Routes to `/org-tree`.

## BD issue → code mapping

| Artifact | File Path | Details |
|---|---|---|
| Org Tree permission | `backend/app/shared/core/rbac.py` | `Permission.ORG_TREE_VIEW = "org_tree:view"` |
| Alembic seed | `backend/alembic/versions/u1a000orgtree01_seed_org_tree_permission.py` | Seeds permission + assigns to super_admin; **merges prior heads** |
| Backend domain | `backend/app/domains/org_tree/` | Schemas + API router |
| Frontend page | `frontend/src/app/(app)/org-tree/page.tsx` | Permission gate + query |
| Frontend renderer | `frontend/src/app/(app)/org-tree/OrgTreeView.tsx` | Tidy LR + drag + collision + zoom |
| Profile dialog | `frontend/src/app/(app)/org-tree/ProfileDialog.tsx` | Read-only profile with KPIs |
| API lib | `frontend/src/lib/orgTreeApi.ts` | Fetch wrappers + types |
| Sidebar nav | `frontend/src/app/(app)/layout.tsx` | Added org-tree NAV item |

## Gotchas & setup

> [!warning]
> **Alembic migration must run**: When deploying to a fresh or existing environment, run `alembic upgrade head` to:
> 1. Seed `org_tree:view` permission into the PermissionCatalog.
> 2. Grant permission to `super_admin` role.
> 3. Merge prior alembic heads into a single lineage.

> [!note]
> **Permission default is admin-only**: Only `super_admin` role receives `org_tree:view` by default. To grant to other roles, manually add via the admin panel or issue a new migration. Role-scoped data access (own subtree vs. all depts) is enforced at the API level.

> [!success]
> **Frontend revisions applied**: ~14 fixes during dev—stale closure refs in collision, zoom/selectedId stability, SVG keys, functional setState toggles, self-healing selectedId, lifted HierarchyRow open state, a11y on rows/fullscreen, ProfileDialog guard, API error handling.

## Related notes

- [[Audio System — Plan]] — reference for architecture pattern
- [[Audio System — Operations]] — reference for deployment gotchas

---
*Next session: monitor permission grants, gather UX feedback on drag/zoom responsiveness, consider caching hierarchy for large orgs.*
