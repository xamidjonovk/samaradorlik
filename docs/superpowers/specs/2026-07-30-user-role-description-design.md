---
title: User Role Description — Design
tags: [users, profile, rbac, ai, virtual-office, assignment]
date: 2026-07-30
status: approved
---

# User Role Description — Design

Give every user a **role description** — a plain-text statement of what that
person is responsible for — and feed it to the AI paths that pick a task
executor, so assignment stops relying on name-mentions and seniority alone.

Two independently-owned descriptions per user:

- **admin-owned** — written by an admin when the account is created; only an
  admin may change it.
- **user-owned** — additional duties the user adds about themselves; the user
  may edit or clear it, and an admin may also edit or clear it.

## Data model

Two nullable columns on `users`:

| Column | Type | Owner | Who may write |
|---|---|---|---|
| `role_description` | `TEXT` | admin | admin only |
| `role_description_self` | `TEXT` | user | user **and** admin |

Column identity *is* the ownership — no `source` enum, no ownership-flip flag.
When an admin edits `role_description_self` it **stays user-owned**: the user
keeps write access afterwards.

Both nullable so pre-existing rows remain valid; the required-on-create rule
(below) applies only to new accounts.

### Permission matrix

| Field | User (self) | Admin |
|---|---|---|
| `role_description` | read only | edit ✓, clear ✗ |
| `role_description_self` | edit ✓, clear ✓ | edit ✓, clear ✓ |

### Migration

> [!warning] Two live alembic heads already exist
> `backend/alembic/versions` currently has **two** heads — `b5c6d7e8f9a0`
> (districts seed, on the `a8d1e2f3c4b5` line) and `a3b4c5d6e7f8`
> (telegram notification channel, on the `f1a2b3c4d5e6` line). This predates
> this feature but violates the project's single-head rule, and a fresh deploy
> against two heads fails.
>
> The new migration therefore declares **both** as its parents:
> `down_revision = ("b5c6d7e8f9a0", "a3b4c5d6e7f8")` — the same
> multi-parent merge pattern already used by `a8d1e2f3c4b5` and
> `v1a000voffice03`. This adds the columns *and* restores a single head.
> Re-derive the head list at implementation time (heads move) and merge
> whatever is actually open then.

Migration body: `add_column` ×2 (`TEXT`, nullable), no backfill, no default.
Downgrade drops both.

## Backend

`backend/app/domains/users/`

### Admin paths (gated `admin:users`)

| Endpoint | Change |
|---|---|
| `POST /users` | `UserCreate.role_description: str` — **required**, non-blank after strip, else `422`. `role_description_self` is **not** accepted here. |
| `PATCH /users/{id}` | Both optional. `role_description`: when supplied must be non-blank → `422` (non-wiping — an admin can change it but never blank it). `role_description_self`: admin may set **or** clear (explicit `null` accepted). |

Required-on-create only. Legacy rows keep `NULL` until an admin edits them —
routine admin edits of unrelated fields (e.g. toggling `is_active`) must not
break, so edit does not require the field to be present.

### Self path

| Endpoint | Change |
|---|---|
| `PATCH /users/me/profile` | `ProfileSelfUpdate` whitelist gains **`role_description_self` only**. Set or clear. |

`role_description` is absent from `ProfileSelfUpdate`, so the user cannot reach
it — the whitelist is the enforcement, exactly as it already is for `role`,
`level` and `department_id`. See [[User Profile — Self-Service]].

### Read

`UserOut.from_user()` returns both fields. Because every call site already uses
`from_user()` (not `model_validate`), the fields appear in all list and detail
responses without further changes.

### Validation

Max 2000 characters per column, enforced at the API edge. Prompt-side
truncation is separate and stricter (see below).

## AI injection

Three AI paths consume the descriptions. They are **not** the same mechanism —
one selects a user inside the LLM prompt, the other two resolve a free-text
role string in Python — so each gets a different change.

```mermaid
flowchart TD
  subgraph P1["Path 1 — prompt injection"]
    A[VO web audio / chat / document] --> C[_format_members]
    B[Telegram voice] --> C
    C --> D[Gemini picks member_id]
  end
  subgraph P23["Paths 2+3 — matcher"]
    E[Meeting audio candidate approval] --> G[_resolve_assignees]
    F[AI task agent worker Kafka] --> G
    G --> H[assignee UUIDs]
  end
```

### Path 1 — VO extract (prompt)

`_member_dict()` (`virtual_office/membership.py`) gains both keys.

> [!warning] Two member-dict builders
> A parallel dict is built in `virtual_office/service.py` (~line 146). Both must
> gain the keys or the web-VO and telegram paths diverge in what the model sees.

`_format_members()` (`virtual_office/gemini.py`) appends the labels, each only
when non-empty:

```
- ID: <uuid> | Ali Valiyev (BOSHLIQ) | Bo'lim: Moliya | Daraja: 3 | Vazifasi: Byudjet rejalashtirish | Qo'shimcha: tender komissiyasi a'zosi
```

Labels stay **separate** (`Vazifasi:` = admin-owned, `Qo'shimcha:` = user-owned)
rather than merged, so the model sees the provenance distinction.

Each value truncated to 300 characters at render time — a prompt-size guard
independent of the 2000-char DB cap.

`_assignment_rule()` gains one sentence instructing the model to weigh
`Vazifasi` / `Qo'shimcha` when no name is spoken in the audio. Without this the
extra text is decoration the model may ignore.

Covers: VO web audio, VO chat, VO document extract, and Telegram voice (which
funnels through `vo_service.run_audio` → the same prompt).

### Paths 2+3 — matcher extension

Meeting-audio candidate approval (`audio/api.py::approve_candidate`) and the
Kafka task-agent worker both call
`_resolve_assignees()` (`celery/tasks/ai_task_agent_worker.py`). Their Gemini
prompts contain **no member list** — Gemini emits a free-text `assignee_role`
(and sometimes `assignee_name`), and Python resolves it. So there is nothing to
inject; the *resolution order* changes instead:

```
0. assignee_name → pg_trgm similarity on full_name          (unchanged)
1. assignee_role → Role enum exact match                    (unchanged)
2. assignee_role → Department.name exact match              (unchanged)
3. assignee_role → pg_trgm on role_description              ← NEW
                   + role_description_self
4. fallback      → creator_id                               (unchanged)
```

Step 3 reuses the existing `_SIMILARITY_THRESHOLD` and `_AMBIGUITY_DELTA`
constants and repeats the two-row ambiguity check from step 0: a clear winner
(top score above threshold, delta above the ambiguity floor) is returned; a tie
falls through to step 4.

Their prompts, response schemas, `ai_task_candidates` columns and the review UI
are **untouched**.

> [!note] Cannot regress existing behaviour
> Step 3 sits *after* both exact matches, so it can only fire in cases that
> previously fell through to `creator_id`. Today a spoken role like
> "moliya bo'limi boshlig'i" that is neither a literal `Role` enum value nor a
> `Department.name` silently assigns the task to the **creator**; step 3 is what
> makes those land on the right person.

The task-flow gate (`split_assignees`) still runs after resolution on every
path — see [[Task Flow — Assignment Rules]]. Role descriptions influence *who
the AI picks*, never *who is permitted*.

## Frontend — web only

- **`shared/src/types`** — `User` and `ProfileSelfUpdate` gain the fields;
  `usersApi` create/update payload types updated.
- **Admin user create/edit form** — two textareas. `role_description` required
  with inline validation that blocks submit on blank (mirrors the `422`, does
  not replace it). `role_description_self` optional, editable and clearable,
  labelled as user-provided.
- **Own-profile edit** — one textarea for `role_description_self`.
  `role_description` rendered **read-only** so the user can see their assigned
  duty without being able to edit it.
- **Read views** — user detail / profile view renders both when present, with
  the two labels kept distinct.

Mobile (Kotlin profile edit + read display) is deferred to its own bd task.

## Error handling

| Case | Behaviour |
|---|---|
| `POST /users` missing or blank `role_description` | `422` |
| `PATCH /users/{id}` with blank `role_description` | `422` (non-wiping) |
| User sends `role_description` to `/users/me/profile` | silently ignored — not in the whitelist |
| Either field over 2000 chars | `422` |
| All descriptions `NULL` (legacy rows) | prompt omits the labels entirely; matcher step 3 matches nothing → `creator_id` fallback, i.e. exactly today's behaviour |

## Testing

Backend (per-file pytest runs — see [[Backend — Test Isolation Rules]]):

- `ProfileSelfUpdate` rejects / ignores `role_description`.
- `POST /users` requires non-blank `role_description`.
- `PATCH /users/{id}` rejects blank `role_description`; accepts a change.
- Admin clears `role_description_self`; the user can still write it afterwards
  (ownership does not flip).
- `UserOut.from_user()` exposes both fields.
- `_format_members()` renders both labels, one label, and neither.
- `_format_members()` truncates at 300 chars.
- `_resolve_assignees()` step 3 resolves via description; ambiguous tie falls
  back to `creator_id`; an exact `Role`/`Department` match still wins over a
  description match.

Frontend: admin form blocks submit on blank required field; self-profile cannot
submit the admin column.

## Related

- [[User Profile — Self-Service]]
- [[Task Flow — Assignment Rules]]
- [[Virtual Office — Async Flow & STT Optimization]]
- [[AI Analysis — Local LLM]]
- [[Audio System — Human Review Gate]]
