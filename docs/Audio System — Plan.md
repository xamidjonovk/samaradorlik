---
title: Audio System — Plan
tags:
  - audio
  - planning
  - architecture
aliases:
  - Audio Pipeline Plan
date: 2026-05-07
status: approved
---

# Audio System Plan

> [!abstract] Goal
> Add voice-recording pipeline on top of the existing task management system. Record meeting audio → chunk → queue → Kafka → STT → LLM → auto-generate tasks and reports. Zero data loss guaranteed.

## Problem

Meetings produce tasks and decisions that get lost or require manual entry. Staff waste time transcribing and creating tasks after every meeting.

## Solution Flow

```mermaid
graph TD
    A[Browser / Desktop App] -->|Opus chunks + ACK| B[FastAPI Ingest API]
    B -->|Kafka produce| C[audio.raw.chunks]
    C --> D[STT Worker\nfaster-whisper]
    D -->|partial text| E[audio.transcripts.partial]
    D -->|final text| F[audio.transcripts.final]
    E -->|WebSocket| G[Live Transcript UI]
    F --> H[AI Analysis Worker\nClaude / OpenAI]
    H -->|structured JSON| I[ai.task.commands]
    I --> J[Task Agent Worker]
    J --> K[Existing Task System\ncreate → process → review → approve]
```

## Zero Data Loss Strategy

> [!warning] Critical Pattern — ACK Protocol
> Chunk deleted from local queue **only** after server ACK. Server ACKs **only** after Kafka commit success.

```
Browser encodes chunk
    ↓
Write to IndexedDB (status=pending)
    ↓
Service Worker POSTs chunk + checksum
    ↓
Server validates → Kafka.produce()
    ↓
Kafka commits → Server responds { ack: chunk_id }
    ↓
Browser deletes from IndexedDB (status=acked)
```

- Network drop → Service Worker retries with exponential backoff
- Server restart → Kafka offset tracking, no duplicate processing
- Browser crash → IndexedDB survives, resumes on reload

## Tech Stack Decision

> [!success] Extend existing stack — do NOT rebuild
> GPT recommended Go/Kotlin Spring Boot + Temporal + Electron. We already have all needed infrastructure.

| Need | GPT Suggested | We Use |
|---|---|---|
| Backend | Go / Kotlin Spring Boot | FastAPI (existing) |
| Workflow | Temporal.io | Celery + Kafka (existing) |
| Object storage | S3 / MinIO | MinIO (existing) |
| Message queue | Kafka | Kafka (existing) |
| Desktop app | Electron | Tauri Phase 2 (if needed) |
| Workflow orchestration | Temporal | Temporal Phase 4 only |

## New Kafka Topics

| Topic | Purpose |
|---|---|
| `audio.raw.chunks` | Browser → server chunks |
| `audio.transcription.jobs` | Chunk → STT worker |
| `audio.transcripts.partial` | Partial text → WebSocket |
| `audio.transcripts.final` | Full session transcript |
| `ai.analysis.requests` | Final transcript → LLM |
| `ai.task.commands` | LLM output → task domain |

## New Backend Domain

```
backend/app/domains/audio/
  models.py     # AudioSession, AudioChunk, AudioTranscript
  router.py     # POST /sessions, POST /sessions/{id}/chunks, PATCH /sessions/{id}/end
  service.py    # chunk ingestion, Kafka produce
  consumer.py   # Kafka consumer → STT → MinIO
  schemas.py
```

## Related

- [[Audio System — Tasks]] — all 27 bd tasks by phase
