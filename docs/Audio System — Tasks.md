---
title: Audio System — Tasks
tags:
  - audio
  - tasks
  - roadmap
aliases:
  - Audio Tasks
date: 2026-05-07
status: in-progress
---

# Audio System — BD Tasks

All 27 beads issues across 4 phases. See [[Audio System — Plan]] for architecture context.

---

## Phase 1 — Browser MVP

> [!success] Outcome after Phase 1
> Record meeting in browser → real-time transcript → AI auto-creates tasks and reports in the system. Zero data loss on network drops. No install required.

**Estimated duration:** ~4 weeks

| BD ID | Task | Notes |
|---|---|---|
| `projects-xnu9` | Audio DB models + Alembic migration | AudioSession, AudioChunk, AudioTranscript tables |
| `projects-t3u6` | Kafka topics config | 6 new topics for audio pipeline |
| `projects-ctk0` | FastAPI audio domain — session + chunk ingest API | ACK only after Kafka commit |
| `projects-ednt` | MinIO audio chunk storage | Reuses existing MinIO config |
| `projects-i33a` | STT Celery worker — faster-whisper | Self-hosted, free |
| `projects-xfla` | AI analysis Celery worker | Claude/OpenAI → structured JSON |
| `projects-s1pj` | Task agent worker — AI commands to task system | Calls existing task service |
| `projects-27aq` | Browser audio recorder component | getDisplayMedia + getUserMedia merged |
| `projects-im32` | IndexedDB chunk queue — persistent local storage | Survives tab close / browser crash |
| `projects-ht61` | Service Worker background uploader + ACK protocol | Exponential backoff, ordering |
| `projects-u0qb` | Live transcript UI — real-time WebSocket display | Streaming captions + task preview |

> [!note] Dependency order
> `xnu9` + `t3u6` first → then `ctk0` + `ednt` → then `i33a` + `xfla` + `s1pj` → then `27aq` + `im32` + `ht61` + `u0qb`

---

## Phase 2 — Human Review + Desktop

> [!success] Outcome after Phase 2
> No screen-share required (full OS audio via Tauri). Record with window minimized. AI suggests tasks — human approves before anything is created. Playback recordings with synced transcript.

**Estimated duration:** ~3 weeks

| BD ID | Task | Status | Notes |
|---|---|---|---|
| `projects-bhvq` | Human review UI — approve AI tasks before save | ✓ shipped | Flag-gated via `AI_TASK_REVIEW_MODE`. See [[Audio System — Human Review Gate]] |
| `projects-asmk` | Audio playback with transcript sync | ✓ shipped | `/meetings/[id]` page; word-level click-to-seek. See [[Audio System — Phase 2 Status]] |
| `projects-8lo4` | Background recording — capture when window minimized | ✓ shipped | Tray + close-to-hide; Chromium does not throttle minimized windows |
| `projects-plii` | Tauri desktop app — wrap Next.js for native audio | ✓ shipped | No frontend rewrite, Rust shell. See [[Audio System — Phase 2 Tauri]] |
| `projects-t8ve` | SQLite local queue inside Tauri | ✓ shipped | Survives OS restart. See [[Audio System — Phase 2 SQLite Queue]] |

---

## Phase 3 — Smart AI

> [!success] Outcome after Phase 3
> Tasks assigned to exact people named in conversation. Know who spoke how much. Urgent moments flagged. Meeting productivity analytics for management.

**Estimated duration:** ~3–4 weeks

| BD ID           | Task                                           | Notes                                 |
| --------------- | ---------------------------------------------- | ------------------------------------- |
| `projects-jg04` | Speaker diarization — identify who is speaking | ✅ CLOSED — Gemini already returns `speaker_id` + timestamps per utterance; pipeline stores them. No pyannote needed. |
| `projects-c299` | Speaker → user mapping                         | ✅ SHIPPED — `PATCH /audio/sessions/{id}/speakers` endpoint; `SpeakerMapModal` on review page; `AssigneeAutocomplete` per speaker. |
| `projects-fweh` | Speaker-specific task assignment               | ✅ SHIPPED — `assignee_name` from LLM now resolved via pg_trgm similarity (threshold 0.45, delta 0.05) in both auto-create and review paths. See [[Audio System — Phase 3 Status]]. |
| `projects-q8ro` | Sentiment + urgency detection                  | ✅ SHIPPED — `flags` JSONB + `action_density` Float added to `audio_transcripts` (migration `h2i3j4k5l6m7`). Returned on `GET /sessions/{id}/utterances`. See [[Audio System — Phase 3 Status]]. |
| `projects-dcea` | Meeting analytics dashboard                    | Talk-time, task rate, action density  |

---

## Phase 4 — Enterprise Orchestration

> [!success] Outcome after Phase 4
> Mobile recording on Android. Org-wide live monitor for admins. AI decisions fully auditable (required for gov compliance). 5x faster parallel AI processing. Temporal for durable workflow state.

**Estimated duration:** ~4–6 weeks

| BD ID | Task | Notes |
|---|---|---|
| `projects-n01j` | Temporal.io workflow engine | ✅ SHIPPED — `PipelineRun` table + checkpoint helpers in `pipeline_run.py`. `finalize_session()` now resumes from last completed step on Kafka redeliver. `GET /audio/sessions/{id}/pipeline-status` endpoint for visibility. No Temporal server required. See [[Audio System — Phase 4 Status]]. |
| `projects-6ohe` | Parallel multi-agent processing pipeline | 5x faster, all agents concurrent |
| `projects-fdl1` | Mobile recording — Android audio + chunk pipeline | Room DB queue, WorkManager |
| `projects-qw31` | Org-wide real-time recording monitor | Admin sees all active meetings live |
| `projects-asi3` | Recurring meeting templates | Context-aware AI per meeting type |
| `projects-f8gr` | AI decision audit trail | Full traceable chain — gov compliance |

---

## Summary

| Phase | Tasks | Duration | Key Unlock |
|---|---|---|---|
| 1 — Browser MVP | 11 | ~4 weeks | Auto task creation from meetings |
| 2 — Human Review + Desktop | 5 | ~3 weeks | Human approval, background recording |
| 3 — Smart AI | 5 | ~3–4 weeks | Speaker-aware, person-specific tasks |
| 4 — Enterprise | 6 | ~4–6 weeks | Mobile, audit trail, parallel agents |
| **Total** | **27** | **~14–17 weeks** | |
