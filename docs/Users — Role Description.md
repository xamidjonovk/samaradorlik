---
title: Users — Role Description
tags: [users, profile, rbac, ai, virtual-office, assignment]
date: 2026-07-30
status: shipped
---

# Users — Role Description

Two independently-owned description texts per user, fed to the AI paths that
pick a task executor.

| Column | Owner | User writes | Admin writes |
|---|---|---|---|
| `role_description` | admin | ✗ (read-only) | ✓ set/change, ✗ blank |
| `role_description_self` | user | ✓ set/clear | ✓ set/clear |

Column identity *is* the ownership — no `source` enum, no lock flag. An admin
editing `role_description_self` does **not** take ownership; the user keeps
write access.

> [!note] Required on create only
> `POST /users` rejects a missing or blank `role_description` (`422`).
> `PATCH /users/{id}` does not require the field, so routine admin edits (e.g.
> toggling `is_active`) still work — but when supplied it must be non-blank.
> Pre-existing rows keep `NULL` until an admin edits them.

## Enforcement

Write access is the Pydantic whitelist, same mechanism as `role`/`level`/
`department_id`: `role_description` simply does not exist on
`ProfileSelfUpdate`, so a user cannot reach it. See
[[User Profile — Self-Service]].

> [!warning] exclude_none carve-out in update_user
> `PATCH /users/{id}` dumps with `exclude_none=True`, which would drop the
> explicit `null` an admin sends to clear `role_description_self`. That one
> field is re-read from an `exclude_unset` dump. Do not "simplify" this to a
> single global `exclude_unset` — a stray null would then wipe `role` or
> `department_id`.

## AI consumption — two different mechanisms

```mermaid
flowchart TD
  A[VO web audio / chat / document] --> C[process_assignment]
  B[Telegram voice] --> C
  C --> D[Gemini picks member_id]
  E[Meeting audio candidate approval] --> G[_resolve_assignees]
  F[AI task agent worker Kafka] --> G
  G --> H[assignee UUIDs]
```

**Prompt injection (VO).** `gemini._member_line` appends `Vazifasi:`
(admin-owned) and `Qo'shimcha:` (user-owned), each only when non-empty, each
clipped to 300 chars (`_DESC_MAX`). `_assignment_rule` carries a sentence
telling the model to weigh them when no name is spoken. Two dict builders feed
this prompt — `membership._member_dict` and the inline `member_payload` built
in `process_assignment` (`backend/app/domains/virtual_office/service.py`) —
and both must carry the keys or the paths diverge. `process_assignment` is the
single shared call site behind `run_audio`, `run_document`, **and** `run_chat`
(all three route through the internal `_finish` helper), so this is one place
to keep in sync, not three.

**Matcher (meeting audio + task agent).** These prompts contain no member list:
Gemini emits a free-text `assignee_role` and Python resolves it in
`_resolve_assignees`. Resolution order (from the live docstring in
`ai_task_agent_worker.py`):

```
0. assignee_name → pg_trgm similarity() on User.full_name
1. assignee_role → Role enum exact match (lowest level wins ties)
2. assignee_role → Department.name exact match (head_id, else first active member)
3. assignee_role → pg_trgm word_similarity() on role_description + role_description_self   ← added
4. fallback      → creator_id
```

Step 3 uses `func.greatest()` over both description columns with the same
threshold (0.45) and ambiguity-delta (0.05) as step 0. It runs after both exact
matches, so it can only fire where the code previously fell through to the
creator — it cannot regress a correct resolution. Before it, a spoken role like
"moliya bo'limi boshlig'i" that was neither a literal `Role` value nor a
`Department.name` assigned the task to the **creator**.

> [!warning] `word_similarity()`, not `similarity()` — and the argument order matters
> Step 3 shipped with `similarity()` first and was **dead code**: `similarity()`
> is a whole-string trigram ratio, so a short spoken role compared against a long
> description is penalised in proportion to that description's length. The richer
> the description, the worse it scored. Measured against live data,
> `"moliya bo'limi boshlig'i"` vs a one-line finance description scored **0.324** —
> under the 0.45 gate. Every semantically correct pairing failed; only near-verbatim
> equality passed, and that case is already handled by steps 1-2.
>
> `word_similarity(needle, description)` scores the best-matching *window* inside
> the description instead, so it is length-insensitive: the same pair scores
> **1.000**. It is **asymmetric** — the short needle goes FIRST, the long
> description second. Reversing the arguments silently degrades matching back
> toward the broken behaviour.
>
> The threshold was never the problem and was not changed. The lesson: step 0's
> constant was tuned for name-vs-`full_name`, two strings of comparable length,
> and that metric does not transfer to phrase-vs-paragraph.

> [!note] The default-on review path
> `AI_TASK_REVIEW_MODE` defaults to **true**, so the `review_mode` branch — not the
> auto-create branch — is what runs in production. It stages a candidate with a
> `suggested_assignee_id` for a human reviewer. It matches on `full_name` first and
> only calls `_resolve_assignees` when that yields no confident winner, passing
> `allow_creator_fallback=False`. That flag exists because `audio/api.py` uses
> `suggested_assignee_id` **directly as the final assignee** when a reviewer approves
> without an override — so "nothing matched" must stay `NULL` rather than becoming a
> confident-looking suggestion of the creator. The flag defaults to `True`, leaving
> both older call sites unchanged.

Both description columns carry GIN `gin_trgm_ops` indexes
(`ix_users_role_description_trgm`, `ix_users_role_description_self_trgm`, migration
`y1a000roledesc02`); without them step 3 sequential-scans `users`.

A `NULL` or empty description scores exactly `0` under `coalesce(col, '')`, and the
gate is strictly `> 0.45`, so legacy rows with no description provably cannot match
or hijack an assignment.

The task-flow gate (`split_assignees`) still runs after resolution on every
path — see [[Task Flow — Assignment Rules]]. Descriptions influence *who the AI
picks*, never *who is permitted*.

## Migration

Two migrations, applied in order:

- **`w1a000roledesc01`** — adds the two nullable `TEXT` columns, no backfill and no
  default. It is also a multi-parent merge
  (`down_revision = ("b5c6d7e8f9a0", "a3b4c5d6e7f8")`) that closed the two alembic
  heads open at the time, restoring the project's single-head invariant.
- **`y1a000roledesc02`** — adds the two GIN `gin_trgm_ops` indexes that step 3 needs.

Verified after both: parsing `backend/alembic/versions/*.py` and running
`alembic heads` inside the `api` container each report exactly one head,
`y1a000roledesc02`.

> [!warning] Counting alembic heads
> A naive regex over the version files reports the wrong count — it silently skips
> type-annotated `down_revision: Union[str, Sequence[str], None] = ...` lines and
> multi-parent tuple forms. Two separate agents hit this and reported phantom extra
> heads. Parse with AST, or handle both forms explicitly.

## Scope

Web only. Mobile (Kotlin profile edit + read display) is tracked separately.

## Related

- [[User Profile — Self-Service]]
- [[Task Flow — Assignment Rules]]
- [[Virtual Office — Async Flow & STT Optimization]]
- [[Audio System — Human Review Gate]]
- [[Auth — Admin Impersonation]] — gated on `Role.SUPER_ADMIN`, deliberately not
  on `Permission.ADMIN_USERS` (which `rahbar` also holds)
