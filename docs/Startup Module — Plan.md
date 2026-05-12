---
title: Startup Module — Plan
tags: [plan, backend, frontend, module/startups]
date: 2026-05-12
status: shipped
---

> [!success] Module shipped (2026-05-12)
> Full CRUD, district picker, status state machine, inline link/file/member management, and RBAC-gated UI are all live on master. See [[Startup Module — Status]] for the as-built vs. plan delta.

> [!info] Superseded design notes
> Sections 2 and 8 below reflect the **original plan**. For the actual shipped data model and permission keys, see [[Startup Module — Status]].

# Startup Module — Plan

Registry of registered startups inside the hokimiyat task-management platform. New sidebar entry, dedicated list + detail views, file attachments, team roster, and a status timeline (`idea → mvp → dev → prod`).

Mirrors the conventions established by [[Audio System — Plan]] and the existing `tasks` domain: FastAPI domain under `backend/app/domains/startups/`, Next.js routes under `frontend/src/app/(app)/startups/`, MinIO for file storage, RBAC via `app.shared.core.rbac.Role`, audit via `AuditLog`.

> [!note]
> This is a planning doc. Implementation is tracked in `bd` — see the issue list at the bottom. `bd ready` will surface the first issue in dependency order.

## 1. Architecture decisions

Each line: decision + the trade-off it accepts.

- **Stack: FastAPI + Postgres + MinIO + Next.js, no new deps.** Reuses every existing primitive (`Base`, `AuditLog`, `minio_client.put_object`, `get_current_user`, `Role`). Trade-off: status timeline is a plain audit table, not an event-sourced log — fine because timeline cardinality is low (≤4 transitions per startup).
- **Module boundary: `backend/app/domains/startups/`** with `models.py`, `schemas.py`, `api.py`, `service.py`. Trade-off: keep `service.py` thin — most logic lives in the router until complexity warrants a split, matching how `tasks/` evolved.
- **Status as enum + state machine, not free text.** `StartupStatus = idea | mvp | dev | prod` plus a `STATUS_TRANSITIONS` dict gating mutations (forward-only by default, `super_admin` bypass for corrections). Trade-off: cannot model exotic flows (pivot, archive) without a migration; acceptable for MVP.
- **One audit row per status change in a dedicated `startup_status_changes` table.** Powers the timeline view directly without scanning `audit_log`. Trade-off: small duplication with `AuditLog` (we still write there for compliance), but the dedicated table is ergonomic and fast to render.
- **Files: reuse the primary MinIO bucket (`settings.MINIO_BUCKET`) under key prefix `startups/<id>/<file_id>/<name>`.** Same 25 MiB cap as `TaskFile`, but MIME whitelist enforced at the API edge: `ppt/pptx, pdf, doc/docx, image/*`. Trade-off: max-size is shared with tasks; if startup decks exceed 25 MiB we bump the constant globally.
- **Team members reference `users.id` (FK), not free text.** A startup member is a User row + a `role_label` (free string like "CTO", "Designer") + optional `bio`. Trade-off: external founders not in the system cannot be listed yet; a `guest_member` flag could be added later but is out of MVP scope.
- **Links: plain rows in `startup_links` with `(url, label)`.** Trade-off: no URL validation beyond `pydantic.HttpUrl`; broken links are the user's problem.
- **Permissions: super_admin + rahbar can do anything; bolim_boshlighi can manage any startup (flat global list, no department scoping); creator can edit/delete their own startup; everyone else is read-only.** Decided 2026-05-12: `department_id` column dropped from `startups` table — startups are institution-wide, not department-scoped.
- **Sidebar: add one new nav item `/startups` in `frontend/src/app/(app)/layout.tsx`, visible to all roles (read access is universal).** Trade-off: keeps the sidebar 9 items wide; if we add a 10th the menu starts to feel dense and we'll need to group.

## 2. Data model

New tables, all under the `startups` domain.

```mermaid
erDiagram
  startups ||--o{ startup_links : has
  startups ||--o{ startup_files : has
  startups ||--o{ startup_members : has
  startups ||--o{ startup_status_changes : has
  users ||--o{ startup_members : member_of
  users ||--o{ startup_status_changes : actor
  departments ||--o{ startups : owns
```

### `startups`
| col | type | notes |
|---|---|---|
| `id` | uuid PK | |
| `title` | varchar(255) | required, search index |
| `idea` | text | required, search index |
| `status` | enum(`idea`,`mvp`,`dev`,`prod`) | default `idea`, indexed |
| `department_id` | uuid FK → departments | nullable, indexed |
| `created_by` | uuid FK → users | non-null |
| `created_at`, `updated_at` | timestamptz | |
| `deleted_at` | timestamptz | soft delete, indexed |

### `startup_links`
`id, startup_id (FK CASCADE), url (text), label (varchar 255 nullable), created_at`.

### `startup_files`
`id, startup_id (FK CASCADE), uploaded_by (FK users), minio_key, filename, size_bytes, content_type, created_at`.

### `startup_members`
`id, startup_id (FK CASCADE), user_id (FK users), role_label (varchar 100), bio (text nullable), created_at`.
Unique constraint on `(startup_id, user_id)`.

### `startup_status_changes`
`id, startup_id (FK CASCADE), from_status, to_status, changed_by (FK users), note (text nullable), created_at`.
Ordered by `created_at` to render the timeline.

## 3. Backend domain layout

```
backend/app/domains/startups/
├── __init__.py
├── models.py        # 5 ORM classes + StartupStatus enum + STATUS_TRANSITIONS
├── schemas.py       # StartupCreate/Update/Out, StartupListItem, StartupFileOut, ...
├── service.py       # status-transition helper, permission checks, member upsert
└── api.py           # router @ /v1/startups
```

Endpoints:

- `POST   /v1/startups` — create. Body: title, idea, department_id?, initial members?, links?.
- `GET    /v1/startups` — list, paginated. Query: `status`, `q` (title/idea ILIKE), `department_id`, `limit`, `offset`. Returns the list-view shape (truncated idea, link/file counts, member previews).
- `GET    /v1/startups/{id}` — detail with full link/file/member/timeline arrays.
- `PATCH  /v1/startups/{id}` — edit title/idea/department.
- `DELETE /v1/startups/{id}` — soft delete (set `deleted_at`).
- `POST   /v1/startups/{id}/status` — transition status (validates `STATUS_TRANSITIONS`, writes `startup_status_changes` + `audit_log`).
- `POST   /v1/startups/{id}/links`, `DELETE /v1/startups/{id}/links/{link_id}`.
- `POST   /v1/startups/{id}/files` (multipart, MIME whitelist), `GET .../files/{file_id}` (presigned URL), `DELETE .../files/{file_id}`.
- `POST   /v1/startups/{id}/members`, `PATCH .../members/{member_id}` (role/bio), `DELETE .../members/{member_id}`.

Register router in `backend/app/main.py` next to the other `api_router.include_router(...)` lines.

## 4. Frontend layout

```
frontend/src/app/(app)/startups/
├── page.tsx                  # list view (paginated, filter chips, search box)
├── [id]/page.tsx             # detail view
└── _components/              # StartupCard, StatusBadge, AvatarStack, TimelineRail, FileList, LinkList, EditDialog
```

Shared API client: extend `shared/src/api/index.ts` with `createStartupsApi(api)` exposing `list`, `get`, `create`, `update`, `delete`, `setStatus`, `addLink`, `removeLink`, `uploadFile`, `downloadFile`, `removeFile`, `addMember`, `updateMember`, `removeMember`. Export `startupsApi` for the web client.

Sidebar: append `{ href: "/startups", label: "Startaplar", icon: "🚀", roles: null }` to `NAV` in `frontend/src/app/(app)/layout.tsx`.

## 5. Phased delivery

> [!success] MVP is the end of Phase 1.
> All features from the spec work end-to-end, even if polish (e.g. mobile parity, advanced filters) lands in Phase 2.

### Phase 1 — MVP (end-to-end demo-able)

Hard dependencies are marked. Each issue is sized to fit one bd-runner session.

1. **DB schema + migration** — 5 tables, enums, indexes. (`P1`)
2. **ORM models + status state machine** — depends on (1). (`P1`)
3. **Pydantic schemas** — depends on (2). (`P2`)
4. **Service layer** — permission helpers, transition validator, member upsert. Depends on (2). (`P2`)
5. **CRUD endpoints (list/get/create/update/delete)** — depends on (3), (4). (`P1`)
6. **Status transition endpoint + timeline write** — depends on (5). (`P1`)
7. **Links endpoints** — depends on (5). (`P2`)
8. **Files endpoints (MinIO + MIME whitelist + presigned GET)** — depends on (5). (`P1`)
9. **Members endpoints** — depends on (5). (`P2`)
10. **Register router in `app/main.py`** — depends on (5). (`P1`)
11. **Shared API client** — `createStartupsApi`. Depends on (10). (`P1`)
12. **Sidebar entry + route group skeleton** — depends on (11). (`P1`)
13. **List view (filter+search+pagination, link/file/avatar chips)** — depends on (12). (`P1`)
14. **Detail view (description, links, files, members, timeline)** — depends on (12). (`P1`)
15. **Edit dialog + delete confirm** — depends on (13), (14). (`P2`)
16. **Status transition UI (modal w/ note)** — depends on (14). (`P2`)
17. **File upload UI (drag-drop + MIME guard + size limit)** — depends on (14). (`P2`)
18. **Member add/edit UI (user picker + role/bio)** — depends on (14). (`P2`)
19. **Permissions enforcement on UI (hide edit/delete for unauthorized roles)** — depends on (15)–(18). (`P2`)
20. **E2E smoke: create → add team → upload deck → advance status → delete** — depends on all of Phase 1. (`P1`)

### Phase 2 — polish (post-MVP)

- Search ranking (Postgres `pg_trgm` / `to_tsvector`).
- Saved filters / favorite startups.
- Mobile parity in `platform/` (Kotlin).
- Export startup roster (CSV / PDF).
- Inline link validation + open-graph preview.

## 6. Risks & gotchas

> [!warning]
> - **MinIO MIME-sniffing is client-trusted.** The whitelist is enforced from `UploadFile.content_type` which the browser sets. For real defense we'd need server-side sniffing (`python-magic`). Out of MVP scope but file an issue if compliance demands it.
> - **Soft delete + uniqueness.** `startup_members(startup_id, user_id)` is unique — if we ever re-add a removed member we need either hard delete on member rows or a `deleted_at IS NULL` partial index.
> - **Status backwards-transition.** Current state machine is forward-only. `super_admin` can bypass for corrections; everyone else gets a 409.

## 7. Definition of done (MVP)

- `bd ready` returns nothing under the `startups` epic.
- A `super_admin` can create a startup, add 3 links, upload a `.pdf` deck, add 2 team members, advance `idea → mvp → dev`, and see the timeline.
- A `xodim` who is a team member can view + upload, but cannot delete.
- A `kuzatuvchi` can view the list and detail, but every mutation returns 403.
- Filter by status and search by title both work and are reflected in the URL query string.

## Related notes
- [[Startup Module — Status]] — as-built delta: what changed from this plan during implementation
- [[RBAC — Dynamic Permissions Plan]] — permission system the module plugs into
- [[Audio System — Plan]] — pattern reference for domain layout
- [[Audio System — Docker Services]] — MinIO bucket already provisioned
