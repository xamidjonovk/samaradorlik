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
3. assignee_role → pg_trgm similarity() on role_description + role_description_self   ← added
4. fallback      → creator_id
```

Step 3 uses `func.greatest()` over both description columns with the same
similarity threshold and ambiguity-delta logic as step 0. It runs after both
exact matches, so it can only fire where the code previously fell through to
the creator — it cannot regress a correct resolution. Before it, a spoken role
like "moliya bo'limi boshlig'i" that was neither a literal `Role` value nor a
`Department.name` assigned the task to the **creator**.

The task-flow gate (`split_assignees`) still runs after resolution on every
path — see [[Task Flow — Assignment Rules]]. Descriptions influence *who the AI
picks*, never *who is permitted*.

## Migration

`w1a000roledesc01` — two nullable `TEXT` columns, no backfill. It is also a
multi-parent merge (`down_revision = ("b5c6d7e8f9a0", "a3b4c5d6e7f8")`) that
closed the two alembic heads open at the time, restoring the single-head
invariant for that branch point. (Other unrelated heads introduced by
concurrent feature branches may still exist in the tree — this migration only
guarantees convergence of the two parents it names.)

## Scope

Web only. Mobile (Kotlin profile edit + read display) is tracked separately.

## Related

- [[User Profile — Self-Service]]
- [[Task Flow — Assignment Rules]]
- [[Virtual Office — Async Flow & STT Optimization]]
- [[Audio System — Human Review Gate]]
