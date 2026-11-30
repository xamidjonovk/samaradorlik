---
title: Dashboard — Region Map Widget
tags: [frontend, backend, dashboard, region, permissions]
date: 2026-06-25
status: done
---

# Dashboard — Region Map Widget

The `/region/map` interactive choropleth is embedded on the **dashboard** as a
permission-gated widget. See [[Region Analytics — Design System Alignment]] and
[[region-analyzer-merged-into-core-as-domain-app]].

> [!success] Default: admin only
> Gated by the new `dashboard:region_map` permission. `super_admin` has it by
> default; other roles get it from the admin permissions panel.

## Pieces

- **`components/region/RegionMapWidget.tsx`** — self-contained widget: `regionApi.meta()`
  for the indicator list (default = poverty / `Камбағаллик`), `regionApi.rank(iid, year)`
  for map data, reuses [[MapView]]. Wrapped in `.region-root` so `region.css`
  classes (`.loader`, `.send-btn`, `.controls`) resolve; outer shell is a shadcn
  `Card` to match the dashboard. Click a district → inline value readout. Header
  links to the full `/region/map`.
- **`app/(app)/dashboard/page.tsx`** — `const canRegionMap = useHasPermission("dashboard:region_map")`;
  widget is `dynamic(..., { ssr: false })` (ECharts is browser-only + lazy) and
  rendered only when `canRegionMap`.

## Permission wiring

- **`backend/app/shared/core/rbac.py`** — `Permission.DASHBOARD_REGION_MAP = "dashboard:region_map"`.
  `super_admin` gets it automatically: `get_effective_permissions` unions the
  static enum (`enum_keys`) for super_admin, so it works even before the migration runs.
- **Migration `r4a000region04`** — seeds the `permissions` catalog row + a
  `role_permissions` grant for `super_admin` (idempotent `ON CONFLICT DO NOTHING`),
  mirroring `r2a000region02` (region:view). Catalog row makes it appear in the
  admin permissions panel so it can be granted to other roles.

> [!warning] Migration gotcha — set `created_at` / `granted_at` explicitly
> This DB's `permissions` / `role_permissions` tables have **no server-side
> default** on `created_at` / `granted_at` (the model uses a Python-side default
> only). A raw `INSERT` that omits them hits `NotNullViolationError` and db-init
> exits non-zero. The seed migration sets both to `NOW()`. (The sibling
> `region:view` seed got away without it on DBs where the column had a default.)

> [!note] Deploy
> `alembic upgrade head` reaches `r4a000region04` cleanly (db-init verified, exit 0).
> No `api` restart required: `dashboard:region_map` is now a catalog row, and
> `super_admin`'s effective set is computed from the catalog dynamically. Redis
> perm cache (60s TTL) clears stale sets for already-logged-in non-admins.

> [!note] The widget's data calls hit region endpoints guarded by `region:view`.
> Admins have both. If `dashboard:region_map` is granted to a role lacking
> `region:view`, the map shell shows but data calls 403 — grant `region:view` too.
