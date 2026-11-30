---
title: Dashboard — Voice Task Button
tags: [frontend, backend, dashboard, tasks, voice, gemini]
date: 2026-07-30
status: done
---

# Dashboard — Voice Task Button

A microphone button on the **dashboard** header (next to "Boshqaruv paneli")
lets a user speak a task instead of typing it. It transcribes + extracts
draft fields, then opens the **existing** manual "create task" form
pre-filled for review — it never creates a `Task` row itself and never
picks an assignee. See [[Audio System — Plan]] for the related (but
separate) Virtual Office meeting-recorder pipeline this reuses STT from.

> [!note] Not the Virtual Office pipeline
> Virtual Office (`backend/app/domains/virtual_office/`) transcribes a
> recording and auto-creates + auto-assigns *multiple* tasks with no human
> review step. This feature is deliberately different: one task, no
> auto-assignment, always routed through the normal `CreateTaskForm` so the
> user reviews/edits and picks assignee(s) before anything is created.

## Pieces

- **`backend/app/domains/virtual_office/gemini.py`** — added
  `extract_single_task(transcript)` (+ `_SINGLE_TASK_SCHEMA`,
  `_build_single_task_prompt`) alongside the existing multi-task
  `summarize_and_assign()`. Reuses the same Gemini client/retry/model-fallback
  machinery and `transcribe()` (STT) — no new Gemini client code.
- **`backend/app/domains/tasks/api.py`** — `POST /v1/tasks/voice-draft`
  (multipart `file`), gated by `Permission.TASK_CREATE` (the same permission
  that gates manual task creation — no new permission, no migration).
  Synchronous: transcribes → extracts → returns
  `{transcript, title, description, priority, deadline}`. No DB write, no
  MinIO upload — the audio itself is never persisted.
- **`frontend/src/components/tasks/VoiceTaskButton.tsx`** — mic button
  (`useHasPermission("task:create")` gated), a 3-state dialog
  (recording/processing/error) built on the existing `RecorderService`
  (`frontend/src/vo/lib/recorder.ts`, already used by Virtual Office), then
  opens `CreateTaskForm` with the extracted fields as `initialValues`.
- **`frontend/src/components/tasks/CreateTaskForm.tsx`** — gained an optional
  `initialValues?: Partial<CreateTaskInput>` prop, spread into the form's
  `defaultValues`. No other behavior change.
- **`shared/src/api/index.ts`** / **`shared/src/types/index.ts`** —
  `tasksApi.voiceDraft(blob)` + `VoiceTaskDraft` type.

## Gotchas

> [!warning] Deadline is a bare date, not a datetime
> Gemini's `due_date` is `YYYY-MM-DD` only (see `_date_rule()` in
> `gemini.py` — same relative-date-to-ISO conversion as Virtual Office).
> `VoiceTaskButton`'s `normaliseBareDate()` appends `T18:00` before handing
> it to `CreateTaskForm`, since the form's deadline input is a plain
> `datetime-local` bound directly to local wall-clock string — there's no
> timezone conversion to do, just filling in a default time.

> [!note] Assignee is never inferred
> Unlike Virtual Office, this endpoint does not see office members and does
> not guess an assignee — `assignee_ids` is a required field on
> `CreateTaskForm` and the user always fills it in manually. This was a
> deliberate scope decision (voice-driven assignee matching is error-prone
> and the form already requires confirmation).

> [!warning] Pre-existing, unrelated bug found during verification
> `GET /openapi.json` 500s (`AssertionError: A response class is needed to
> generate OpenAPI`) on `master`, confirmed via `git stash` before this
> feature's code existed — some other route has a bad `response_class`.
> Not caused by this change; not fixed here.

## Verification

No local dev bind-mount was live in the running `hokimiyat_api` /
`hokimiyat_frontend` containers (baked production-style images), so
verification used throwaway `docker run`/`docker build` against the actual
edited source instead of the long-running containers:
- Backend: fresh container with the real bind mount showed the route
  registers at `POST /v1/tasks/voice-draft`, and an unauthenticated request
  returns `401` (permission dependency wired correctly).
- Frontend: `docker build --target builder` (the same stage the deploy
  build uses) ran a full `next build` against current source — compiled and
  type-checked clean, `/dashboard` route bundle includes the new button.
