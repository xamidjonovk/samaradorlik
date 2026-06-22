---
title: Audio System — Speaker Mapping & RBAC
tags:
  - audio
  - speaker-mapping
  - rbac
  - transcript
date: 2026-06-22
status: shipped
---

# Speaker Mapping & RBAC (2026-06-22)

After Gemini diarizes a meeting transcript it labels utterances with opaque speaker IDs ("Speaker 1", "Speaker 2", etc.). This feature lets an authorised caller resolve those IDs to real system users or free-text names, writing the result directly into the stored utterances JSONB. Implemented in `projects-c299` (endpoint + frontend) and extended with cross-session RBAC in `projects-4nrh`.

> [!note] Name mapping only — not voice biometrics
> This feature performs manual, human-driven label assignment. There is no voiceprint enrollment, no cross-session speaker tracking, and no automatic identification. Each session must be mapped independently.

---

## Endpoint

```
PATCH /api/v1/audio/sessions/{session_id}/speakers
```

Defined at `backend/app/domains/audio/api.py:1543` (function `map_speakers`).

### Request body — `SpeakerMappingBody`

```json
{
  "mappings": [
    { "speaker_id": "Speaker 1", "user_id": "<UUID>", "custom_name": null },
    { "speaker_id": "Speaker 2", "user_id": null,     "custom_name": "Mehmon" }
  ]
}
```

Schema defined at `backend/app/domains/audio/schemas.py:219`:

| Field | Type | Notes |
|---|---|---|
| `speaker_id` | `str` | Must match the diarization label exactly (e.g. `"Speaker 1"`) |
| `user_id` | `UUID \| null` | Resolves to `User.full_name` for an active user |
| `custom_name` | `str(255) \| null` | Used when `user_id` is null or user not found |

Both `user_id` and `custom_name` are optional per item. If both are null, `speaker_name` for that speaker is set to `null` (effectively clearing a previous mapping).

### Response — `SpeakerMappingOut`

```json
{ "session_id": "<UUID>", "updated_utterances": 14 }
```

`updated_utterances` is the count of utterance objects whose `speaker_name` was written or overwritten. Unmapped `speaker_id`s are left untouched.

---

## Behavior

1. Caller PATCHes with a list of `(speaker_id → user_id | custom_name)` entries.
2. For each mapping where `user_id` is set: look up `User` by id with `is_active=True`. If found, use `User.full_name`; if not found, fall back to `custom_name`.
3. Walk `audio_transcripts.utterances` JSONB list. For each utterance whose `speaker_id` matches a mapping key, write `speaker_name` in-place.
4. SQLAlchemy `flag_modified` is called on the JSONB column before commit to ensure dirty tracking (`api.py:1611`).
5. Returns count of patched utterances.

> [!warning] Partial apply on user-not-found
> If `user_id` resolves to no active user, the endpoint does not error — it silently falls back to `custom_name`. If `custom_name` is also null the utterances are written with `speaker_name: null`. Callers should validate user IDs before submitting.

---

## RBAC — who can call this endpoint

Access gate in `api.py:1566–1574`:

```
REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

if current_user.role not in REVIEWER_ROLES:
    # query filters by AudioSession.user_id == current_user.id (own sessions only)
else:
    # no user_id filter — any session
```

| Role | Scope |
|---|---|
| Session **OWNER** (any role) | Own sessions only |
| `REVIEWER` | Any session (post-meeting audit) |
| `RAHBAR` | Any session |
| `SUPER_ADMIN` | Any session |
| `XODIM`, `KUZATUVCHI`, `BOLIM_BOSHLIGHI` | Own sessions only (via owner path) |

This mirrors the `REVIEWER_ROLES` set used by `list_candidates`, `get_session_utterances`, `stream_session_audio_ranged`, `download_session_audio`, and `retry_finalize` — all defined inline in those handlers from the same `rbac.py` enum.

Role definitions: `backend/app/shared/core/rbac.py:7–13`.

> [!note] REVIEWER role intent
> `REVIEWER` is the designated post-meeting audit role (defined at `rbac.py:11` as "AI candidate reviewer"). It holds `CANDIDATE_READ`, `CANDIDATE_APPROVE`, `CANDIDATE_REJECT`, and `CANDIDATE_REASSIGN_AUDIO` permissions. Cross-session speaker mapping access was added in `projects-4nrh` to match this scope.

---

## Storage

The endpoint reads and writes `audio_transcripts.utterances` — a JSONB column holding the diarized utterance list produced by Gemini. Each utterance object structure:

```json
{
  "speaker_id":   "Speaker 1",
  "speaker_name": "Alisher Karimov",
  "start_ms":     4200,
  "end_ms":       8900,
  "text":         "...",
  "language":     "uz"
}
```

`speaker_name` starts as `null` (Gemini does not know names). This endpoint is the only write path for that field.

The endpoint requires `is_final=True` on the transcript row. If no final transcript exists, it returns 404.

---

## Step-by-step (reviewer workflow)

```mermaid
sequenceDiagram
    participant R as Reviewer / Owner
    participant API as PATCH /speakers
    participant DB as audio_transcripts

    R->>API: PATCH {session_id}/speakers<br/>mappings=[{Speaker 1, user_id=UUID}, ...]
    API->>DB: SELECT AudioSession WHERE id=session_id<br/>(+ user_id filter if non-reviewer role)
    API->>DB: SELECT AudioTranscript WHERE is_final=true
    API->>DB: SELECT User WHERE id=user_id AND is_active=true
    API->>DB: UPDATE utterances JSONB (write speaker_name per match)
    API-->>R: {session_id, updated_utterances: N}
```

---

## Related

- [[Audio System — Phase 3 Status]]
- [[Audio System — Human Review Gate]]
- [[Audio System — Gemini Migration]]
- [[RBAC — Migration Inventory]]
- [[Audio System — Plan]]
