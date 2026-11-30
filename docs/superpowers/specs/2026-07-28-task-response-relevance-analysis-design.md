---
title: Task Response Relevance Analysis — Design
tags: [feature, ai, gemini, tasks, spec]
date: 2026-07-28
status: approved
---

# Task Response Relevance Analysis — Design

> [!success] Approved
> Gemini scores a submitted TaskResponse against task context. Async, multimodal
> (reads attached files), non-blocking. Low score → warn executor to resubmit.

## Goal

When an executor submits a `TaskResponse` (moving IN_PROGRESS → IN_REVIEW),
Gemini scores how well the response matches the task's context. A low score
flags an "irrelevant response", notifies the executor to add detail and
resubmit, and shows the reviewer a score badge + reasoning.

## Trigger & latency

- Runs **on response submit** (IN_REVIEW) so it informs the human reviewer.
- Multimodal file reading is slow → **async Celery worker**. Submit succeeds
  immediately; verdict arrives via notification. Not a submit-time gate.

## Flow

```mermaid
sequenceDiagram
    actor E as Executor
    participant API as Backend API
    participant Q as Celery
    participant W as analyze_response worker
    participant G as Gemini
    participant N as Notifications

    E->>API: submit TaskResponse (IN_PROGRESS → IN_REVIEW)
    API->>API: save response, move task (non-blocking)
    API->>Q: enqueue analyze_response(response_id)
    Q->>W: run
    W->>W: load task context + response text
    W->>W: download response files from MinIO
    W->>G: task context + text + files (Files API)
    G-->>W: {relevance_score, verdict, reasoning, missing_aspects}
    W->>API: persist score/verdict/reasoning, analyzed_at
    alt verdict == irrelevant
        W->>API: raise TaskFlag IRRELEVANT_RESPONSE
        W->>N: notify executor "add detail & resubmit"
    end
    Note over API: reviewer UI shows score badge + reasoning
```

## Components

### DB — extend `task_responses`
- `relevance_score` (int, nullable, 0–100)
- `relevance_verdict` (enum: `relevant | irrelevant`, nullable)
- `relevance_reasoning` (text, nullable)
- `relevance_status` (enum: `pending | done | failed`, default `pending`)
- `analyzed_at` (datetime, nullable)
- New `TaskFlagType.IRRELEVANT_RESPONSE`.
- Alembic migration chained off the **current single head**.

### Gemini client
- New task-analysis module reusing the audio Files-API patterns (upload, poll
  ≤180s, retry 4× on 429/5xx, transient/permanent sentinels).
- Own prompt + Pydantic output schema `ResponseRelevance`
  (`relevance_score`, `verdict`, `reasoning`, `missing_aspects[]`).
- Model from settings (`GEMINI_BATCH_MODEL`), fallback flash.

### Celery — `analyze_response`
- Load task (title/description/context) + response text.
- Download response's files from MinIO; skip files over
  `RESPONSE_ANALYSIS_MAX_FILE_MB` (default 20), note in reasoning.
- Call Gemini multimodal; persist result.
- Transient/permanent split like `stt_worker`; permanent fail → status `failed`,
  **no flag**, reviewer sees "analysis unavailable" (never blocks review).

### API
- Result surfaced in existing task-response GET.
- `POST /tasks/{id}/responses/{rid}/reanalyze` (reviewer manual re-run).

### Notifications
- Reuse notifications domain → web / mobile (+ Telegram once linking ships).
- On irrelevant: executor notified with reasoning; may submit a revised response.

### Frontend / Mobile
- Score badge + reasoning on the response card (reviewer view).
- Executor "revise response" prompt from the irrelevant notification.

## Config
- `RELEVANCE_THRESHOLD` (default 50) — verdict `irrelevant` when below.
- `RESPONSE_ANALYSIS_MAX_FILE_MB` (default 20) — per-file cap.

## Error handling
- No text **and** no files → skip, status `failed` with reason.
- File too big → skip that file, analyze the rest, note skip in reasoning.
- Gemini permanent failure → status `failed`, no flag; review unaffected.

## Testing
- Worker unit (mocked Gemini): relevant path, irrelevant path.
- Threshold boundary (49 vs 50 vs 51).
- No-content skip, oversize-file skip.
- Flag + notify emission on irrelevant only.

## Open decisions (resolved)
- Trigger: **on response submit (IN_REVIEW)**.
- Input: **text + read file contents** (multimodal).
- Flag action: **warn executor, allow resubmit**.
- Sync/async: **async + notify to resubmit** (non-blocking submit).

## Related
- [[Telegram Account Linking]] (notification channel, later)
- Reuses [[Audio System — Gemini Migration]] Files-API patterns
