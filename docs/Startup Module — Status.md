---
title: Startup Module — Status
tags: [status, shipped, backend, frontend, module/startups]
date: 2026-05-12
status: shipped
---

# Startup Module — Status (2026-05-12)

Registry of institution-wide startups. Fully shipped as of master `1d79523`. Documents the as-built state and all deviations from [[Startup Module — Plan]].

## What shipped

All Phase 1 items delivered. The module is demo-able end-to-end: create, district picker, status machine, links, file uploads, member roster, delete confirm, table list view, and dynamic RBAC gating.

## Deviations from plan

These are real code facts, not speculative.

| Area | Plan said | Shipped state | Commit |
|---|---|---|---|
| `startups` columns | `department_id` + `created_by` FK | Neither column exists. Flat global list; no user FKs anywhere on the startup row. | `a4764bf` |
| `startup_members` | `user_id (FK users)` + `role_label` + `bio` | Free-text `name` (varchar 255) + `role_label` + `bio`. No `user_id`. No uniqueness constraint. | `f84a2b2` |
| `startups.district_id` | Not in original plan | Added: `uuid FK → districts.id ON DELETE SET NULL`, nullable. New `districts` domain seeded with 14 Toshkent viloyati tumanlar. | `07bf129` |
| Permission model | Hardcoded role check (bolim_boshlighi / rahbar / super_admin) | Replaced with DB-backed `_require_perm(user, "startup:X", db)` calling `perm_service.has_permission`. 7 keys wired. | `f6c44a3` |
| Initial status on create | Hardcoded to `idea` | `StartupCreate.status` field (optional, default `idea`). Selector visible on create form only. First `StartupStatusChange` row uses chosen status. | `4a0a37c` |
| List view | Card layout | Replaced with `<Table>`. Columns: Nomi, Bosqich, Tuman, G'oya (hidden md-), links count, files count, members avatars. Row click navigates to detail. | `431cd1e` |
| Delete confirm | Full modal dialog | Inline popover via shared `ConfirmDeleteButton`. Trash icon → inline "O'chirish / Bekor" buttons; click-outside dismisses. Used on link, file, and member rows. | `362327a` |
| Edit-time status change | Status selector absent in edit | `StartupFormDialog` shows status selector in edit mode. On save, if status changed, calls `POST /v1/startups/{id}/status` (state machine + super_admin bypass still applied). Backend rejections surface as dialog error. | `234b4db` |
| LinksPanel | Static list on detail page | Replaced with interactive `LinksPanel` component. Add/remove inline, gated by `startup:update`. | `234b4db` |

## As-built data model

> [!note]
> The ER diagram below reflects what is actually in `backend/app/domains/startups/models.py` at `1d79523`.

```mermaid
erDiagram
  districts ||--o{ startups : district
  startups ||--o{ startup_links : has
  startups ||--o{ startup_files : has
  startups ||--o{ startup_members : has
  startups ||--o{ startup_status_changes : has
```

### `startups`

| col | type | notes |
|---|---|---|
| `id` | uuid PK | |
| `title` | varchar(255) | required |
| `idea` | text | required |
| `status` | SAEnum(`idea`,`mvp`,`dev`,`prod`) | `values_callable` sends lowercase to PG; default `idea` |
| `district_id` | uuid FK → districts.id | nullable, `ON DELETE SET NULL` |
| `created_at`, `updated_at` | timestamptz | |
| `deleted_at` | timestamptz | soft delete, indexed |

No `department_id`, no `created_by`, no `uploaded_by`. Relationships are all lazy-loaded via `selectinload` at query time.

### `startup_members`

| col | type | notes |
|---|---|---|
| `id` | uuid PK | |
| `startup_id` | uuid FK → startups CASCADE | |
| `name` | varchar(255) | free text, no FK to users |
| `role_label` | varchar(100) | e.g. "CTO", "Designer" |
| `bio` | text | nullable |
| `created_at` | timestamptz | |

No `user_id` FK. No uniqueness constraint — duplicate names are allowed.

### `districts` (new domain)

Read-only seeded table. 14 Toshkent viloyati tumanlar.

| col | type |
|---|---|
| `id` | uuid PK |
| `name_uz` | varchar(255) |
| `name_ru` | varchar(255) |
| `name_en` | varchar(255) |
| `sort_order` | integer |
| `is_active` | boolean |

API: `GET /v1/districts` — auth required, returns active districts ordered by `sort_order, name_uz`.

## Permission keys

Seeded into `permissions` table and `role_permissions` by migration `ee05ff06aa07`.

| Key | kuzatuvchi | xodim | bolim_boshlighi | rahbar | super_admin |
|---|---|---|---|---|---|
| `startup:read` | yes | yes | yes | yes | yes |
| `startup:create` | — | yes | yes | yes | yes |
| `startup:update` | — | yes | yes | yes | yes |
| `startup:delete` | — | — | yes | yes | yes |
| `startup:transition` | — | yes | yes | yes | yes |
| `startup:manage_files` | — | yes | yes | yes | yes |
| `startup:manage_members` | — | yes | yes | yes | yes |

All 7 keys are resolved via `perm_service.has_permission(user, key, db=db, redis=redis)` in `backend/app/domains/startups/api.py`. The old `service.can_*` helpers were removed in `f6c44a3`.

> [!warning]
> `POST /v1/startups/{id}/status` still has an inline `role == Role.SUPER_ADMIN` check at `api.py` in addition to `_require_perm("startup:transition")`. The inline check allows super_admin to bypass the forward-only state machine (not a permission bypass — it controls which transitions are legal). See [[RBAC — Migration Inventory]] `domains/startups/api.py:306`.

## Frontend layout (as-built)

```
frontend/src/app/(app)/startups/
├── page.tsx                  # table list: search + status chips + pagination, URL-synced
├── [id]/page.tsx             # detail: header, LinksPanel, FileUploadZone, MembersPanel, StatusTransitionDialog
└── _components/
    ├── ConfirmDeleteButton.tsx   # shared inline popover used by links/files/members
    ├── DeleteConfirmDialog.tsx   # full-modal variant (used for startup-level delete)
    ├── FileUploadZone.tsx        # drag-drop + MIME whitelist + inline delete
    ├── LinksPanel.tsx            # add/remove links inline
    ├── MembersPanel.tsx          # add/edit/remove members
    ├── StartupFormDialog.tsx     # create + edit; district selector; status selector (create: any, edit: calls /status)
    ├── StatusBadge.tsx           # chip for idea/mvp/dev/prod
    └── StatusTransitionDialog.tsx # advance status with optional note
```

Permission hook: `useHasPermission("startup:X")` from `@/hooks/use-permissions`. No static `permissions.ts` — that file was deleted in `f6c44a3`.

## Known gotchas

> [!warning]
> **MinIO helpers are synchronous.** `put_object`, `presigned_get_url`, and `delete_object` read `settings.MINIO_BUCKET` themselves — they do not accept `bucket=` and are not `await`able. Three upload/download call sites previously passed `bucket=` and awaited, causing `TypeError` on every upload. Fixed in `5bc911b`. Do not add `await` or `bucket=` kwargs when calling these helpers.

> [!warning]
> **SQLAlchemy async relationship assignment.** Do not assign directly to ORM relationship attributes (`startup.members = [...]`) on an object that has not been fully loaded in an async session. This triggers lazy-load → `MissingGreenlet`. Add child rows via `db.add()` and let FK cascade handle hydration. Fixed in `6a907a4`.

> [!note]
> **SAEnum lowercase.** PostgreSQL enum type stores lowercase values (`idea`, not `IDEA`). The ORM model uses `values_callable=lambda x: [e.value for e in x]` on all three `SAEnum` columns. If you add new status columns for another domain, copy this pattern — omitting it causes silent enum mismatch errors. Fixed in `6b37b3a`.

## Related

- [[Startup Module — Plan]] — original design document
- [[RBAC — Dynamic Permissions Plan]] — permission system this module plugs into
- [[RBAC — Migration Inventory]] — remaining inline role checks to migrate
- [[Audio System — Docker Services]] — MinIO bucket shared with this module
