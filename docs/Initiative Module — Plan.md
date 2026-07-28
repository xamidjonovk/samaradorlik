---
title: Initiative Module — Plan
tags: [plan, initiative, backend, frontend, mobile, rbac, minio]
date: 2026-06-30
status: planned
---

# Initiative Module — Plan

> [!note] Purpose
> Any user can start an **initiative**, attach files, and pass it up the chain. Creator's **department head** approves/rejects. Once approved, the dept head can **share it read-only** with other departments or the org head. Each user's profile shows an **initiative KPI**.

Mirrors the [[Startup Module — Plan]] domain almost 1:1 — startups is the closest existing analog (user-initiated entity, files in MINIO, status machine, RBAC gating). Reuse its shape everywhere.

## Decisions (locked)

| Question | Decision |
|---|---|
| What does "share" produce for recipient? | **Read-only visibility** — recipients view in a "Shared with me" list; no per-recipient re-approval. One canonical status. |
| Who can approve / reject? | **Creator's department head only.** `new → approved/rejected` is a dept-head action. |
| Profile KPI scope | **Counts + approval rate + trend** — total/draft/new/approved/rejected, approval rate = approved ÷ (approved+rejected), plus a time trend. |
| Dept-head resolution | **Role + department match** — approver = user with role `bolim_boshlighi` whose `department_id == initiative.department_id` (or `initiative:approve` / `super_admin`). |

## Status machine

```mermaid
stateDiagram-v2
    [*] --> draft: creator creates
    draft --> new: creator submits to dept head
    new --> approved: dept head accepts
    new --> rejected: dept head rejects
    approved --> [*]
    rejected --> draft: creator may revise & resubmit
```

- `draft` → `new`: **creator only** (own initiative).
- `new` → `approved` | `rejected`: **dept head of creator's department only** (`bolim_boshlighi` whose department == initiative.department_id), or holder of `initiative:approve` perm.
- `rejected` → `draft`: creator may re-open to revise.
- Forward-only otherwise; `super_admin` bypass in service layer (matches startups `validate_transition`).

## Sharing (read-only)

After `approved`, the approving dept head may grant read visibility:
- to one or more **other departments**, and/or
- to the **org head** (`rahbar`).

Modeled as `initiative_shares` rows `(initiative_id, target_department_id | target_user_id, shared_by, shared_at)`. Recipients see the initiative in a **"Men bilan ulashilgan"** (Shared with me) list. No status mutation rights for recipients.

## Files (MINIO)

Stored via `app.shared.storage` (primary bucket) — same client as startups.

> [!warning] Per-type size limits differ from the shared 25 MiB default
> Spec requires **PDF ≤ 100 MB, Images ≤ 20 MB, Video ≤ 500 MB**. The shared `MAX_UPLOAD_BYTES` is 25 MiB — **do not reuse it**. Add a per-MIME limit map in the initiative domain and validate against it. Confirm MINIO/nginx `client_max_body_size` and any proxy timeout tolerate 500 MB before shipping video.

```python
INITIATIVE_FILE_LIMITS = {
    "pdf":   100 * 1024 * 1024,
    "image":  20 * 1024 * 1024,
    "video": 500 * 1024 * 1024,
}
```

Key layout: `initiatives/{initiative_id}/{file_id}-{safe_name}`. Download via `presigned_get_url`.

## Permissions (dynamic RBAC)

Default: **all users** can access the panel + create. Admin can restrict via the permission panel (matches `org_tree:view` / `region:view` precedent).

New catalog keys (seed migration, `c3d4e5f6a7b8`-style):

| Key | Meaning | Default grant |
|---|---|---|
| `initiative:view` | See panel + own/shared initiatives | **all roles** (default-allow) |
| `initiative:create` | Create + submit own | **all roles** |
| `initiative:approve` | Approve/reject (dept-head action) | `bolim_boshlighi`, `rahbar`, `super_admin` |
| `initiative:share` | Share approved initiative read-only | `bolim_boshlighi`, `rahbar`, `super_admin` |
| `initiative:manage_files` | Upload/delete files on own draft | **all roles** |

Endpoint gating uses the startups `_require_perm(user, key, db)` helper. Sidebar/tab visibility gates on `initiative:view`.

---

## Backend — `backend/app/domains/initiative/`

Files: `models.py`, `schemas.py`, `service.py`, `api.py`, `__init__.py`. Register router in `backend/app/main.py` (`api_router.include_router(initiative.router)`).

### Models (`models.py`)
- `Initiative`: UUID PK, `title`, `body`, `status` (`SAEnum(InitiativeStatus, ...)`), `creator_user_id` FK, `department_id` FK (creator's dept, snapshotted), timestamps, `deleted_at` soft-delete.
- `InitiativeFile`: `(id, initiative_id FK, filename, minio_key, size_bytes, content_type, uploaded_by, created_at)`.
- `InitiativeShare`: `(id, initiative_id FK, target_department_id?, target_user_id?, shared_by, shared_at)`.
- `InitiativeStatusChange`: `(id, initiative_id, from_status, to_status, actor_user_id, reason?, created_at)` — for audit + KPI trend.
- `InitiativeStatus` enum: `draft, new, approved, rejected`.

### Schemas (`schemas.py`)
Create / Update / Out (detail) / ListItem + ListResponse, per startups split. `model_config = {"from_attributes": True}`. List item carries `creator`, `department`, `status`, `file_count`, truncated body.

### Service (`service.py`)
- `validate_transition(from, to, user, initiative)` — enforces actor rules above; `super_admin` bypass.
- `record_status_change(...)` — writes `InitiativeStatusChange` + `AuditLog`, updates status atomically.
- `user_kpi(user_id, db)` — counts by status, approval rate, monthly trend (group by `created_at` month).

### API (`api.py`) — `router = APIRouter(prefix="/initiative", tags=["initiative"])`
- `POST /` — create (draft). gate `initiative:create`.
- `GET /` — list mine + shared-with-me, paginated `limit`/`offset`, filter `status`. gate `initiative:view`.
- `GET /{id}` — detail (creator, shared recipients, dept head; else 403).
- `PATCH /{id}` — edit own draft. gate `initiative:create` + ownership.
- `DELETE /{id}` — soft-delete own draft.
- `POST /{id}/submit` — `draft→new` (creator).
- `POST /{id}/decide` — `new→approved|rejected` (dept head). gate `initiative:approve`. body: `{decision, reason?}`.
- `POST /{id}/share` — share approved read-only. gate `initiative:share`. body: `{department_ids?, user_ids?}`.
- `POST /{id}/files` — multipart upload, validate per-MIME limit. gate `initiative:manage_files`.
- `GET /{id}/files/{fid}` — presigned download (creator/shared/dept-head).
- `DELETE /{id}/files/{fid}` — delete own draft file.
- `GET /kpi/{user_id}` — KPI block for profile.

### Migrations
1. `*_add_initiative_module_tables.py` — 4 tables + `initiativestatus` enum (idempotent DO-block).
2. `*_seed_initiative_permissions.py` — insert catalog keys + default role grants.

---

## Frontend — `frontend/src/app/(app)/initiatives/`

Clone `startups/` structure. Add `initiativesApi` to `shared/src/api`.

- `page.tsx` — list: status badges, pagination (`limit`/`offset`, `placeholderData: prev`), filter bar, "Yangi tashabbus" button gated on `useHasPermission("initiative:create")`. Tabs: **Mening tashabbuslarim** / **Men bilan ulashilgan**.
- `[id]/page.tsx` — detail: body, files, status, share panel (dept head, when approved), decide buttons (dept head, when `new`).
- `_components/`:
  - `StatusBadge.tsx` — `draft`→gray, `new`→blue, `approved`→emerald, `rejected`→red.
  - `InitiativeFormDialog.tsx` — react-hook-form + zod.
  - `FileUploadZone.tsx` — clone startups dropzone; **per-type accept + size limits** (PDF 100MB / image 20MB / video 500MB), progress bar.
  - `DecideDialog.tsx` — approve/reject + reason.
  - `SharePanel.tsx` — multi-select departments + org head toggle.
- **Sidebar:** add `{ href: "/initiatives", label: "Tashabbuslar", icon: "lightbulb", permissionKey: "initiative:view" }` to `NAV` in `app/(app)/layout.tsx`.
- **Profile KPI widget:** counts + approval-rate + trend, fed by `GET /initiative/kpi/{user_id}`.

## Mobile — `platform/feature/initiative/`

3-layer `domain`/`ui`; repo in `core/data`. Hilt.

- `core/network/api/InitiativeApi.kt` — Retrofit: paginated `list(page, page_size, scope, status)`, `create`, `submit`, `decide`, `share`, `@Multipart uploadFile`, `@Streaming` download.
- `core/data/repository/InitiativeRepository.kt` — `@Singleton`, multipart upload from `ContentResolver` bytes, stream download → cacheDir + FileProvider.
- `core/common/permission/Permissions.kt` — add `INITIATIVE_VIEW = "initiative:view"` etc. + `Set<String>.canViewInitiative()`.
- `domain/InitiativeStatus.kt` enum + `InitiativeTransitionsUseCase.kt`.
- `ui/list`, `ui/detail`, `ui/create` — ViewModels `@HiltViewModel`, status pills via `flagChipColors`-style helper.
- **Nav:** `@Serializable data object Initiative : Route` in `Routes.kt`; `composable<Route.Initiative>` in `HokimiyatNavHost` with inline `permissions.canViewInitiative()` guard; add `Tab` entry in `FloatingTabBar` with `requiredPermission = Permissions.INITIATIVE_VIEW`.
- File picker via `rememberLauncherForActivityResult(GetMultipleContents())`; enforce per-type size client-side too.

## Test / Audit

- Backend: pytest for status-machine guards (creator-only submit, dept-head-only decide, share read-only enforcement), per-MIME size limits (413), permission gating (403).
- Frontend: `frontend-developer` build; `ui-ux-tester` runs list/create/approve/share flows.
- Mobile: `mobile-developer` build; verify nav gating + multipart upload + streamed download.
- Cross-layer: `debugger` for 500MB video path (nginx `client_max_body_size`, proxy timeouts, MINIO multipart).

## Open risks

> [!note] Audit completed 2026-06-30 (samaradorlik-pcf)

### nginx body size / timeout — FIXED
nginx `client_max_body_size` on the generic `/api/` block was `30M` and `proxy_read_timeout` was `60s`. Both would truncate a 500 MB video upload before it reached the app. **Fixed** by adding a dedicated `/api/v1/initiative/` location block before the generic one with `client_max_body_size 512M` and `proxy_read_timeout 5400s`.

### FastAPI + MINIO in-memory buffering — P1 OPEN (samaradorlik-r4e)
`POST /{id}/files` does `data = await file.read()` then `put_object(key, data, ...)` — both hold the full file in RAM. A 500 MB video causes a ~500 MB heap spike per concurrent upload. `put_object()` in `app/shared/storage/minio_client.py` wraps bytes in `io.BytesIO(data)` with no streaming. Fix tracked in **samaradorlik-r4e** (P1).

### Mobile OOM + pagination mismatch — P1 OPEN (samaradorlik-z52)
Two bugs in platform layer tracked in **samaradorlik-z52** (P1):
1. `InitiativeRepository.resolveFile()` calls `it.readBytes()` — loads entire file into a `ByteArray`. OOM risk on 500 MB video. Fix: streaming `RequestBody` from `ContentResolver.openInputStream()`.
2. `InitiativeApi.kt` sends `page` + `page_size` query params but backend `GET /initiative/` accepts `limit` + `offset`. Pagination is silently broken on mobile.

### Frontend FileUploadZone accept mismatch — FIXED (samaradorlik-gsl)

> [!success] Closed 2026-07-28
> `FileUploadZone.tsx` accept string included `.doc/.docx/.ppt/.pptx` but
> `_mime_category()` only allows `application/pdf`, `image/*`, `video/*`.
> Office docs got a client-side pass and a server-side 415. Fixed by removing
> office-doc extensions from the `accept` string, the `isAllowed()` guard, the
> error message, and the dropzone hint — client now matches the backend
> allowlist exactly. See [[P2 Batch — 2026-07-28]] for the verified diff.

### Dept-head identity resolution — OK
`service._is_dept_head_of(user, initiative)` checks `user.role == Role.BOLIM_BOSHLIGHI and user.department_id == initiative.department_id`. The `department_id` is snapshotted on the `Initiative` row at creation time. No org-tree query needed — department membership is on the `User` model.

### i18n — ACCEPTED
Frontend strings hardcoded in Uzbek (latin). Status/label constants are centralized in `StatusBadge.tsx` and `InitiativeLabels.kt`. No i18n lib planned; keep constants centralized for later extraction.

### e2e wiring audit — OK
- **Frontend `initiativesApi`** endpoints match backend routes and verbs (list GET `/initiative/`, create POST `/initiative/`, submit/decide/share/files — all correct).
- **Mobile `InitiativeApi`** endpoints match backend routes and verbs (same set). _Exception: pagination params mismatch tracked in samaradorlik-z52._
- **Permission keys** consistent across backend (`initiative:view/create/approve/share/manage_files`), frontend (`useHasPermission` calls), and mobile (`Permissions.INITIATIVE_*` constants).
- **Status enum values** (`draft/new/approved/rejected`) consistent across backend `InitiativeStatus`, frontend `InitiativeStatus` type, and mobile `InitiativeStatus` enum / wire strings.

## Related

- [[Startup Module — Plan]] — closest analog; initiative mirrors its shape
- [[P2 Batch — 2026-07-28]] — samaradorlik-gsl upload accept-mismatch fix
