# User Role Description Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every user two independently-owned role-description texts (admin-owned, required at account creation; user-owned, optional) and feed them to the AI paths that pick a task executor.

**Architecture:** Two nullable `TEXT` columns on `users` — column identity *is* the ownership, so no `source` enum and no ownership-flip flag. Write access is enforced by Pydantic schema whitelists (the existing pattern for `role`/`level`/`department_id`). Three AI consumers: the Virtual Office Gemini prompt gets the descriptions rendered into its member list; the meeting-audio and Kafka task-agent paths have no member list in their prompts, so instead their shared Python resolver `_resolve_assignees` gains a pg_trgm match step against the description columns.

**Tech Stack:** FastAPI + SQLAlchemy 2 async + Pydantic v2 + Alembic + Postgres (`pg_trgm`), pytest/pytest-asyncio (`asyncio_mode = auto`), Next.js 14 App Router + React Query + shadcn/ui, TypeScript shared package (`@hokimiyat/shared`).

**Spec:** `docs/superpowers/specs/2026-07-30-user-role-description-design.md`

## Global Constraints

- Column names exactly: `role_description` (admin-owned), `role_description_self` (user-owned). Both `TEXT`, nullable, no server default.
- Max 2000 characters per column, enforced at the API edge (Pydantic `max_length=2000`).
- Prompt-side truncation is 300 characters per value, applied at render time — independent of the 2000-char DB cap.
- Uzbek (latin) for all user-facing UI copy and prompt labels. Prompt labels exactly: `Vazifasi:` (admin-owned) and `Qo'shimcha:` (user-owned).
- `role_description` is never blank-able by an admin edit: when supplied it must be non-blank after `.strip()` → `422`.
- `role_description_self` stays user-owned forever. An admin editing it must not remove the user's write access.
- `role_description` must NOT appear in `ProfileSelfUpdate` — the whitelist is the enforcement.
- Backend tests run per-file, never as a full suite (see `docs/Backend — Test Isolation Rules.md`). `backend/.env.test` exists and is required.
- Alembic: exactly ONE head after this work. Re-derive open heads at implementation time.
- Mobile (Kotlin) is out of scope — it gets its own bd issue in Task 9.

---

## File Structure

**Backend**

| File | Responsibility | Task |
|---|---|---|
| `backend/app/domains/users/models.py` | ORM columns | 1 |
| `backend/alembic/versions/<new>_user_role_description.py` | migration + head merge | 1 |
| `backend/app/domains/users/schemas.py` | `UserCreate`, `UserUpdate`, `ProfileSelfUpdate`, `UserOut` | 2, 3 |
| `backend/app/domains/users/api.py` | create/patch/self-patch handlers | 2, 3 |
| `backend/app/domains/virtual_office/membership.py` | `_member_dict` | 4 |
| `backend/app/domains/virtual_office/service.py` | parallel `member_payload` dict | 4 |
| `backend/app/domains/virtual_office/gemini.py` | `_format_members`, `_assignment_rule` | 4 |
| `backend/app/celery/tasks/ai_task_agent_worker.py` | `_resolve_assignees` step 3 | 5 |

**Backend tests** (new files, one per concern)

| File | Task |
|---|---|
| `backend/tests/test_user_role_description.py` | 2, 3 |
| `backend/tests/test_vo_member_prompt.py` | 4 |
| `backend/tests/test_resolve_assignees_role_description.py` | 5 |

**Frontend**

| File | Responsibility | Task |
|---|---|---|
| `shared/src/types/index.ts` | `User`, `ProfileSelfUpdate` | 6 |
| `shared/src/api/index.ts` | `usersApi.create` / `update` / `updateMe` payload types | 6 |
| `frontend/src/app/(app)/admin/users/page.tsx` | `CreateUserDialog`, `EditUserDialog` | 7 |
| `frontend/src/app/(app)/profile/page.tsx` | self-edit textarea + read-only admin text | 8 |

---

### Task 1: Database columns + alembic head merge

**Files:**
- Modify: `backend/app/domains/users/models.py` (add columns after `address_line`, ~line 68)
- Create: `backend/alembic/versions/<rev>_user_role_description.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `User.role_description: Mapped[str | None]`, `User.role_description_self: Mapped[str | None]`.

> [!warning] Two live heads exist
> As of writing, `backend/alembic/versions` has TWO open heads. This predates
> the feature but a fresh deploy against two heads fails. This migration
> declares both as parents, which adds the columns AND restores a single head.
> **Re-derive the head list yourself** — heads move.

- [ ] **Step 1: Derive the current open alembic heads**

`alembic` is not installed on the host (it lives in the container), so parse the files. Note this parser handles the multi-parent tuple form (`down_revision = ("a", "b")`), which a naive single-quote regex misses:

```bash
cd backend/alembic/versions && python3 - <<'EOF'
import re, glob
revs, downs = {}, set()
for f in glob.glob("*.py"):
    t = open(f).read()
    r = re.search(r"^revision(?::[^=]+)?\s*=\s*['\"]([^'\"]+)", t, re.M)
    d = re.search(r"^down_revision(?::[^=]+)?\s*=\s*(.+)$", t, re.M)
    if not r:
        continue
    revs[r.group(1)] = f
    if d:
        downs.update(re.findall(r"['\"]([^'\"]+)['\"]", d.group(1)))
heads = [(r, revs[r]) for r in revs if r not in downs]
print("HEADS:", len(heads))
for h, f in heads:
    print("  ", h, f)
EOF
```

Expected: 2 heads (at time of writing `b5c6d7e8f9a0` and `a3b4c5d6e7f8`). Record the exact ids you get — they go into `down_revision` in Step 3.

- [ ] **Step 2: Add the ORM columns**

In `backend/app/domains/users/models.py`, immediately after the `address_line` column (~line 68), inside `class User`:

```python
    # Role descriptions — what this person is responsible for. Fed to the AI
    # executor-selection paths (VO Gemini prompt + _resolve_assignees).
    # Ownership is the column identity, not a flag:
    #   role_description      — written by an admin, admin-editable only.
    #   role_description_self — written by the user; user AND admin may edit or
    #                           clear it, and it stays user-owned after an
    #                           admin edit (no ownership flip).
    # Nullable so pre-existing rows stay valid; required-on-create applies to
    # new accounts only.
    role_description: Mapped[str | None] = mapped_column(Text)
    role_description_self: Mapped[str | None] = mapped_column(Text)
```

`Text` is already imported in this file — do not re-add it.

- [ ] **Step 3: Write the migration**

Create `backend/alembic/versions/w1a000roledesc01_user_role_description.py`. Replace the two ids in `down_revision` with what Step 1 actually printed:

```python
"""user role description columns + merge open heads

Adds users.role_description (admin-owned) and users.role_description_self
(user-owned). Also merges the two heads that were open at the time this was
written, restoring the project's single-head invariant.

Revision ID: w1a000roledesc01
Revises: b5c6d7e8f9a0, a3b4c5d6e7f8
Create Date: 2026-07-30
"""
from alembic import op
import sqlalchemy as sa

revision = "w1a000roledesc01"
# Multi-parent merge — same pattern as a8d1e2f3c4b5 and v1a000voffice03.
down_revision = ("b5c6d7e8f9a0", "a3b4c5d6e7f8")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("role_description", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("role_description_self", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "role_description_self")
    op.drop_column("users", "role_description")
```

No backfill, no default — legacy rows stay `NULL` by design.

- [ ] **Step 4: Verify exactly one head remains**

Re-run the Step 1 parser.
Expected: `HEADS: 1` and it is `w1a000roledesc01`.

- [ ] **Step 5: Apply the migration in the container**

```bash
docker compose exec api alembic upgrade head
```

Expected: no error, and `alembic heads` inside the container reports a single head. If the container is not running, `docker compose up -d api` first.

- [ ] **Step 6: Verify the columns exist**

```bash
docker compose exec db psql -U postgres -d hokimiyat -c "\d users" | grep role_description
```

Expected two rows: `role_description | text |` and `role_description_self | text |`.

- [ ] **Step 7: Commit**

```bash
git add backend/app/domains/users/models.py backend/alembic/versions/w1a000roledesc01_user_role_description.py
git commit -m "feat(users): add role_description columns, merge alembic heads"
```

---

### Task 2: Admin create + edit API

**Files:**
- Modify: `backend/app/domains/users/schemas.py` (`UserCreate` ~line 21, `UserUpdate` ~line 44, `UserOut` ~line 103)
- Modify: `backend/app/domains/users/api.py` (`create_user` ~line 308, `update_user` ~line 342)
- Create: `backend/tests/test_user_role_description.py`

**Interfaces:**
- Consumes: `User.role_description`, `User.role_description_self` (Task 1).
- Produces:
  - `UserCreate.role_description: str` (required, non-blank)
  - `UserUpdate.role_description: Optional[str]`, `UserUpdate.role_description_self: Optional[str]`
  - `UserOut.role_description: Optional[str]`, `UserOut.role_description_self: Optional[str]`

> [!warning] `exclude_none=True` would silently swallow the admin clear
> `update_user` currently does `body.model_dump(exclude_none=True)`. That drops an
> explicit `null`, so "admin clears `role_description_self`" would no-op. Step 5
> switches to `exclude_unset=True` for that one field specifically, leaving the
> existing `exclude_none` behaviour intact for every other field (changing it
> globally would let a stray `null` wipe `role` or `department_id`).

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_user_role_description.py`. These are pure-schema tests — no DB, no HTTP — so they run fast and stay isolated:

```python
"""Role-description ownership rules — schema-level enforcement.

Write access is enforced by the Pydantic whitelists, exactly as it already is
for role/level/department_id, so these tests assert on the schemas rather than
booting the app. See docs/superpowers/specs/2026-07-30-user-role-description-design.md
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.domains.users.schemas import ProfileSelfUpdate, UserCreate, UserUpdate


def _create_payload(**over):
    base = {
        "username": "yangi.user",
        "email": "yangi@example.com",
        "full_name": "Yangi Foydalanuvchi",
        "password": "parol1234",
        "role_description": "Byudjet rejalashtirish",
    }
    base.update(over)
    return base


def test_create_requires_role_description():
    with pytest.raises(ValidationError):
        UserCreate(**{k: v for k, v in _create_payload().items() if k != "role_description"})


def test_create_rejects_blank_role_description():
    with pytest.raises(ValidationError):
        UserCreate(**_create_payload(role_description="   "))


def test_create_strips_role_description():
    u = UserCreate(**_create_payload(role_description="  Byudjet  "))
    assert u.role_description == "Byudjet"


def test_create_rejects_over_2000_chars():
    with pytest.raises(ValidationError):
        UserCreate(**_create_payload(role_description="x" * 2001))


def test_create_ignores_self_column():
    """The user-owned column is not settable through admin create."""
    assert not hasattr(
        UserCreate(**_create_payload(role_description_self="qo'shimcha")),
        "role_description_self",
    )


def test_update_rejects_blank_role_description():
    """Non-wiping: an admin may change it but never blank it."""
    with pytest.raises(ValidationError):
        UserUpdate(role_description="  ")


def test_update_accepts_role_description_change():
    assert UserUpdate(role_description="Yangi vazifa").role_description == "Yangi vazifa"


def test_update_may_clear_self_column():
    """Admin clear must survive as an explicit None in the dumped payload."""
    body = UserUpdate(role_description_self=None)
    assert "role_description_self" in body.model_dump(exclude_unset=True)
    assert body.model_dump(exclude_unset=True)["role_description_self"] is None


def test_self_update_has_no_admin_column():
    """A user can never reach the admin-owned column."""
    assert "role_description" not in ProfileSelfUpdate.model_fields
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_user_role_description.py -v
```

Expected: FAIL. `test_create_requires_role_description` fails because the field does not exist yet (`UserCreate` accepts the payload without it); the `ValidationError` assertions fail with "DID NOT RAISE".

- [ ] **Step 3: Add the schema fields**

In `backend/app/domains/users/schemas.py`, add to `UserCreate` after `level` (~line 29):

```python
    # Admin-owned role description — REQUIRED at account creation. What this
    # person is responsible for; fed to the AI executor-selection paths.
    role_description: str = Field(min_length=1, max_length=2000)
```

and add this validator to `UserCreate` (alongside `_normalize_username`):

```python
    @field_validator("role_description")
    @classmethod
    def _require_non_blank_role_description(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("role_description must not be blank")
        return v
```

Add to `UserUpdate` after `level` (~line 50):

```python
    # Admin-owned: may be changed, never blanked (see validator below).
    role_description: Optional[str] = Field(default=None, max_length=2000)
    # User-owned: an admin may set OR clear it. Passing an explicit null
    # clears; it stays user-owned afterwards (no ownership flip).
    role_description_self: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("role_description")
    @classmethod
    def _no_blank_role_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("role_description must not be blank")
        return v
```

Add to `UserOut` after `address_line` (~line 131):

```python
    role_description: Optional[str] = None
    role_description_self: Optional[str] = None
```

`Field`, `field_validator` and `Optional` are already imported in this file.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_user_role_description.py -v
```

Expected: 9 passed. `UserOut` needs no code change to expose the fields — every call site already uses `from_user()`, which calls `model_validate` on the ORM row.

- [ ] **Step 5: Wire the create handler**

In `backend/app/domains/users/api.py::create_user` (~line 323), add to the `User(...)` constructor after `level=body.level,`:

```python
        role_description=body.role_description,
```

- [ ] **Step 6: Wire the edit handler**

In `backend/app/domains/users/api.py::update_user`, replace the payload line (~line 356):

```python
    payload = body.model_dump(exclude_none=True)
```

with:

```python
    # exclude_none would drop an explicit null, but an admin clearing the
    # user-owned description sends exactly that. Take that one field from an
    # exclude_unset dump; every other field keeps exclude_none semantics so a
    # stray null cannot wipe role/department_id.
    payload = body.model_dump(exclude_none=True)
    unset_aware = body.model_dump(exclude_unset=True)
    if "role_description_self" in unset_aware:
        payload["role_description_self"] = unset_aware["role_description_self"]
```

The existing `for field, value in payload.items(): setattr(user, field, value)` loop then applies both columns with no further change.

- [ ] **Step 7: Verify the handlers import cleanly**

```bash
cd backend && python -c "from app.domains.users import api; print('ok')"
```

Expected: `ok`.

- [ ] **Step 8: Commit**

```bash
git add backend/app/domains/users/schemas.py backend/app/domains/users/api.py backend/tests/test_user_role_description.py
git commit -m "feat(users): admin role_description required on create, non-wiping on edit"
```

---

### Task 3: Self-service API

**Files:**
- Modify: `backend/app/domains/users/schemas.py` (`ProfileSelfUpdate` ~line 86)
- Modify: `backend/tests/test_user_role_description.py` (add cases)

**Interfaces:**
- Consumes: `User.role_description_self` (Task 1).
- Produces: `ProfileSelfUpdate.role_description_self: Optional[str]`.

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_user_role_description.py`:

```python
def test_self_update_accepts_self_column():
    body = ProfileSelfUpdate(role_description_self="Tender komissiyasi a'zosi")
    assert body.role_description_self == "Tender komissiyasi a'zosi"


def test_self_update_may_clear_self_column():
    body = ProfileSelfUpdate(role_description_self=None)
    assert "role_description_self" in body.model_dump(exclude_unset=True)
    assert body.model_dump(exclude_unset=True)["role_description_self"] is None


def test_self_update_rejects_over_2000_chars():
    with pytest.raises(ValidationError):
        ProfileSelfUpdate(role_description_self="x" * 2001)
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_user_role_description.py -v -k self_update
```

Expected: `test_self_update_accepts_self_column` fails with `AttributeError` / no such field. `test_self_update_has_no_admin_column` (from Task 2) still passes.

- [ ] **Step 3: Add the field to the whitelist**

In `backend/app/domains/users/schemas.py`, add to `ProfileSelfUpdate` after `address_line` (~line 100):

```python
    # User-owned role description. The admin-owned `role_description` is
    # deliberately absent — this whitelist IS the enforcement, same as for
    # role/level/department_id above.
    role_description_self: Optional[str] = Field(default=None, max_length=2000)
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_user_role_description.py -v
```

Expected: 12 passed.

`update_my_profile` needs **no handler change**: it already does `body.model_dump(exclude_unset=True)` and applies every provided key, so both set and clear work.

- [ ] **Step 5: Commit**

```bash
git add backend/app/domains/users/schemas.py backend/tests/test_user_role_description.py
git commit -m "feat(users): allow self-edit of role_description_self"
```

---

### Task 4: Virtual Office prompt injection

**Files:**
- Modify: `backend/app/domains/virtual_office/membership.py` (`_member_dict` ~line 29)
- Modify: `backend/app/domains/virtual_office/service.py` (`member_payload` ~line 141)
- Modify: `backend/app/domains/virtual_office/gemini.py` (`_format_members` ~line 99, `_assignment_rule` ~line 112)
- Create: `backend/tests/test_vo_member_prompt.py`

**Interfaces:**
- Consumes: `User.role_description`, `User.role_description_self` (Task 1).
- Produces: member dicts carrying `role_description` and `role_description_self` string keys; `_format_members(members: list[dict]) -> tuple[str, str | None]` unchanged in signature.

> [!warning] Two member-dict builders must stay in sync
> `membership._member_dict` and the inline `member_payload` in `service.py` both
> feed the same prompt. Updating only one makes the web-VO and Telegram paths
> show the model different data.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_vo_member_prompt.py`:

```python
"""Role descriptions rendered into the VO Gemini member list.

Pure string-formatting tests against _format_members — no Gemini call, no DB.
"""
from __future__ import annotations

from app.domains.virtual_office.gemini import _format_members

_BASE = {
    "id": "11111111-1111-1111-1111-111111111111",
    "full_name": "Ali Valiyev",
    "role": "boshliq",
    "level": 3,
    "department_name": "Moliya",
}


def _member(**over):
    m = dict(_BASE)
    m.update(over)
    return m


def test_renders_both_labels():
    text, fallback = _format_members(
        [_member(role_description="Byudjet rejalashtirish",
                 role_description_self="Tender komissiyasi a'zosi")]
    )
    assert "Vazifasi: Byudjet rejalashtirish" in text
    assert "Qo'shimcha: Tender komissiyasi a'zosi" in text
    assert fallback == _BASE["id"]


def test_omits_missing_admin_label():
    text, _ = _format_members([_member(role_description_self="Qo'shimcha ish")])
    assert "Vazifasi:" not in text
    assert "Qo'shimcha: Qo'shimcha ish" in text


def test_omits_blank_labels():
    text, _ = _format_members([_member(role_description="  ", role_description_self=None)])
    assert "Vazifasi:" not in text
    assert "Qo'shimcha:" not in text
    # The pre-existing fields must survive untouched.
    assert "Ali Valiyev" in text
    assert "Daraja: 3" in text


def test_truncates_at_300_chars():
    text, _ = _format_members([_member(role_description="x" * 400)])
    assert "x" * 300 + "…" in text
    assert "x" * 301 not in text


def test_no_members_returns_empty():
    assert _format_members([]) == ("", None)
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_vo_member_prompt.py -v
```

Expected: `test_renders_both_labels`, `test_omits_missing_admin_label`, `test_truncates_at_300_chars` FAIL (labels absent from output). `test_omits_blank_labels` and `test_no_members_returns_empty` pass already.

- [ ] **Step 3: Render the labels**

In `backend/app/domains/virtual_office/gemini.py`, replace `_format_members` (~line 99) entirely:

```python
_DESC_MAX = 300  # prompt-size guard; the DB cap is 2000


def _clip(v: str | None) -> str:
    """Trim + truncate one description for the prompt."""
    v = (v or "").strip()
    if len(v) > _DESC_MAX:
        return v[:_DESC_MAX] + "…"
    return v


def _member_line(m: dict) -> str:
    """Bitta a'zo satri — vazifa tavsiflari bo'lsa qo'shiladi.

    `Vazifasi` = admin yozgan, `Qo'shimcha` = foydalanuvchi o'zi yozgan.
    Ikkalasi ham alohida yorliq bilan beriladi (proveniyans modelga ko'rinadi).
    """
    line = (
        f"- ID: {m['id']} | {m['full_name']} ({m.get('role', '')})"
        f" | Bo'lim: {m.get('department_name') or '—'} | Daraja: {m.get('level', '')}"
    )
    admin_desc = _clip(m.get("role_description"))
    if admin_desc:
        line += f" | Vazifasi: {admin_desc}"
    self_desc = _clip(m.get("role_description_self"))
    if self_desc:
        line += f" | Qo'shimcha: {self_desc}"
    return line


def _format_members(members: list[dict]) -> tuple[str, str | None]:
    """A'zolar ro'yxati matni + zaxira (fallback) a'zo id."""
    if not members:
        return "", None
    return "\n".join(_member_line(m) for m in members), members[0]["id"]
```

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_vo_member_prompt.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Tell the model to use the descriptions**

Still in `gemini.py::_assignment_rule` (~line 112), the function returns two strings (one per office scope). Append this sentence to **both** return values — without it the extra text is decoration the model may ignore.

Add this module-level constant just above `_assignment_rule`:

```python
_DESC_RULE = (
    " Agar nutqda ism aytilmagan bo'lsa, a'zoning `Vazifasi` (rahbariyat "
    "belgilagan mas'uliyat) va `Qo'shimcha` (a'zo o'zi qo'shgan) tavsiflarini "
    "topshiriq mazmuni bilan solishtirib, eng mos bajaruvchini tanlang."
)
```

Then append `+ _DESC_RULE` to each of the two `return` statements in `_assignment_rule` — the `scope == "top"` branch and the department-head fallback.

- [ ] **Step 6: Populate the dicts — builder 1**

In `backend/app/domains/virtual_office/membership.py::_member_dict` (~line 29), add before the `has_department_view` key:

```python
        # AI executor selection — see gemini._member_line.
        "role_description": u.role_description,
        "role_description_self": u.role_description_self,
```

- [ ] **Step 7: Populate the dicts — builder 2**

In `backend/app/domains/virtual_office/service.py`, in the `member_payload` list comprehension (~line 141), add after `"department_name": dept_names.get(m.department_id),`:

```python
            # Must mirror membership._member_dict — both feed the same prompt.
            "role_description": m.role_description,
            "role_description_self": m.role_description_self,
```

- [ ] **Step 8: Verify both modules import and the wiring is complete**

```bash
cd backend && python -c "
from app.domains.virtual_office import membership, service, gemini
import inspect
for mod, name in ((membership, '_member_dict'), (service, 'run_audio')):
    src = inspect.getsource(getattr(mod, name))
    assert 'role_description_self' in src, name
print('both builders wired')
"
```

Expected: `both builders wired`.

- [ ] **Step 9: Commit**

```bash
git add backend/app/domains/virtual_office/gemini.py backend/app/domains/virtual_office/membership.py backend/app/domains/virtual_office/service.py backend/tests/test_vo_member_prompt.py
git commit -m "feat(virtual-office): inject role descriptions into Gemini member list"
```

---

### Task 5: `_resolve_assignees` description matching

**Files:**
- Modify: `backend/app/celery/tasks/ai_task_agent_worker.py` (`_resolve_assignees` ~line 108)
- Create: `backend/tests/test_resolve_assignees_role_description.py`

**Interfaces:**
- Consumes: `User.role_description`, `User.role_description_self` (Task 1).
- Produces: `_resolve_assignees(db, assignee_role, creator_id, assignee_name=None) -> list[uuid.UUID]` — signature unchanged, resolution order extended.

**Background:** this one function serves BOTH remaining AI paths — meeting-audio candidate approval (`audio/api.py::approve_candidate` imports it) and the Kafka task-agent worker. Neither passes a member list to Gemini; Gemini emits a free-text `assignee_role`, resolved here in Python. So there is nothing to inject — the matcher changes instead.

New order (step 3 is new):

```
0. assignee_name → pg_trgm on full_name          (unchanged)
1. assignee_role → Role enum exact               (unchanged)
2. assignee_role → Department.name exact         (unchanged)
3. assignee_role → pg_trgm on role_description   ← NEW
                   + role_description_self
4. fallback      → creator_id                    (unchanged)
```

Step 3 sits *after* both exact matches, so it can only fire where the code previously fell through to `creator_id` — it cannot regress a currently-correct resolution.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/test_resolve_assignees_role_description.py`. `_resolve_assignees` takes `db: Any` and only calls `db.execute(...)`, so a fake is enough — no Postgres needed, which keeps this test isolated per the project's test rules:

```python
"""_resolve_assignees step 3 — pg_trgm match against role descriptions.

_resolve_assignees is typed `db: Any` and only ever calls `db.execute()`, so a
fake db that returns canned result objects exercises the resolution ORDER,
which is the actual logic under test. Real trgm scoring is Postgres's job.
"""
from __future__ import annotations

import uuid

import pytest

from app.celery.tasks.ai_task_agent_worker import _resolve_assignees

pytestmark = pytest.mark.asyncio

CREATOR = uuid.uuid4()


class _Row:
    """Stands in for a (User, score) row."""

    def __init__(self, uid, score):
        self._u = type("U", (), {"id": uid})()
        self._s = score

    def __iter__(self):
        return iter((self._u, self._s))

    def __getitem__(self, i):
        return (self._u, self._s)[i]


class _Result:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def first(self):
        return self._scalar

    def scalar_one_or_none(self):
        return self._scalar


class _FakeDb:
    """Returns queued results in order, one per execute() call."""

    def __init__(self, results):
        self._results = list(results)
        self.calls = 0

    async def execute(self, *_a, **_kw):
        self.calls += 1
        if self._results:
            return self._results.pop(0)
        return _Result()


async def test_description_match_resolves_assignee():
    """Role enum + Department both miss → description match wins."""
    target = uuid.uuid4()
    db = _FakeDb([
        _Result(),                            # 1. Role enum → miss
        _Result(),                            # 2. Department.name → miss
        _Result(rows=[_Row(target, 0.80)]),   # 3. description → single hit
    ])
    assert await _resolve_assignees(db, "moliya bo'limi boshlig'i", CREATOR) == [target]


async def test_ambiguous_description_falls_back_to_creator():
    """Two near-equal scores (delta <= 0.05) → no confident pick."""
    a, b = uuid.uuid4(), uuid.uuid4()
    db = _FakeDb([
        _Result(),
        _Result(),
        _Result(rows=[_Row(a, 0.70), _Row(b, 0.68)]),
    ])
    assert await _resolve_assignees(db, "noaniq rol", CREATOR) == [CREATOR]


async def test_clear_winner_among_two_description_matches():
    """Delta > 0.05 → top scorer wins."""
    a, b = uuid.uuid4(), uuid.uuid4()
    db = _FakeDb([
        _Result(),
        _Result(),
        _Result(rows=[_Row(a, 0.90), _Row(b, 0.50)]),
    ])
    assert await _resolve_assignees(db, "moliya", CREATOR) == [a]


async def test_no_description_match_falls_back_to_creator():
    db = _FakeDb([_Result(), _Result(), _Result(rows=[])])
    assert await _resolve_assignees(db, "umuman mos kelmaydi", CREATOR) == [CREATOR]


async def test_description_step_skipped_when_role_is_none():
    """No assignee_role at all → straight to the creator fallback."""
    db = _FakeDb([])
    assert await _resolve_assignees(db, None, CREATOR) == [CREATOR]
```

- [ ] **Step 2: Run the tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_resolve_assignees_role_description.py -v
```

Expected: `test_description_match_resolves_assignee` and `test_clear_winner_among_two_description_matches` FAIL — they return `[CREATOR]` because step 3 does not exist yet. The three fallback tests pass already (they assert today's behaviour).

- [ ] **Step 3: Add the description-match step**

In `backend/app/celery/tasks/ai_task_agent_worker.py::_resolve_assignees`, insert this block immediately **before** the final `return [creator_id]` fallback (i.e. after the `Department.name` lookup):

```python
    # 3. assignee_role → fuzzy match against the role descriptions. Gemini
    #    emits free text ("moliya bo'limi boshlig'i"), which is often neither a
    #    literal Role enum value nor a Department.name — before this step those
    #    landed on the creator. Same threshold/ambiguity logic as step 0.
    if assignee_role and assignee_role.strip():
        needle = assignee_role.strip()
        desc_expr = func.greatest(
            func.similarity(func.coalesce(User.role_description, ""), needle),
            func.similarity(func.coalesce(User.role_description_self, ""), needle),
        )
        rows = (
            await db.execute(
                select(User, desc_expr.label("score"))
                .where(
                    desc_expr > _SIMILARITY_THRESHOLD,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(desc_expr.desc())
                .limit(2)
            )
        ).all()

        if len(rows) == 1:
            logger.info(
                "Description-based assignee resolved: %r → user=%s (score=%.3f)",
                needle, rows[0][0].id, float(rows[0][1]),
            )
            return [rows[0][0].id]
        if len(rows) >= 2:
            top_score = float(rows[0][1])
            second_score = float(rows[1][1])
            if top_score - second_score > _AMBIGUITY_DELTA:
                logger.info(
                    "Description-based assignee resolved: %r → user=%s (score=%.3f, delta=%.3f)",
                    needle, rows[0][0].id, top_score, top_score - second_score,
                )
                return [rows[0][0].id]
            logger.info(
                "Description match ambiguous for %r (%.3f vs %.3f) — falling back",
                needle, top_score, second_score,
            )
```

`func`, `select`, `User`, `logger`, `_SIMILARITY_THRESHOLD` and `_AMBIGUITY_DELTA` are all already available in this function's scope — do not re-import or redefine them.

- [ ] **Step 4: Run the tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_resolve_assignees_role_description.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Verify no regression in the existing worker tests**

```bash
cd backend && python -m pytest tests/test_ai_task_agent_worker.py -v
```

Expected: same pass/fail set as before your change. If a test that passed now fails, step 3 is firing where an exact match should have won — check that the block sits AFTER the `Department.name` lookup, not before.

- [ ] **Step 6: Commit**

```bash
git add backend/app/celery/tasks/ai_task_agent_worker.py backend/tests/test_resolve_assignees_role_description.py
git commit -m "feat(ai): resolve assignee via role description before creator fallback"
```

---

### Task 6: Shared types + API client

**Files:**
- Modify: `shared/src/types/index.ts` (`User` ~line 97, `ProfileSelfUpdate` ~line 136)
- Modify: `shared/src/api/index.ts` (`usersApi.create` ~line 336, `update` ~line 346, `updateMe` ~line 370)

**Interfaces:**
- Consumes: the `UserOut` / `UserCreate` / `UserUpdate` / `ProfileSelfUpdate` field names from Tasks 2–3.
- Produces:
  - `User.role_description?: string | null`, `User.role_description_self?: string | null`
  - `ProfileSelfUpdate.role_description_self?: string | null`
  - `usersApi.create({ ..., role_description: string })` — **required** in the type
  - `usersApi.update(id, { ..., role_description?: string, role_description_self?: string | null })`
  - `usersApi.updateMe({ ..., role_description_self?: string | null })`

- [ ] **Step 1: Extend the `User` interface**

In `shared/src/types/index.ts`, add after `address_line?: string | null;` (~line 97, inside `User`):

```ts
  // Role descriptions — what this person is responsible for. Fed to the AI
  // executor-selection paths. `role_description` is admin-owned (read-only for
  // the user); `role_description_self` is user-owned and admin-editable.
  role_description?: string | null;
  role_description_self?: string | null;
```

- [ ] **Step 2: Extend `ProfileSelfUpdate`**

Add after `address_line?: string | null;` inside `ProfileSelfUpdate` (~line 144):

```ts
  role_description_self?: string | null;
```

Do NOT add `role_description` here — the backend whitelist rejects it and the type must mirror that.

- [ ] **Step 3: Extend the API client payload types**

In `shared/src/api/index.ts`:

`usersApi.create` (~line 336) — add to the params object, required (no `?`):

```ts
    role_description: string;
```

`usersApi.update` (~line 346) — add to the params object:

```ts
      role_description?: string;
      role_description_self?: string | null;
```

`usersApi.updateMe` (~line 370) — add to the params object:

```ts
    role_description_self?: string | null;
```

- [ ] **Step 4: Verify the shared package typechecks**

```bash
cd shared && npx tsc --noEmit -p tsconfig.json
```

Expected: no errors. If `tsconfig.json` is absent, run `cd frontend && npx tsc --noEmit` instead — it compiles the shared sources through the workspace alias, and will now report the admin form as missing the required `role_description`. That error is expected and Task 7 fixes it.

- [ ] **Step 5: Commit**

```bash
git add shared/src/types/index.ts shared/src/api/index.ts
git commit -m "feat(shared): role description types + api payloads"
```

---

### Task 7: Admin user form (web)

**Files:**
- Modify: `frontend/src/app/(app)/admin/users/page.tsx` (`CreateUserDialog` ~line 664, `EditUserDialog` ~line 895)

**Interfaces:**
- Consumes: `usersApi.create` / `usersApi.update` payload types (Task 6).
- Produces: no exports — leaf UI.

> [!warning] The submit-disabled condition is duplicated
> `CreateUserDialog` computes `canSubmit` (~line 724) but the submit `<Button>`
> re-inlines the same expression in its `disabled` prop (~line 884), leaving
> `canSubmit` dead. Step 4 fixes that by using `canSubmit` in the prop — update
> the condition in ONE place only, or the required field will not gate submit.

- [ ] **Step 1: Import the Textarea component**

At the top of `frontend/src/app/(app)/admin/users/page.tsx`, beside the existing `Input` import (~line 31):

```tsx
import { Textarea } from "@/components/ui/textarea";
```

- [ ] **Step 2: Add `role_description` to `CreateUserDialog` state**

In the `useState` initialiser (~line 675) add `role_description: "",` after `level: 9,`. Add the identical line to the `reset()` initialiser (~line 687) — both objects must carry the same keys or React state shape drifts on reset.

- [ ] **Step 3: Send it in the create mutation**

In the `usersApi.create({...})` call (~line 700), add after `level: form.level,`:

```tsx
        role_description: form.role_description.trim(),
```

- [ ] **Step 4: Gate submit on the required field**

Replace the `canSubmit` computation (~line 724) with:

```tsx
  const canSubmit =
    form.full_name.trim() &&
    /^[a-z0-9._-]{3,64}$/.test(form.username.trim().toLowerCase()) &&
    form.email.trim() &&
    form.password.length >= 8 &&
    form.role_description.trim() &&
    !create.isPending;
```

Then replace the submit button's inlined `disabled` expression (~line 884) with the variable, so the condition lives in one place:

```tsx
            disabled={!canSubmit}
```

- [ ] **Step 5: Add the textarea to `CreateUserDialog`**

Insert after the "Daraja" `<div className="space-y-1">…</div>` block and before `{err && …}` (~line 880):

```tsx
          <div className="space-y-1">
            <Label>Vazifa tavsifi *</Label>
            <Textarea
              value={form.role_description}
              rows={3}
              maxLength={2000}
              placeholder="Masalan: Byudjet rejalashtirish va moliyaviy hisobotlar"
              onChange={(e) =>
                setForm((f) => ({ ...f, role_description: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Majburiy. Bu tavsif AI topshiriq bajaruvchisini tanlashda
              ishlatiladi.
            </p>
          </div>
```

- [ ] **Step 6: Add both fields to `EditUserDialog`**

In the `useState` initialiser (~line 905) add after `level: 9,`:

```tsx
    role_description: "",
    role_description_self: "",
```

In the `useEffect` that seeds from `user` (~line 913) add after `level: user.level ?? 9,`:

```tsx
        role_description: user.role_description ?? "",
        role_description_self: user.role_description_self ?? "",
```

In the `usersApi.update({...})` call (~line 928) add after `level: form.level,`:

```tsx
        role_description: form.role_description.trim(),
        // Admin may clear the user-owned field — send explicit null, which the
        // backend keeps via its exclude_unset carve-out. It stays user-owned.
        role_description_self: form.role_description_self.trim() || null,
```

- [ ] **Step 7: Add the edit textareas**

In `EditUserDialog`'s form body, after the last existing field and before the error line, insert:

```tsx
          <div className="space-y-1">
            <Label>Vazifa tavsifi *</Label>
            <Textarea
              value={form.role_description}
              rows={3}
              maxLength={2000}
              onChange={(e) =>
                setForm((f) => ({ ...f, role_description: e.target.value }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Rahbariyat belgilagan mas&apos;uliyat. Bo&apos;sh qoldirib
              saqlanmaydi.
            </p>
          </div>
          <div className="space-y-1">
            <Label>Qo&apos;shimcha tavsif (foydalanuvchi kiritgan)</Label>
            <Textarea
              value={form.role_description_self}
              rows={2}
              maxLength={2000}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  role_description_self: e.target.value,
                }))
              }
            />
            <p className="text-muted-foreground text-xs">
              Foydalanuvchi o&apos;zi qo&apos;shgan. Tahrirlash va
              o&apos;chirish mumkin — egaligi foydalanuvchida qoladi.
            </p>
          </div>
```

Also disable the edit dialog's save button on a blank required field, mirroring the backend `422`. Add `disabled={!form.role_description.trim() || update.isPending}` to that dialog's submit `<Button>`.

- [ ] **Step 8: Verify the frontend typechecks and builds**

```bash
cd frontend && npx tsc --noEmit
```

Expected: no errors (the Task 6 "missing required `role_description`" error is now resolved).

- [ ] **Step 9: Commit**

```bash
git add "frontend/src/app/(app)/admin/users/page.tsx"
git commit -m "feat(admin-users): role description fields in create/edit dialogs"
```

---

### Task 8: Profile self-edit (web)

**Files:**
- Modify: `frontend/src/app/(app)/profile/page.tsx` (state ~line 73, seed effect ~line 85, `save` mutation ~line 101, form body ~line 352)

**Interfaces:**
- Consumes: `User.role_description`, `User.role_description_self`, `usersApi.updateMe` (Task 6).
- Produces: no exports — leaf UI.

- [ ] **Step 1: Import Textarea**

Beside the existing `Input` import in `frontend/src/app/(app)/profile/page.tsx`:

```tsx
import { Textarea } from "@/components/ui/textarea";
```

- [ ] **Step 2: Add the state**

After `const [addressLine, setAddressLine] = useState("");` (~line 73):

```tsx
  // User-owned role description. The admin-owned one is display-only.
  const [roleDescriptionSelf, setRoleDescriptionSelf] = useState("");
```

- [ ] **Step 3: Seed it from the loaded profile**

In the `useEffect` that seeds the form, after `setAddressLine(me.address_line ?? "");` (~line 85):

```tsx
    setRoleDescriptionSelf(me.role_description_self ?? "");
```

- [ ] **Step 4: Send it on save**

In the `usersApi.updateMe({...})` call (~line 101), after `address_line: addressLine.trim() || null,`:

```tsx
        role_description_self: roleDescriptionSelf.trim() || null,
```

- [ ] **Step 5: Render both fields**

After the district/address `<div className="grid grid-cols-1 sm:grid-cols-2 gap-4">…</div>` block and before `</CardContent>` (~line 360):

```tsx
          <div className="space-y-2">
            <Label>Vazifa tavsifi (rahbariyat belgilagan)</Label>
            <Textarea
              value={me.role_description ?? ""}
              rows={3}
              readOnly
              disabled
              className="bg-muted"
            />
            <p className="text-muted-foreground text-xs">
              Bu tavsifni faqat administrator o&apos;zgartiradi.
            </p>
          </div>

          <div className="space-y-2">
            <Label htmlFor="role_description_self">Qo&apos;shimcha vazifa tavsifi</Label>
            <Textarea
              id="role_description_self"
              value={roleDescriptionSelf}
              rows={3}
              maxLength={2000}
              placeholder="Masalan: Tender komissiyasi a'zosi"
              onChange={(e) => setRoleDescriptionSelf(e.target.value)}
            />
            <p className="text-muted-foreground text-xs">
              O&apos;zingiz qo&apos;shgan mas&apos;uliyatlar. AI topshiriq
              bajaruvchisini tanlashda hisobga oladi.
            </p>
          </div>
```

- [ ] **Step 6: Verify the frontend typechecks**

```bash
cd frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 7: Verify end-to-end in the running app**

```bash
docker compose up -d
```

Then, in the browser:
1. Admin → Foydalanuvchilar → "Yangi foydalanuvchi". Leave "Vazifa tavsifi" empty → the create button stays disabled. Fill it → create succeeds.
2. Edit that user, clear "Qo'shimcha tavsif", save → it clears (this is the `exclude_none` carve-out from Task 2, Step 6; if the value comes back, that change is missing).
3. Log in as that user → Profil. The admin text renders greyed out and read-only; the "Qo'shimcha" textarea saves and persists across a reload.

- [ ] **Step 8: Commit**

```bash
git add "frontend/src/app/(app)/profile/page.tsx"
git commit -m "feat(profile): self-edit role_description_self, show admin text read-only"
```

---

### Task 9: KB note + mobile follow-up issue

**Files:**
- Create: `docs/Users — Role Description.md`
- Modify: `CLAUDE.md` (the "Current notes" list under "Knowledge Base")

**Interfaces:**
- Consumes: everything above.
- Produces: no code.

- [ ] **Step 1: Write the KB note**

Create `docs/Users — Role Description.md` in Obsidian Flavored Markdown, per the project format rules (frontmatter, wikilinks, callouts):

```markdown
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
  A[VO web audio / chat / document] --> C[_format_members]
  B[Telegram voice] --> C
  C --> D[Gemini picks member_id]
  E[Meeting audio candidate approval] --> G[_resolve_assignees]
  F[AI task agent worker Kafka] --> G
  G --> H[assignee UUIDs]
```

**Prompt injection (VO).** `gemini._member_line` appends `Vazifasi:`
(admin-owned) and `Qo'shimcha:` (user-owned), each only when non-empty, each
clipped to 300 chars. `_assignment_rule` carries a sentence telling the model to
weigh them when no name is spoken. Two dict builders feed this prompt —
`membership._member_dict` and the inline `member_payload` in `service.py` — and
both must carry the keys or the web and Telegram paths diverge.

**Matcher (meeting audio + task agent).** These prompts contain no member list:
Gemini emits a free-text `assignee_role` and Python resolves it in
`_resolve_assignees`. Resolution order:

```
0. assignee_name → pg_trgm on full_name
1. assignee_role → Role enum exact
2. assignee_role → Department.name exact
3. assignee_role → pg_trgm on role_description + role_description_self   ← added
4. fallback      → creator_id
```

Step 3 is after both exact matches, so it can only fire where the code
previously fell through to the creator — it cannot regress a correct
resolution. Before it, a spoken role like "moliya bo'limi boshlig'i" that was
neither a literal `Role` value nor a `Department.name` assigned the task to the
**creator**.

The task-flow gate (`split_assignees`) still runs after resolution on every
path — see [[Task Flow — Assignment Rules]]. Descriptions influence *who the AI
picks*, never *who is permitted*.

## Migration

`w1a000roledesc01` — two nullable `TEXT` columns, no backfill. It is also a
multi-parent merge that closed the two alembic heads open at the time
(`b5c6d7e8f9a0`, `a3b4c5d6e7f8`), restoring the single-head invariant.

## Scope

Web only. Mobile (Kotlin profile edit + read display) is tracked separately.

## Related

- [[User Profile — Self-Service]]
- [[Task Flow — Assignment Rules]]
- [[Virtual Office — Async Flow & STT Optimization]]
- [[Audio System — Human Review Gate]]
```

- [ ] **Step 2: Register the note in CLAUDE.md**

Add to the "Current notes" bullet list under the Knowledge Base section:

```markdown
- `Users — Role Description.md` — two owned description columns, ownership rules, AI injection points
```

- [ ] **Step 3: File the mobile follow-up issue**

```bash
bd create "mobile: role description on Kotlin profile screen" \
  -t task -p 2 \
  -d "Web shipped role_description (admin-owned, read-only for user) and role_description_self (user-editable) — see docs/Users — Role Description.md. Mobile needs: User model fields, ProfileSelfUpdate payload gains role_description_self, profile edit screen textarea for the self field, admin text rendered read-only. Backend needs no change."
```

- [ ] **Step 4: Commit**

```bash
git add "docs/Users — Role Description.md" CLAUDE.md
git commit -m "docs(kb): users role description note"
```

- [ ] **Step 5: Run the full session-close protocol**

Per `CLAUDE.md`, work is not complete until pushed:

```bash
cd backend && python -m pytest tests/test_user_role_description.py tests/test_vo_member_prompt.py tests/test_resolve_assignees_role_description.py -v
```

Expected: 22 passed. Then:

```bash
git pull --rebase
bd dolt push
git push
git status   # MUST show "up to date with origin"
```

If `git push` fails without a TTY, use `git -c credential.helper=store push`.

---

## Verification Summary

| Spec requirement | Task |
|---|---|
| Two nullable TEXT columns, ownership = column identity | 1 |
| Single alembic head restored | 1 |
| `role_description` required non-blank on create | 2 |
| `role_description` non-wiping on admin edit | 2 |
| Admin may set/clear `role_description_self` | 2 |
| No ownership flip after admin edit | 2, 3 |
| User may set/clear `role_description_self` only | 3 |
| User cannot reach `role_description` | 3 |
| 2000-char cap per column | 2, 3 |
| Both fields on `UserOut` | 2 |
| VO prompt: separate `Vazifasi` / `Qo'shimcha` labels | 4 |
| 300-char prompt truncation | 4 |
| `_assignment_rule` instructs the model to weigh them | 4 |
| Both member-dict builders updated | 4 |
| `_resolve_assignees` step 3 with existing threshold/ambiguity constants | 5 |
| Step 3 ordered after exact matches (no regression) | 5 |
| Legacy NULL rows behave as today | 4 (blank-label test), 5 (fallback tests) |
| Shared types + API payloads | 6 |
| Admin form: required field, both columns editable | 7 |
| Self-profile: self column editable, admin column read-only | 8 |
| Mobile deferred to its own issue | 9 |
| KB note | 9 |
