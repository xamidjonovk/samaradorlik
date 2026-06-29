---
title: Virtual Office — Merge (kotibiyat_uz → core)
tags: [virtual-office, voice-agent, rbac, merge, kotibiyat]
date: 2026-06-26
status: implemented
---

# Virtual Office — Merge

Merged the standalone `kotibiyat_uz` voice-agent "virtual office" into the core
project (backend domain + Next.js frontend + Kotlin mobile), reusing the
system's users, departments, RBAC, Gemini STT, MinIO and task engine.

> [!success] Outcome
> Voice/chat/PDF → Gemini → **real core Tasks** assigned to **system users**,
> delivered to their normal inbox + notification. Office membership is **dynamic**
> from `users.level` + the department tree (no more static deputies JSON).

## Key decisions

- **Tasks**: voice/chat/document produce real `tasks` rows (assignee = system
  user) + `task.assigned` notification. No separate task board (kotibiyat's
  Kanban/letters were dropped as redundant with the core task system).
- **Membership rule** (level + department tree):
  - Raxbar (`RAHBAR`/`SUPER_ADMIN` or `level<=1`) office → all active `level==2` users.
  - Bo'lim boshlig'i (`level==2`) office → users in the department(s) they head
    (`departments.head_id == me`) or share, with `level > 2`. New department
    members appear automatically (live query, not cached).
    - **Updated** (2026-06-29): now spans the full sub-department **subtree**,
      bounded by a configurable per-dept depth — see [[Virtual Office — Subtree Depth]].
  - Read-only department structure (head + members name/role/level + sub-depts)
    opens when Raxbar clicks a department head.
- **STT/storage**: reuse core's Gemini (`GEMINI_API_KEY`, `GEMINI_STT_MODEL`)
  for transcription and MinIO (`MINIO_BUCKET`) for source files — **not** the
  old Google Cloud Speech + GCS.
- **UI fidelity**: kotibiyat's Three.js 3D office + Telegram-style Agentogram
  ported verbatim into the frontend.
- **Mobile**: limited to mic task-creation flow + telegram-style agentogram.

## Backend — `app/domains/virtual_office/`

- `models.py` — `vo_sessions` (creator, source_type, source_key, transcript,
  summary, status, `messages` JSONB agentogram, `created_task_ids` JSONB).
- `membership.py` — `get_office`, `assignable_members`, `get_department_structure`.
- `gemini.py` — `transcribe` (inline audio), `summarize_and_assign`,
  `summarize_document_and_assign`, `extract_pdf_text` (pypdf). Sync genai calls
  run in a thread pool.
- `service.py` — `process_assignment`: maps Gemini output → real `Task` +
  `TaskAssignee` (mirrors `audio.api.approve_candidate`) + notifications.
- `api.py` — router `prefix="/virtual-office"` → `/v1/virtual-office/*`:
  `GET /me`, `GET /department/{id}`, `POST /sessions/{chat,audio,document}`,
  `GET /sessions`, `GET /sessions/{id}`.
- Registered in [[app/main.py]]; models imported in `alembic/env.py`.

### Permissions

`virtual_office:view` (sidebar + read) and `virtual_office:manage` (create via
agent). Granted to `rahbar`, `bolim_boshlighi`, `super_admin` in
[[app/shared/core/rbac.py]] `ROLE_PERMISSIONS` and seeded into the catalog +
`role_permissions` by migration `s2a000voffice02`.

### Migrations

- `s1a000voffice01_virtual_office_tables` (revises `r5a000region05`) — vo_sessions.
- `s2a000voffice02_seed_virtual_office_permission` — seeds the two permission keys.
  > [!warning] `permissions`/`role_permissions` have no server default on
  > `created_at`/`granted_at` → raw INSERTs set `NOW()` explicitly.

### New deps

`pypdf`, `python-docx` in `backend/requirements.txt`.

## Frontend — Next.js

- Ported tree copied to `frontend/src/vo/` under tsconfig alias `@vo/*`; the
  3D/agentogram/recorder/results components are verbatim. Data layer rewritten:
  `src/vo/lib/api.ts` now wraps core `apiFetch` against `/api/v1/virtual-office/*`.
- Entry: `src/app/(app)/virtual-office/[page,history]/` → client
  `src/components/virtual-office/VirtualOfficeClient.tsx` (gated by
  `useHasPermission("virtual_office:view")`).
- Sidebar `NavGroup` "Virtual ofis" (icon `groups`) added in
  `src/app/(app)/layout.tsx`, gated by `virtual_office:view`.
- New deps: `three`, `@react-three/fiber@9`, `@react-three/drei@10`,
  `framer-motion`, `@types/three`.
  > [!note] React 19 removed the global `JSX` namespace; `src/vo/three-jsx.d.ts`
  > re-exports `React.JSX` + R3F `ThreeElements`, and the verbatim
  > `OfficeCanvas3D.tsx` carries `// @ts-nocheck`. `pnpm type-check` → 0 errors.

## Mobile — Kotlin/Compose

New `feature/virtual-office` module: mic recording (`MediaRecorder` → m4a) +
multipart upload to `virtual-office/sessions/audio`, chat to `.../sessions/chat`,
telegram-style agentogram screen. `VirtualOfficeApi` in `core:network`,
`VirtualOfficeRepository` in `core:data`, nav tab (icon Mic) in `FloatingTabBar`,
`RECORD_AUDIO` permission. Backend `/v1` is already in the Retrofit base URL.

## Deploy

```bash
docker compose exec api alembic upgrade head      # or db-init runs it on up
docker compose exec next-app pnpm install         # three/r3f/framer-motion
docker compose restart api next-app
```

Open via sidebar → **Virtual ofis** (visible to rahbar / bo'lim boshlig'i /
super_admin, or anyone granted `virtual_office:view`).
