---
title: "Task Response — Relevance Analysis"
tags: ["tasks", "gemini", "relevance", "notifications", "async"]
date: 2026-07-28
status: shipped
epic: samaradorlik-6fo
---

# Task Response Relevance Analysis via Gemini

## Overview

On task response submission, the system asynchronously scores response relevance against task context using multimodal Gemini (Files API). Low-relevance responses trigger an `IRRELEVANT_RESPONSE` flag and notify the executor to resubmit, while reviewers see a relevance badge + reanalyze button.

**Status:** Shipped (all 4 subtasks complete, 11 unit tests passing, schema verified)  
**Non-blocking:** Relevance check does not block response storage or notification flow.

## Architecture

### Data Model

**Enums (backend/app/domains/tasks/models.py):**
- `RelevanceStatus`: PENDING, ANALYZED, FAILED (worker state)
- `RelevanceVerdict`: RELEVANT, IRRELEVANT, AMBIGUOUS (Gemini output)
- `TaskFlagType.IRRELEVANT_RESPONSE` (flag when relevance ≤ threshold)

**Columns (TaskResponse):**
- `relevance_score` (float, 0.0–1.0, NULL until analyzed)
- `relevance_verdict` (enum: RELEVANT | IRRELEVANT | AMBIGUOUS, NULL until analyzed)
- `relevance_status` (enum: PENDING | ANALYZED | FAILED, default PENDING)
- `relevance_analyzed_at` (datetime, NULL until analyzed)

**Notification:**
- `NotificationType.RESPONSE_IRRELEVANT` → executor notified to resubmit

### Workflow

```
1. Executor submits TaskResponse
   ↓ (async, non-blocking)
2. API enqueues analyze_response Celery task
   ↓ (multimodal Gemini Files API)
3. Worker scores relevance (0.0–1.0) + returns verdict
   ↓ (if score ≤ RELEVANCE_THRESHOLD)
4. Set IRRELEVANT_RESPONSE flag on task + send RESPONSE_IRRELEVANT notification
   ↓
5. Executor sees notification; Reviewer sees badge + reanalyze button
```

### Gemini Configuration

**File API Integration (backend/app/domains/task_analysis/relevance_client.py):**
- Uses `files.upload()` to load task context (text, docs, attachments)
- Streams multimodal prompt to `gemini-2.0-flash-001` (or configurable)
- Extracts structured JSON: `{ "score": float, "verdict": "RELEVANT|IRRELEVANT|AMBIGUOUS", "reasoning": string }`

**Config (backend/app/shared/core/config.py):**
- `RELEVANCE_THRESHOLD` (default 0.5) — scores below trigger flag + notification
- `RESPONSE_ANALYSIS_MAX_FILE_MB` (default 25) — max upload per file
- `GOOGLE_API_KEY` (env var) — Gemini auth

### Celery Worker

**Task (backend/app/celery/tasks/analyze_response.py):**
1. Fetch TaskResponse + task context
2. Call `RelevanceClient.analyze()`
3. Update TaskResponse with score + verdict + status
4. If score ≤ threshold: create IRRELEVANT_RESPONSE flag + enqueue RESPONSE_IRRELEVANT notification
5. On error: set status=FAILED, log exception (no retry loop—one-shot)

**Registration (backend/app/shared/celery/app.py):**
- Registered as task `tasks.analyze_response.analyze_response_task`
- Queue: `default` (can be split if needed)

## Frontend & Mobile

### Frontend (React + TypeScript)

**RelevanceBadge (TaskDrawer.tsx):**
- Renders score + verdict badge when `relevance_status === ANALYZED`
- Color: green (RELEVANT), red (IRRELEVANT), yellow (AMBIGUOUS)
- Click reanalyze button → calls `POST /tasks/{id}/responses/{rid}/reanalyze`

**API (shared/src/api/index.ts):**
- `reanalyzeResponse(taskId, responseId)` → enqueue new analysis

**Types (shared/src/types/index.ts):**
- TaskResponse includes `relevanceScore`, `relevanceVerdict`, `relevanceStatus`, `relevanceAnalyzedAt`

### Mobile (Kotlin)

**Models (core/network TaskApi.kt):**
- TaskResponseDto: `relevanceScore`, `relevanceVerdict`, `relevanceStatus`, `relevanceAnalyzedAt`
- ReanalyzeResponseRequest

**Repository (core/data TaskRepository.kt):**
- `reanalyzeResponse(taskId, responseId)` → POST call

**UI State & Screen (feature/tasks):**
- TaskDetailUiState: `relevanceStatus`, `relevanceScore`, `relevanceVerdict`
- TaskDetailScreen: renders RelevanceBadge, reanalyze mutation binding
- TaskDetailViewModel: handles reanalyze mutation

**Notifications (feature/notifications):**
- NotificationsRoute: routes `response_irrelevant` → TaskDetailScreen with highlight
- NotificationsScreen: lists irrelevant responses with action to resubmit

## Testing

**Backend Unit Tests:**
- `test_relevance_client.py` (11 tests, all passing)
  - Mock Gemini API responses
  - Test score/verdict extraction
  - Verify error handling + logging
- `test_analyze_response_worker.py` (integration tests)
  - Mock Celery, DB, Gemini client
  - Verify flag creation + notification enqueueing
  - Test idempotence (re-run same task)

**Compilation Verification:**
- Backend: imports clean, ORM/schema check pass
- Kotlin: 4 modules compile JDK17 ✓
- Frontend: tsc --noEmit clean ✓
- Alembic: single-head rule verified ✓

## Known Limitations

1. **No retry on worker failure:** If Gemini API fails, status = FAILED; manual reanalyze required.
2. **Files API only:** Large attachments (>25 MB) skipped; score may be partial.
3. **Async latency:** Response stored immediately; relevance computed in background (typical 2–5s).
4. **One reanalyze per edit:** Each resubmit requires new analysis; no caching by content hash.

## Configuration

| Env Var / Config | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | (required) | Gemini auth |
| `RELEVANCE_THRESHOLD` | 0.5 | Score below this → IRRELEVANT_RESPONSE flag |
| `RESPONSE_ANALYSIS_MAX_FILE_MB` | 25 | Max file size per upload to Gemini Files API |

## Troubleshooting

**Response analyzed, but badge not showing:**
- Check `relevance_status` = ANALYZED in DB
- Verify frontend refetch after worker completes (5–10s)

**Worker task failing silently:**
- Check Celery logs: `docker-compose logs celery-worker | grep analyze_response`
- Verify GOOGLE_API_KEY is set
- Check quota on Gemini API (files.upload cost)

**Threshold too strict (many false IRRELEVANT):**
- Adjust `RELEVANCE_THRESHOLD` → 0.6 or 0.7 in config
- Re-run analysis for past responses via `/tasks/{id}/responses/{rid}/reanalyze`

## See Also

- [[Task Flow — Multi-Executor Review]] — reviewer workflow for flagged responses
- [[AI Analysis — Local LLM]] — prior Gemini integration notes
- [[Notifications System]] — (if doc exists) notification flow architecture

---

**Commit:** `55e2cef` (feat(tasks): response relevance analysis via Gemini)  
**Epic:** samaradorlik-6fo  
**Subtasks:** RR-1 (schema), RR-2 (Gemini client), RR-3 (worker + notifs), RR-4 (frontend/mobile UI)
