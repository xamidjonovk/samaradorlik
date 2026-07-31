# Staff Monitoring Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a `staff:view`-gated sidebar module showing a department hierarchy of expandable blocks, each carrying a weighted-KPI activity heatmap, so department heads can see how their staff actually use the system.

**Architecture:** A new backend domain `app/domains/staff/` copying the reference module `app/domains/calendar/` (models + schemas + service + api). Hierarchy comes from a new `User.manager_id` self-FK layered over the existing `Department.parent_id` tree. Activity comes from a weighted aggregation over the existing `audit_logs` table, joined against a new seeded `activity_weights` table so unknown actions score zero. The frontend adds one `NAV` entry and one page tree; permission gating is entirely inherited from existing machinery.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 async + Alembic + Postgres (backend); Next.js App Router + react-query + Tailwind (frontend); pytest-asyncio + httpx ASGITransport (tests).

**Spec:** `docs/superpowers/specs/2026-07-31-staff-monitoring-module-design.md`

## Global Constraints

- **Alembic must have exactly one head.** All new migrations chain off the current tip `zz01merge_roledesc_form`. A second head breaks `alembic upgrade head` in `scripts/init_db.py`, which every service gates on via `db-init: service_completed_successfully`.
- **Business logic in `service.py`, SQL in service/repository, no logic in `api.py`.** Project rule.
- **DB schema changes only via migration.** Never edit tables directly.
- **Uzbek user-facing text.** Labels in the UI and `label_uz` on seeded rows.
- **Non-interactive shell flags only** (`cp -f`, `rm -f`, `apt-get -y`) — interactive prompts freeze the agent.
- **Verification gate:** `bash .claude/verify.sh` must PASS before any task is considered done. Do not modify that script.
- **Single-test invocation:** `docker compose exec api pytest backend/tests/<file>.py::<test> -v`
- **Permission key is `staff:view`, category `staff`, seeded with ZERO `role_permissions` rows** — default-deny is a deliberate spec decision (#8), not an oversight. Do not "helpfully" grant it to any role.
- **Unknown audit actions must score 0.** Implemented via INNER JOIN against `activity_weights`. Do not add a blocklist.

---

### Task 1: Permission key + catalog seed

Registers `staff:view` end to end so the module can be gated before it exists. Ships the enum member, the catalog row, and zero role grants.

**Files:**
- Modify: `backend/app/shared/core/rbac.py` (Permission enum, after `ORG_TREE_VIEW` ~line 79)
- Create: `backend/alembic/versions/aa01staff01_staff_permission.py`
- Test: `backend/tests/test_staff_permission.py`

**Interfaces:**
- Consumes: nothing (first task)
- Produces: `Permission.STAFF_VIEW` (value `"staff:view"`), consumed by Tasks 5, 6, 7

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_permission.py`:

```python
"""staff:view permission registration.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_permission.py -v
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.shared.core.rbac import Permission
from app.shared.db.session import AsyncSessionLocal
from app.domains.permissions.models import PermissionCatalog, RolePermission

pytestmark = pytest.mark.asyncio


async def test_staff_view_in_permission_enum():
    assert Permission.STAFF_VIEW.value == "staff:view"


async def test_staff_view_seeded_in_catalog():
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(
                select(PermissionCatalog).where(PermissionCatalog.key == "staff:view")
            )
        ).scalar_one_or_none()
    assert row is not None, "staff:view missing from permissions catalog"
    assert row.category == "staff"
    assert row.label_uz


async def test_staff_view_granted_to_no_role():
    """Spec decision #8 — default-deny. No role may inherit this key."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(RolePermission).where(RolePermission.permission_key == "staff:view")
            )
        ).scalars().all()
    assert rows == [], f"staff:view must not be role-granted, found {rows}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_permission.py -v`
Expected: FAIL — `AttributeError: STAFF_VIEW` on the enum test.

- [ ] **Step 3: Add the enum member**

In `backend/app/shared/core/rbac.py`, immediately after the `ORG_TREE_VIEW` line:

```python
    # Staff monitoring (xodimlar nazorati — bo'lim → rahbar → xodim faolligi)
    STAFF_VIEW = "staff:view"  # view staff activity heatmaps; default-deny, per-user grant only
```

- [ ] **Step 4: Write the migration**

Create `backend/alembic/versions/aa01staff01_staff_permission.py`:

```python
"""seed staff:view permission

Registers the staff monitoring module's permission key. Deliberately seeds
NO role_permissions rows: the module is default-deny and must be granted
per-user via the admin permission manager (spec decision #8). Super admin
still reaches it through the enum floor in permissions/service.py.

Revision ID: aa01staff01
Revises: zz01merge_roledesc_form
Create Date: 2026-07-31
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "aa01staff01"
down_revision = "zz01merge_roledesc_form"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
            VALUES (
                'staff:view', 'staff',
                'Xodimlar nazoratini ko''rish',
                'Просмотр мониторинга сотрудников',
                'View staff monitoring',
                'Bo''lim xodimlarining faollik ko''rsatkichlarini ko''rish',
                false
            )
            ON CONFLICT (key) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM role_permissions WHERE permission_key = 'staff:view'"))
    op.execute(sa.text("DELETE FROM user_permission_overrides WHERE permission_key = 'staff:view'"))
    op.execute(sa.text("DELETE FROM permissions WHERE key = 'staff:view'"))
```

- [ ] **Step 5: Apply the migration and confirm a single head**

```bash
docker compose exec api alembic upgrade head
docker compose exec api alembic heads
```
Expected: `alembic heads` prints exactly ONE revision (`aa01staff01`). If it prints two, stop and fix the lineage before continuing.

- [ ] **Step 6: Run tests to verify they pass**

Run: `docker compose exec api pytest backend/tests/test_staff_permission.py -v`
Expected: 3 passed.

- [ ] **Step 7: Commit**

```bash
git add backend/app/shared/core/rbac.py backend/alembic/versions/aa01staff01_staff_permission.py backend/tests/test_staff_permission.py
git commit -m "feat(staff): register staff:view permission, default-deny"
```

---

### Task 2: `User.manager_id` + cycle-safe assignment

Adds the user-to-user reporting relation the spec identified as the core missing primitive, with the two guards that keep it sane.

**Files:**
- Modify: `backend/app/domains/users/models.py` (after `department_id`, ~line 86)
- Create: `backend/app/domains/staff/__init__.py`
- Create: `backend/app/domains/staff/service.py`
- Create: `backend/alembic/versions/aa01staff02_user_manager_id.py`
- Test: `backend/tests/test_staff_manager.py`

**Interfaces:**
- Consumes: nothing from Task 1
- Produces:
  - `User.manager_id: Mapped[uuid.UUID | None]`
  - `async def assign_manager(db: AsyncSession, user_id: UUID, manager_id: UUID | None) -> User` — raises `ValueError` on cycle or cross-department; consumed by Task 6
  - `class ManagerAssignmentError(ValueError)` — consumed by Task 6

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_manager.py`:

```python
"""User.manager_id assignment guards.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_manager.py -v
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import ManagerAssignmentError, assign_manager

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def org():
    """One department with three users, plus a second department with one."""
    dept_id, other_id = uuid.uuid4(), uuid.uuid4()
    top_id, mid_id, low_id, outsider_id = (uuid.uuid4() for _ in range(4))

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=dept_id, name=f"SM_A_{dept_id.hex[:4]}", code=f"SA{dept_id.hex[:4]}"),
            Department(id=other_id, name=f"SM_B_{other_id.hex[:4]}", code=f"SB{other_id.hex[:4]}"),
        ])
        await db.flush()
        for uid, dept in (
            (top_id, dept_id), (mid_id, dept_id), (low_id, dept_id), (outsider_id, other_id),
        ):
            db.add(User(
                id=uid, username=f"sm_{uid.hex[:8]}", full_name=f"SM {uid.hex[:4]}",
                hashed_password="x", role=Role.XODIM, department_id=dept,
            ))
        await db.commit()

    yield {"dept": dept_id, "other": other_id, "top": top_id, "mid": mid_id, "low": low_id, "outsider": outsider_id}

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id.in_([top_id, mid_id, low_id, outsider_id])))
        await db.execute(delete(Department).where(Department.id.in_([dept_id, other_id])))
        await db.commit()


async def test_assign_manager_sets_relation(org):
    async with AsyncSessionLocal() as db:
        user = await assign_manager(db, org["mid"], org["top"])
        await db.commit()
        assert user.manager_id == org["top"]


async def test_clear_manager_with_none(org):
    async with AsyncSessionLocal() as db:
        await assign_manager(db, org["mid"], org["top"])
        await db.commit()
    async with AsyncSessionLocal() as db:
        user = await assign_manager(db, org["mid"], None)
        await db.commit()
        assert user.manager_id is None


async def test_direct_self_reference_rejected(org):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["mid"], org["mid"])


async def test_indirect_cycle_rejected(org):
    """top <- mid <- low; making top report to low would close the loop."""
    async with AsyncSessionLocal() as db:
        await assign_manager(db, org["mid"], org["top"])
        await assign_manager(db, org["low"], org["mid"])
        await db.commit()
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["top"], org["low"])


async def test_cross_department_manager_rejected(org):
    async with AsyncSessionLocal() as db:
        with pytest.raises(ManagerAssignmentError):
            await assign_manager(db, org["mid"], org["outsider"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_manager.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.domains.staff'`.

- [ ] **Step 3: Add the model column**

In `backend/app/domains/users/models.py`, immediately after the `department_id` line:

```python
    # Reporting line WITHIN a department. NULL = reports to nobody inside the
    # dept, i.e. renders as a department-level head. Multiple heads per dept are
    # expressed as multiple members with manager_id IS NULL. Independent of
    # Department.head_id, which stays role-derived via users/head_sync.py.
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
```

- [ ] **Step 4: Write the migration**

Create `backend/alembic/versions/aa01staff02_user_manager_id.py`:

```python
"""add users.manager_id

Reporting line within a department. Nullable self-FK; SET NULL on delete so
removing a manager orphans their reports rather than cascading.

Revision ID: aa01staff02
Revises: aa01staff01
Create Date: 2026-07-31
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "aa01staff02"
down_revision = "aa01staff01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("manager_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_users_manager_id", "users", "users", ["manager_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_users_manager_id", "users", ["manager_id"])


def downgrade() -> None:
    op.drop_index("ix_users_manager_id", table_name="users")
    op.drop_constraint("fk_users_manager_id", "users", type_="foreignkey")
    op.drop_column("users", "manager_id")
```

- [ ] **Step 5: Write the service**

Create `backend/app/domains/staff/__init__.py` (empty file), then `backend/app/domains/staff/service.py`:

```python
"""Staff monitoring — hierarchy resolution and weighted activity aggregation.

Business logic lives here; api.py stays a thin transport layer.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User

# Depth ceiling for manager-chain walks. Guards against a pre-existing cycle in
# data written before the guard shipped, which would otherwise spin forever.
MAX_CHAIN_DEPTH = 64


class ManagerAssignmentError(ValueError):
    """Raised when a manager assignment would create a cycle or cross departments."""


async def assign_manager(
    db: AsyncSession, user_id: uuid.UUID, manager_id: uuid.UUID | None
) -> User:
    """Point `user_id` at `manager_id`. Pass None to clear.

    Rejects self-reference, indirect cycles, and cross-department managers.
    Flushes but does not commit — the caller owns the transaction.
    """
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise ManagerAssignmentError(f"user {user_id} not found")

    if manager_id is None:
        user.manager_id = None
        await db.flush()
        return user

    if manager_id == user_id:
        raise ManagerAssignmentError("a user cannot manage themselves")

    manager = (await db.execute(select(User).where(User.id == manager_id))).scalar_one_or_none()
    if manager is None:
        raise ManagerAssignmentError(f"manager {manager_id} not found")

    if manager.department_id != user.department_id:
        raise ManagerAssignmentError("manager must belong to the same department")

    # Walk upward from the prospective manager. If we reach `user`, the edge
    # would close a loop.
    cursor: uuid.UUID | None = manager.manager_id
    for _ in range(MAX_CHAIN_DEPTH):
        if cursor is None:
            break
        if cursor == user_id:
            raise ManagerAssignmentError("assignment would create a reporting cycle")
        cursor = (
            await db.execute(select(User.manager_id).where(User.id == cursor))
        ).scalar_one_or_none()
    else:
        raise ManagerAssignmentError("reporting chain exceeds maximum depth")

    user.manager_id = manager_id
    await db.flush()
    return user
```

- [ ] **Step 6: Apply migration and run tests**

```bash
docker compose exec api alembic upgrade head
docker compose exec api alembic heads
docker compose exec api pytest backend/tests/test_staff_manager.py -v
```
Expected: one head; 5 passed.

- [ ] **Step 7: Commit**

```bash
git add backend/app/domains/users/models.py backend/app/domains/staff/ backend/alembic/versions/aa01staff02_user_manager_id.py backend/tests/test_staff_manager.py
git commit -m "feat(staff): add User.manager_id with cycle and department guards"
```

---

### Task 3: `activity_weights` table + login audit emission

Creates the weight table that makes scoring tunable and unknown actions free to ignore, and starts recording logins as events rather than a single overwritten timestamp.

**Files:**
- Create: `backend/app/domains/staff/models.py`
- Modify: `backend/app/domains/auth/api.py` (3 login sites: ~line 174, ~line 249, ~line 309)
- Create: `backend/alembic/versions/aa01staff03_activity_weights.py`
- Test: `backend/tests/test_staff_weights.py`

**Interfaces:**
- Consumes: nothing from Tasks 1-2
- Produces: `ActivityWeight` model (`action`, `category`, `weight`, `label_uz`, `is_active`); audit rows with `entity_type="auth"`, `action="login"`. Both consumed by Task 4.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_weights.py`:

```python
"""activity_weights seed + login audit emission.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_weights.py -v
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.shared.db.session import AsyncSessionLocal
from app.domains.staff.models import ActivityWeight

pytestmark = pytest.mark.asyncio


async def test_weights_seeded():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight))).scalars().all()
    assert rows, "activity_weights is empty — seed migration did not run"
    by_action = {r.action: r for r in rows}
    assert "login" in by_action
    assert by_action["login"].category == "auth"
    assert "status_changed" in by_action
    assert by_action["status_changed"].category == "task"


async def test_completed_task_outweighs_login():
    """The whole point of weighting: a login is not worth a task action."""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight))).scalars().all()
    by_action = {r.action: r.weight for r in rows}
    assert by_action["response_submitted"] > by_action["login"]


async def test_system_generated_actions_not_seeded():
    """*_auto / ai_created must have NO row, so the inner join drops them."""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight.action))).scalars().all()
    for noise in ("flag_delayed_auto", "flag_escalated_auto", "flag_at_risk_unstarted_auto", "ai_created", "auto_created"):
        assert noise not in rows, f"{noise} must not be weighted"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_weights.py -v`
Expected: FAIL — `ModuleNotFoundError` on `app.domains.staff.models`.

- [ ] **Step 3: Write the model**

Create `backend/app/domains/staff/models.py`:

```python
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class ActivityWeight(Base):
    """Per-audit-action contribution to a user's daily activity score.

    An action ABSENT from this table scores nothing, because the aggregation
    query inner-joins against it. That is how system-generated noise
    (`*_auto`, `ai_created`, `auto_created`) is excluded without a blocklist.
    """

    __tablename__ = "activity_weights"

    action: Mapped[str] = mapped_column(String(50), primary_key=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)  # task | auth | other
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    label_uz: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 4: Write the migration**

Create `backend/alembic/versions/aa01staff03_activity_weights.py`:

```python
"""activity_weights table + seed, and the audit_logs heatmap index

Weights are seeded but intentionally have no admin UI: the right numbers are
unknowable before real data exists (spec decision #3). Tune with
`UPDATE activity_weights SET weight = N WHERE action = '...'`.

The composite (user_id, created_at) index is what makes a per-user time series
cheap; today user_id is not indexed at all.

Revision ID: aa01staff03
Revises: aa01staff02
Create Date: 2026-07-31
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "aa01staff03"
down_revision = "aa01staff02"
branch_labels = None
depends_on = None

# (action, category, weight, label_uz)
SEED = [
    ("login", "auth", 1, "Tizimga kirish"),
    ("created", "task", 8, "Topshiriq yaratildi"),
    ("updated", "task", 3, "Topshiriq tahrirlandi"),
    ("status_changed", "task", 5, "Holat o'zgartirildi"),
    ("assignee_status_changed", "task", 5, "Ijrochi holati o'zgardi"),
    ("assignees_updated", "task", 4, "Ijrochilar o'zgartirildi"),
    ("response_submitted", "task", 10, "Javob yuborildi"),
    ("assignee_reviewed", "task", 7, "Ijro ko'rib chiqildi"),
    ("approval_decided", "task", 7, "Tasdiq qarori"),
    ("file_uploaded", "task", 4, "Fayl yuklandi"),
    ("file_deleted", "task", 1, "Fayl o'chirildi"),
    ("cancelled", "task", 3, "Bekor qilindi"),
    ("resolved", "other", 8, "To'siq hal qilindi"),
    ("rejected", "other", 4, "Rad etildi"),
    ("approved", "other", 6, "Tasdiqlandi"),
    ("executor_removal_requested", "other", 3, "Ijrochini olib tashlash so'raldi"),
    ("password_changed", "auth", 1, "Parol o'zgartirildi"),
]


def upgrade() -> None:
    op.create_table(
        "activity_weights",
        sa.Column("action", sa.String(50), primary_key=True),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("label_uz", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.bulk_insert(
        sa.table(
            "activity_weights",
            sa.column("action", sa.String),
            sa.column("category", sa.String),
            sa.column("weight", sa.Integer),
            sa.column("label_uz", sa.String),
        ),
        [{"action": a, "category": c, "weight": w, "label_uz": l} for a, c, w, l in SEED],
    )
    op.create_index(
        "ix_audit_logs_user_created", "audit_logs", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_user_created", table_name="audit_logs")
    op.drop_table("activity_weights")
```

- [ ] **Step 5: Emit login audit events**

`backend/app/domains/auth/api.py` already imports `audit_publisher` and `AuditEvent` (used at the `password_changed` site ~line 309). Add an emission at each of the three places that stamp `last_login_at`.

At the first site (~line 174), replace:

```python
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
```

with:

```python
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(user.id),
            action="login",
            user_id=user.id,
            user_email=user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"method": "password"},
        ),
    )
    await db.commit()
```

At the second site (~line 249, the TOTP path), replace:

```python
    current_user.totp_enabled = True
    current_user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
```

with:

```python
    current_user.totp_enabled = True
    current_user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(current_user.id),
            action="login",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"method": "totp"},
        ),
    )
    await db.commit()
```

At the third site (~line 309, post-password-change), the existing `password_changed` event already fires and `password_changed` is seeded as an `auth` weight — add nothing there.

**If any of these three functions lacks a `request: Request` parameter,** add it (`from fastapi import Request` is already imported for the site at :309) and pass `ip_address=request.client.host if request.client else None`. If adding the parameter is not straightforward for a given endpoint, pass `ip_address=None` rather than restructuring the signature.

- [ ] **Step 6: Apply migration and run tests**

```bash
docker compose exec api alembic upgrade head
docker compose exec api alembic heads
docker compose exec api pytest backend/tests/test_staff_weights.py -v
```
Expected: one head; 3 passed.

- [ ] **Step 7: Verify login emission against a live request**

```bash
docker compose exec api python -c "
import asyncio
from sqlalchemy import select, desc
from app.shared.db.session import AsyncSessionLocal
from app.domains.audit.models import AuditLog
async def main():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(AuditLog).where(AuditLog.entity_type=='auth').order_by(desc(AuditLog.created_at)).limit(5)
        )).scalars().all()
        print(f'auth audit rows: {len(rows)}')
        for r in rows: print(r.action, r.user_id, r.created_at)
asyncio.run(main())
"
```
Log in through the UI or via `curl` to the login endpoint first, then run the above. Expected: at least one `login` row. Paste the real output into the commit discussion — this is the "API tegilsa: real javob" gate.

- [ ] **Step 8: Commit**

```bash
git add backend/app/domains/staff/models.py backend/app/domains/auth/api.py backend/alembic/versions/aa01staff03_activity_weights.py backend/tests/test_staff_weights.py
git commit -m "feat(staff): activity_weights table, login audit events, heatmap index"
```

---

### Task 4: Scope resolution + activity aggregation

The analytical core: who a viewer may see, and the weighted daily series for a set of users.

**Files:**
- Modify: `backend/app/domains/staff/service.py`
- Test: `backend/tests/test_staff_service.py`

**Interfaces:**
- Consumes: `ActivityWeight` (Task 3), `User.manager_id` (Task 2)
- Produces:
  - `async def resolve_scope(db, viewer: User) -> set[uuid.UUID]`
  - `async def activity_series(db, user_ids, date_from, date_to) -> list[DayPoint]`
  - `@dataclass DayPoint(user_id, day, score, count, category)`
  - All consumed by Tasks 5 and 6.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_service.py`:

```python
"""Scope resolution and weighted activity aggregation.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_service.py -v
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import activity_series, resolve_scope

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def tree():
    """parent dept (head=boss) -> child dept (member=worker); plus an unrelated dept."""
    parent_id, child_id, far_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    boss_id, worker_id, mid_id, far_user_id, admin_id = (uuid.uuid4() for _ in range(5))

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=parent_id, name=f"SS_P_{parent_id.hex[:4]}", code=f"SP{parent_id.hex[:4]}"),
            Department(id=child_id, name=f"SS_C_{child_id.hex[:4]}", code=f"SC{child_id.hex[:4]}", parent_id=parent_id),
            Department(id=far_id, name=f"SS_F_{far_id.hex[:4]}", code=f"SF{far_id.hex[:4]}"),
        ])
        await db.flush()
        db.add_all([
            User(id=boss_id, username=f"ss_b_{boss_id.hex[:6]}", full_name="Boss", hashed_password="x",
                 role=Role.BOLIM_BOSHLIGHI, department_id=parent_id),
            User(id=mid_id, username=f"ss_m_{mid_id.hex[:6]}", full_name="Mid", hashed_password="x",
                 role=Role.XODIM, department_id=parent_id),
            User(id=worker_id, username=f"ss_w_{worker_id.hex[:6]}", full_name="Worker", hashed_password="x",
                 role=Role.XODIM, department_id=child_id),
            User(id=far_user_id, username=f"ss_f_{far_user_id.hex[:6]}", full_name="Far", hashed_password="x",
                 role=Role.XODIM, department_id=far_id),
            User(id=admin_id, username=f"ss_a_{admin_id.hex[:6]}", full_name="Admin", hashed_password="x",
                 role=Role.SUPER_ADMIN, department_id=parent_id),
        ])
        await db.flush()
        parent = await db.get(Department, parent_id)
        parent.head_id = boss_id
        await db.commit()

    yield {"parent": parent_id, "child": child_id, "far": far_id,
           "boss": boss_id, "mid": mid_id, "worker": worker_id, "far_user": far_user_id, "admin": admin_id}

    async with AsyncSessionLocal() as db:
        ids = [boss_id, mid_id, worker_id, far_user_id, admin_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(ids)))
        for d in (parent_id, child_id, far_id):
            dept = await db.get(Department, d)
            if dept:
                dept.head_id = None
        await db.flush()
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.execute(delete(Department).where(Department.id.in_([parent_id, child_id, far_id])))
        await db.commit()


async def _user(db, uid):
    return await db.get(User, uid)


async def test_super_admin_scope_is_unbounded(tree):
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["admin"]))
    assert scope is None, "super_admin scope must be None (unbounded)"


async def test_dept_head_sees_own_subtree(tree):
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["boss"]))
    assert tree["boss"] in scope
    assert tree["mid"] in scope
    assert tree["worker"] in scope, "child-department members must be in the subtree"
    assert tree["far_user"] not in scope, "unrelated department must not leak"


async def test_plain_employee_sees_only_self(tree):
    """Spec decision #9 — measured staff see their own measure, nothing more."""
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["worker"]))
    assert scope == {tree["worker"]}


async def test_mid_manager_sees_own_reports(tree):
    """Has reports via manager_id but is not a dept head."""
    async with AsyncSessionLocal() as db:
        worker = await _user(db, tree["worker"])
        worker.manager_id = tree["mid"]
        await db.commit()
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["mid"]))
    assert scope == {tree["mid"], tree["worker"]}


async def test_activity_series_applies_weights(tree):
    """response_submitted (10) + login (1) on one day = 11."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="response_submitted",
                     user_id=tree["worker"], created_at=now),
            AuditLog(entity_type="auth", entity_id=str(tree["worker"]), action="login",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    async with AsyncSessionLocal() as db:
        points = await activity_series(
            db, [tree["worker"]], (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
        )
    assert sum(p.score for p in points) == 11
    assert sum(p.count for p in points) == 2


async def test_unknown_and_auto_actions_score_zero(tree):
    """Unweighted actions must contribute nothing — no blocklist involved."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="flag_delayed_auto",
                     user_id=tree["worker"], created_at=now),
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="totally_new_action",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    async with AsyncSessionLocal() as db:
        points = await activity_series(
            db, [tree["worker"]], (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
        )
    assert sum(p.score for p in points) == 0
    assert sum(p.count for p in points) == 0


async def test_rollup_equals_sum_of_members(tree):
    """A subtree series must equal the sum of its members' individual series."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="created",
                     user_id=tree["boss"], created_at=now),
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="response_submitted",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    lo, hi = (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
    async with AsyncSessionLocal() as db:
        combined = await activity_series(db, [tree["boss"], tree["worker"]], lo, hi)
        only_boss = await activity_series(db, [tree["boss"]], lo, hi)
        only_worker = await activity_series(db, [tree["worker"]], lo, hi)

    assert sum(p.score for p in combined) == sum(p.score for p in only_boss) + sum(p.score for p in only_worker)
    assert sum(p.score for p in combined) == 18  # created(8) + response_submitted(10)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_service.py -v`
Expected: FAIL — `ImportError: cannot import name 'resolve_scope'`.

- [ ] **Step 3: Implement scope resolution and aggregation**

Append to `backend/app/domains/staff/service.py` (keep the existing imports; add these at the top):

```python
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, cast, func

from app.domains.departments.models import Department
from app.domains.staff.models import ActivityWeight
from app.domains.audit.models import AuditLog
from app.shared.core.rbac import Role

# Roles that see the whole organisation, mirroring org_tree/api.py:27.
_FULL_SCOPE_ROLES = {Role.SUPER_ADMIN, Role.RAHBAR}


@dataclass(frozen=True)
class DayPoint:
    """One user's weighted activity for one day in one category."""

    user_id: uuid.UUID
    day: date
    score: int
    count: int
    category: str


async def _department_subtree(db: AsyncSession, root_id: uuid.UUID) -> set[uuid.UUID]:
    """All department ids at or below `root_id`, walking parent_id downward."""
    rows = (await db.execute(select(Department.id, Department.parent_id))).all()
    children: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for dept_id, parent_id in rows:
        children.setdefault(parent_id, []).append(dept_id)

    seen: set[uuid.UUID] = set()
    stack = [root_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return seen


async def _report_subtree(db: AsyncSession, root_user_id: uuid.UUID) -> set[uuid.UUID]:
    """`root_user_id` plus everyone below them in the manager_id chain."""
    rows = (await db.execute(select(User.id, User.manager_id))).all()
    reports: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for user_id, manager_id in rows:
        reports.setdefault(manager_id, []).append(user_id)

    seen: set[uuid.UUID] = set()
    stack = [root_user_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(reports.get(current, []))
    return seen


async def resolve_scope(db: AsyncSession, viewer: User) -> set[uuid.UUID] | None:
    """User ids `viewer` may inspect. None means unbounded (whole organisation).

    Precedence: full-scope role > department head > mid-level manager > self.
    Heads see down their department subtree, never sideways into peer
    departments (spec decision #5). Everyone can always see themselves
    (decision #9).
    """
    if viewer.role in _FULL_SCOPE_ROLES:
        return None

    headed = (
        await db.execute(select(Department.id).where(Department.head_id == viewer.id))
    ).scalars().all()
    if headed:
        dept_ids: set[uuid.UUID] = set()
        for dept_id in headed:
            dept_ids |= await _department_subtree(db, dept_id)
        member_ids = (
            await db.execute(select(User.id).where(User.department_id.in_(dept_ids)))
        ).scalars().all()
        return set(member_ids) | {viewer.id}

    subtree = await _report_subtree(db, viewer.id)
    return subtree or {viewer.id}


async def activity_series(
    db: AsyncSession,
    user_ids: list[uuid.UUID],
    date_from: date,
    date_to: date,
) -> list[DayPoint]:
    """Weighted daily activity per user per category over [date_from, date_to].

    The INNER JOIN against activity_weights is load-bearing: an action with no
    weight row contributes nothing, which is how system-generated events
    (`*_auto`, `ai_created`) stay out without a blocklist.
    """
    if not user_ids:
        return []

    day = cast(AuditLog.created_at, Date).label("day")
    stmt = (
        select(
            AuditLog.user_id,
            day,
            ActivityWeight.category,
            func.sum(ActivityWeight.weight).label("score"),
            func.count().label("cnt"),
        )
        .join(ActivityWeight, ActivityWeight.action == AuditLog.action)
        .where(
            AuditLog.user_id.in_(user_ids),
            ActivityWeight.is_active.is_(True),
            cast(AuditLog.created_at, Date) >= date_from,
            cast(AuditLog.created_at, Date) <= date_to,
        )
        .group_by(AuditLog.user_id, day, ActivityWeight.category)
    )
    rows = (await db.execute(stmt)).all()
    return [
        DayPoint(user_id=r.user_id, day=r.day, score=int(r.score), count=int(r.cnt), category=r.category)
        for r in rows
    ]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose exec api pytest backend/tests/test_staff_service.py -v`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/domains/staff/service.py backend/tests/test_staff_service.py
git commit -m "feat(staff): scope resolution and weighted activity aggregation"
```

---

### Task 5: Hierarchy builder

Turns departments plus reporting lines into the nested block structure the UI renders.

**Files:**
- Create: `backend/app/domains/staff/schemas.py`
- Modify: `backend/app/domains/staff/service.py`
- Test: `backend/tests/test_staff_hierarchy.py`

**Interfaces:**
- Consumes: `resolve_scope` (Task 4), `User.manager_id` (Task 2)
- Produces:
  - `StaffMember` (`id, full_name, job_title, role, avatar_key, is_dept_head, reports: list[StaffMember]`)
  - `StaffDeptNode` (`id, name, code, parent_id, member_count, heads: list[StaffMember], children: list[StaffDeptNode]`)
  - `StaffTreeResponse` (`scope: "all" | "department", roots: list[StaffDeptNode]`)
  - `async def build_hierarchy(db, viewer) -> StaffTreeResponse` — consumed by Task 6

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_hierarchy.py`:

```python
"""Department + reporting-line hierarchy assembly.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_hierarchy.py -v
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import build_hierarchy

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def org():
    """One dept, two independent heads, one report under the first head."""
    dept_id, child_id = uuid.uuid4(), uuid.uuid4()
    head_a, head_b, report_a, admin_id = (uuid.uuid4() for _ in range(4))

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=dept_id, name=f"SH_A_{dept_id.hex[:4]}", code=f"HA{dept_id.hex[:4]}"),
            Department(id=child_id, name=f"SH_C_{child_id.hex[:4]}", code=f"HC{child_id.hex[:4]}", parent_id=dept_id),
        ])
        await db.flush()
        db.add_all([
            User(id=head_a, username=f"sh_a_{head_a.hex[:6]}", full_name="Head A", hashed_password="x",
                 role=Role.XODIM, department_id=dept_id, job_title="Sektor rahbari"),
            User(id=head_b, username=f"sh_b_{head_b.hex[:6]}", full_name="Head B", hashed_password="x",
                 role=Role.XODIM, department_id=dept_id),
            User(id=report_a, username=f"sh_r_{report_a.hex[:6]}", full_name="Report A", hashed_password="x",
                 role=Role.XODIM, department_id=dept_id, manager_id=head_a),
            User(id=admin_id, username=f"sh_ad_{admin_id.hex[:6]}", full_name="Admin", hashed_password="x",
                 role=Role.SUPER_ADMIN, department_id=dept_id),
        ])
        await db.commit()

    yield {"dept": dept_id, "child": child_id, "head_a": head_a, "head_b": head_b,
           "report_a": report_a, "admin": admin_id}

    async with AsyncSessionLocal() as db:
        ids = [head_a, head_b, report_a, admin_id]
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.execute(delete(Department).where(Department.id.in_([child_id, dept_id])))
        await db.commit()


async def test_multiple_heads_in_one_department(org):
    """manager_id IS NULL means dept-level head; several are allowed."""
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    head_ids = {h.id for h in node.heads}
    assert org["head_a"] in head_ids
    assert org["head_b"] in head_ids
    assert org["report_a"] not in head_ids, "a user with a manager is not a dept-level head"


async def test_reports_nest_under_their_head(org):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    head = next(h for h in node.heads if h.id == org["head_a"])
    assert [r.id for r in head.reports] == [org["report_a"]]


async def test_sub_departments_nest_as_children(org):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    assert org["child"] in {c.id for c in node.children}


async def test_scope_label_reflects_viewer(org):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        assert (await build_hierarchy(db, admin)).scope == "all"
        worker = await db.get(User, org["report_a"])
        assert (await build_hierarchy(db, worker)).scope == "department"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_hierarchy.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_hierarchy'`.

- [ ] **Step 3: Write the schemas**

Create `backend/app/domains/staff/schemas.py`:

```python
from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class StaffMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    job_title: str | None = None
    role: str
    avatar_key: str | None = None
    is_dept_head: bool = False
    reports: list["StaffMember"] = []


class StaffDeptNode(BaseModel):
    id: uuid.UUID
    name: str
    code: str | None = None
    parent_id: uuid.UUID | None = None
    member_count: int = 0
    heads: list[StaffMember] = []
    children: list["StaffDeptNode"] = []


class StaffTreeResponse(BaseModel):
    scope: Literal["all", "department"]
    roots: list[StaffDeptNode] = []


class ActivityDay(BaseModel):
    day: date
    score: int
    count: int
    breakdown: dict[str, int] = {}


class ActivitySeries(BaseModel):
    user_id: uuid.UUID | None = None
    dept_id: uuid.UUID | None = None
    date_from: date
    date_to: date
    days: list[ActivityDay] = []
    total_score: int = 0


class ManagerAssignRequest(BaseModel):
    manager_id: uuid.UUID | None = None


StaffMember.model_rebuild()
StaffDeptNode.model_rebuild()
```

- [ ] **Step 4: Implement `build_hierarchy`**

Append to `backend/app/domains/staff/service.py` (add the schema import at the top):

```python
from app.domains.staff.schemas import StaffDeptNode, StaffMember, StaffTreeResponse


def _attach_reports(member: StaffMember, by_manager: dict[uuid.UUID, list[User]], depth: int = 0) -> StaffMember:
    """Recursively hang a user's reports beneath them, depth-capped."""
    if depth >= MAX_CHAIN_DEPTH:
        return member
    member.reports = [
        _attach_reports(
            StaffMember(
                id=u.id, full_name=u.full_name, job_title=u.job_title,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                avatar_key=u.avatar_key, is_dept_head=False,
            ),
            by_manager,
            depth + 1,
        )
        for u in by_manager.get(member.id, [])
    ]
    return member


async def build_hierarchy(db: AsyncSession, viewer: User) -> StaffTreeResponse:
    """Department tree with dept-level heads and their nested report chains.

    A department-level head is a member whose manager_id IS NULL — several per
    department are expected and supported.
    """
    scope = await resolve_scope(db, viewer)

    user_stmt = select(User).where(User.is_active.is_(True), User.deleted_at.is_(None))
    if scope is not None:
        user_stmt = user_stmt.where(User.id.in_(scope))
    users = (await db.execute(user_stmt)).scalars().all()

    depts = (await db.execute(select(Department))).scalars().all()
    dept_head_ids = {d.head_id for d in depts if d.head_id}

    by_dept: dict[uuid.UUID | None, list[User]] = {}
    by_manager: dict[uuid.UUID, list[User]] = {}
    visible_ids = {u.id for u in users}
    for u in users:
        by_dept.setdefault(u.department_id, []).append(u)
        # A manager outside the visible scope is treated as absent, so the
        # report surfaces as a top-level head rather than vanishing.
        if u.manager_id and u.manager_id in visible_ids:
            by_manager.setdefault(u.manager_id, []).append(u)

    nodes: dict[uuid.UUID, StaffDeptNode] = {}
    for d in depts:
        members = by_dept.get(d.id, [])
        heads = [
            _attach_reports(
                StaffMember(
                    id=u.id, full_name=u.full_name, job_title=u.job_title,
                    role=u.role.value if hasattr(u.role, "value") else str(u.role),
                    avatar_key=u.avatar_key, is_dept_head=u.id in dept_head_ids,
                ),
                by_manager,
            )
            for u in members
            if not (u.manager_id and u.manager_id in visible_ids)
        ]
        heads.sort(key=lambda m: (not m.is_dept_head, m.full_name))
        nodes[d.id] = StaffDeptNode(
            id=d.id, name=d.name, code=d.code, parent_id=d.parent_id,
            member_count=len(members), heads=heads,
        )

    roots: list[StaffDeptNode] = []
    for d in depts:
        node = nodes[d.id]
        parent = nodes.get(d.parent_id) if d.parent_id else None
        if parent is not None:
            parent.children.append(node)
        else:
            roots.append(node)

    def prune(node: StaffDeptNode) -> bool:
        """Drop branches with no visible people anywhere beneath them."""
        node.children = [c for c in node.children if prune(c)]
        return bool(node.heads) or bool(node.children)

    roots = [r for r in roots if prune(r)]
    roots.sort(key=lambda n: n.name)

    return StaffTreeResponse(scope="all" if scope is None else "department", roots=roots)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `docker compose exec api pytest backend/tests/test_staff_hierarchy.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add backend/app/domains/staff/schemas.py backend/app/domains/staff/service.py backend/tests/test_staff_hierarchy.py
git commit -m "feat(staff): department + reporting-line hierarchy builder"
```

---

### Task 6: API routes

Exposes the module over HTTP, gated on `staff:view`, with rollup as its own route so collapsed blocks stay cheap.

**Files:**
- Create: `backend/app/domains/staff/api.py`
- Modify: `backend/app/main.py` (import block ~line 88, `include_router` block ~line 113)
- Test: `backend/tests/test_staff_api.py`

**Interfaces:**
- Consumes: `Permission.STAFF_VIEW` (Task 1), `assign_manager` + `ManagerAssignmentError` (Task 2), `resolve_scope` + `activity_series` (Task 4), `build_hierarchy` + schemas (Task 5)
- Produces: `GET /staff/tree`, `GET /staff/activity`, `GET /staff/activity/rollup`, `PATCH /staff/users/{user_id}/manager` — consumed by Tasks 7-8

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_staff_api.py`:

```python
"""Staff module HTTP surface.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_api.py -v
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.departments.models import Department
from app.domains.users.models import User

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    dept_id = uuid.uuid4()
    admin_id, worker_id = uuid.uuid4(), uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add(Department(id=dept_id, name=f"SA_{dept_id.hex[:4]}", code=f"AA{dept_id.hex[:4]}"))
        await db.flush()
        db.add_all([
            User(id=admin_id, username=f"sa_a_{admin_id.hex[:6]}", full_name="API Admin",
                 hashed_password="x", role=Role.SUPER_ADMIN, department_id=dept_id),
            User(id=worker_id, username=f"sa_w_{worker_id.hex[:6]}", full_name="API Worker",
                 hashed_password="x", role=Role.XODIM, department_id=dept_id),
        ])
        await db.commit()

    yield {"dept": dept_id, "admin": admin_id, "worker": worker_id}

    app.dependency_overrides.pop(get_current_user, None)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id.in_([admin_id, worker_id])))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


def _as(user: User):
    async def _override():
        return user
    app.dependency_overrides[get_current_user] = _override


async def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_tree_forbidden_without_permission(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["worker"]))
    async with await _client() as ac:
        res = await ac.get("/api/v1/staff/tree")
    assert res.status_code == 403


async def test_tree_ok_for_super_admin(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get("/api/v1/staff/tree")
    assert res.status_code == 200
    body = res.json()
    assert body["scope"] == "all"
    assert isinstance(body["roots"], list)


async def test_activity_returns_series(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get(f"/api/v1/staff/activity?user_ids={actors['worker']}&range=90")
    assert res.status_code == 200
    body = res.json()
    assert body[0]["user_id"] == str(actors["worker"])
    assert "days" in body[0]


async def test_activity_rejects_out_of_scope_user(actors):
    """A viewer must not pull a series for someone outside their scope."""
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["worker"]))
        other = actors["admin"]
    async with await _client() as ac:
        res = await ac.get(f"/api/v1/staff/activity?user_ids={other}&range=30")
    assert res.status_code == 403


async def test_invalid_range_rejected(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.get("/api/v1/staff/activity?user_ids=%s&range=9999" % actors["worker"])
    assert res.status_code == 422


async def test_manager_assignment_rejects_cycle(actors):
    async with AsyncSessionLocal() as db:
        _as(await db.get(User, actors["admin"]))
    async with await _client() as ac:
        res = await ac.patch(
            f"/api/v1/staff/users/{actors['worker']}/manager",
            json={"manager_id": str(actors["worker"])},
        )
    assert res.status_code == 400
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose exec api pytest backend/tests/test_staff_api.py -v`
Expected: FAIL — all routes 404, module not registered.

- [ ] **Step 3: Write the API layer**

Create `backend/app/domains/staff/api.py`:

```python
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.session import get_db
from app.shared.core.rbac import Permission
from app.shared.audit import publisher as audit_publisher
from app.shared.audit.events import AuditEvent
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.users.models import User
from app.domains.staff.schemas import (
    ActivityDay,
    ActivitySeries,
    ManagerAssignRequest,
    StaffTreeResponse,
)
from app.domains.staff.service import (
    ManagerAssignmentError,
    activity_series,
    assign_manager,
    build_hierarchy,
    resolve_scope,
)

router = APIRouter(prefix="/staff", tags=["staff"])

ALLOWED_RANGES = (30, 90, 365)


def _window(days: int) -> tuple[date, date]:
    today = date.today()
    return today - timedelta(days=days - 1), today


def _to_series(points, *, user_id=None, dept_id=None, lo: date, hi: date) -> ActivitySeries:
    """Fold DayPoint rows into one dense-per-present-day series."""
    by_day: dict[date, ActivityDay] = {}
    for p in points:
        entry = by_day.get(p.day)
        if entry is None:
            entry = ActivityDay(day=p.day, score=0, count=0, breakdown={})
            by_day[p.day] = entry
        entry.score += p.score
        entry.count += p.count
        entry.breakdown[p.category] = entry.breakdown.get(p.category, 0) + p.score
    days = [by_day[d] for d in sorted(by_day)]
    return ActivitySeries(
        user_id=user_id, dept_id=dept_id, date_from=lo, date_to=hi,
        days=days, total_score=sum(d.score for d in days),
    )


@router.get("/tree", response_model=StaffTreeResponse)
async def get_staff_tree(
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await build_hierarchy(db, current_user)


@router.get("/activity", response_model=list[ActivitySeries])
async def get_activity(
    user_ids: list[uuid.UUID] = Query(...),
    range: int = Query(90),
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    if range not in ALLOWED_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"range must be one of {ALLOWED_RANGES}",
        )

    scope = await resolve_scope(db, current_user)
    if scope is not None and not set(user_ids).issubset(scope):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="user outside your scope")

    lo, hi = _window(range)
    points = await activity_series(db, list(user_ids), lo, hi)
    grouped: dict[uuid.UUID, list] = {uid: [] for uid in user_ids}
    for p in points:
        grouped.setdefault(p.user_id, []).append(p)
    return [_to_series(pts, user_id=uid, lo=lo, hi=hi) for uid, pts in grouped.items()]


@router.get("/activity/rollup", response_model=ActivitySeries)
async def get_activity_rollup(
    dept_id: uuid.UUID = Query(...),
    range: int = Query(90),
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Subtree-aggregated series, so a collapsed block costs one request."""
    if range not in ALLOWED_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"range must be one of {ALLOWED_RANGES}",
        )

    from app.domains.staff.service import _department_subtree

    scope = await resolve_scope(db, current_user)
    dept_ids = await _department_subtree(db, dept_id)

    from sqlalchemy import select

    member_ids = set(
        (await db.execute(select(User.id).where(User.department_id.in_(dept_ids)))).scalars().all()
    )
    if scope is not None:
        member_ids &= scope
    if not member_ids:
        lo, hi = _window(range)
        return _to_series([], dept_id=dept_id, lo=lo, hi=hi)

    lo, hi = _window(range)
    points = await activity_series(db, list(member_ids), lo, hi)
    return _to_series(points, dept_id=dept_id, lo=lo, hi=hi)


@router.patch("/users/{user_id}/manager", response_model=dict)
async def set_manager(
    user_id: uuid.UUID,
    body: ManagerAssignRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    """Set or clear a user's reporting line. Requires admin:users, not staff:view."""
    try:
        user = await assign_manager(db, user_id, body.manager_id)
    except ManagerAssignmentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="user",
            entity_id=str(user_id),
            action="manager_assigned",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"manager_id": str(body.manager_id) if body.manager_id else None},
        ),
    )
    await db.commit()
    return {"id": str(user.id), "manager_id": str(user.manager_id) if user.manager_id else None}
```

- [ ] **Step 4: Register the router**

In `backend/app/main.py`, add `staff` to the domain import block alongside `org_tree`, then add after the `virtual_office` line (~113):

```python
api_router.include_router(staff.router)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `docker compose exec api pytest backend/tests/test_staff_api.py -v`
Expected: 6 passed.

- [ ] **Step 6: Show real API output**

Grant yourself the key first (default-deny means even testing needs an explicit grant), then:

```bash
docker compose exec api python -c "
import asyncio, json
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.shared.db.session import AsyncSessionLocal
from app.domains.auth.deps import get_current_user
from app.domains.users.models import User
from sqlalchemy import select
from app.shared.core.rbac import Role
async def main():
    async with AsyncSessionLocal() as db:
        admin = (await db.execute(select(User).where(User.role==Role.SUPER_ADMIN).limit(1))).scalar_one()
        app.dependency_overrides[get_current_user] = lambda: admin
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://t') as ac:
            r = await ac.get('/api/v1/staff/tree')
            print(r.status_code, json.dumps(r.json(), indent=2, ensure_ascii=False)[:1200])
asyncio.run(main())
"
```
Paste the real response. This satisfies "API tegilsa: real javob ko'rsatilgan".

- [ ] **Step 7: Commit**

```bash
git add backend/app/domains/staff/api.py backend/app/main.py backend/tests/test_staff_api.py
git commit -m "feat(staff): tree, activity, rollup and manager-assignment routes"
```

---

### Task 7: Frontend API client + sidebar entry

Wires the module into navigation. Gating is inherited — the existing `permissionKey` veto at `layout.tsx:443` does the work.

**Files:**
- Create: `frontend/src/lib/staffApi.ts`
- Modify: `frontend/src/app/(app)/layout.tsx` (NAV array, after the `/org-tree` entry ~line 179)

**Interfaces:**
- Consumes: routes from Task 6
- Produces: `fetchStaffTree`, `fetchActivity`, `fetchRollup`, `assignManager`, and types `StaffMember`, `StaffDeptNode`, `StaffTreeResponse`, `ActivityDay`, `ActivitySeries` — consumed by Task 8

- [ ] **Step 1: Write the API client**

Create `frontend/src/lib/staffApi.ts`, mirroring the shape of `frontend/src/lib/orgTreeApi.ts`:

```ts
import { apiFetch } from "@/lib/apiClient";

export type StaffMember = {
  id: string;
  full_name: string;
  job_title: string | null;
  role: string;
  avatar_key: string | null;
  is_dept_head: boolean;
  reports: StaffMember[];
};

export type StaffDeptNode = {
  id: string;
  name: string;
  code: string | null;
  parent_id: string | null;
  member_count: number;
  heads: StaffMember[];
  children: StaffDeptNode[];
};

export type StaffTreeResponse = {
  scope: "all" | "department";
  roots: StaffDeptNode[];
};

export type ActivityDay = {
  day: string;
  score: number;
  count: number;
  breakdown: Record<string, number>;
};

export type ActivitySeries = {
  user_id: string | null;
  dept_id: string | null;
  date_from: string;
  date_to: string;
  days: ActivityDay[];
  total_score: number;
};

export type StaffRange = 30 | 90 | 365;

async function jsonOrThrow<T>(res: Response, label: string): Promise<T> {
  if (!res.ok) {
    throw new Error(`${label}: ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function fetchStaffTree(): Promise<StaffTreeResponse> {
  const res = await apiFetch("/staff/tree");
  return jsonOrThrow<StaffTreeResponse>(res, "fetchStaffTree");
}

export async function fetchActivity(userIds: string[], range: StaffRange): Promise<ActivitySeries[]> {
  if (userIds.length === 0) return [];
  const qs = userIds.map((id) => `user_ids=${encodeURIComponent(id)}`).join("&");
  const res = await apiFetch(`/staff/activity?${qs}&range=${range}`);
  return jsonOrThrow<ActivitySeries[]>(res, "fetchActivity");
}

export async function fetchRollup(deptId: string, range: StaffRange): Promise<ActivitySeries> {
  const res = await apiFetch(`/staff/activity/rollup?dept_id=${encodeURIComponent(deptId)}&range=${range}`);
  return jsonOrThrow<ActivitySeries>(res, "fetchRollup");
}

export async function assignManager(userId: string, managerId: string | null): Promise<void> {
  const res = await apiFetch(`/staff/users/${userId}/manager`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ manager_id: managerId }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail?.detail ?? `assignManager: ${res.status}`);
  }
}
```

- [ ] **Step 2: Add the sidebar entry**

In `frontend/src/app/(app)/layout.tsx`, in the `NAV` array immediately after the `/org-tree` entry:

```tsx
  {
    href: "/staff",
    label: "Xodimlar nazorati",
    icon: "users",
    roles: null,
    permissionKey: "staff:view",
  },
```

Use whatever icon-name convention the neighbouring entries use — read the `/org-tree` entry and match it. No gating code is needed: `isVisible` at `layout.tsx:443-454` treats `permissionKey` as a hard veto checked before roles.

- [ ] **Step 3: Verify the entry is hidden by default**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: no type errors.

Then in the browser as a super admin, confirm "Xodimlar nazorati" appears; as any other user with no grant, confirm it does NOT appear. Default-deny is the spec's decision #8 — if it shows up for an ungranted user, the seed migration in Task 1 wrongly added role rows.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/lib/staffApi.ts "frontend/src/app/(app)/layout.tsx"
git commit -m "feat(staff): frontend api client and permission-gated sidebar entry"
```

---

### Task 8: Staff page — heatmap and expandable hierarchy

The user-facing module: recursive blocks, rolled-up heatmaps when collapsed, per-person strips when expanded.

**Files:**
- Create: `frontend/src/app/(app)/staff/page.tsx`
- Create: `frontend/src/app/(app)/staff/_components/ActivityHeatmap.tsx`
- Create: `frontend/src/app/(app)/staff/_components/StaffTree.tsx`
- Create: `frontend/src/app/(app)/staff/_components/ManagerAssignDialog.tsx`

**Interfaces:**
- Consumes: everything from Task 7
- Produces: the route `/staff`

- [ ] **Step 1: Load the dataviz skill before writing any colour code**

The heatmap ramp must be accessible and hold up in light and dark themes. Read the `dataviz` skill first — the spec calls for a single-hue sequential ramp with the empty state visually distinct from the lightest filled step (neutral outline, not palest fill), so a pale square reads as "no data" rather than as a verdict on a named person.

- [ ] **Step 2: Write the heatmap component**

Create `frontend/src/app/(app)/staff/_components/ActivityHeatmap.tsx`:

```tsx
"use client";

import { useMemo } from "react";
import type { ActivityDay, StaffRange } from "@/lib/staffApi";

type Props = {
  days: ActivityDay[];
  range: StaffRange;
  compact?: boolean;
};

/** Five filled buckets plus a distinct empty state. */
function bucketOf(score: number, max: number): number {
  if (score <= 0) return 0;
  if (max <= 0) return 1;
  const ratio = score / max;
  if (ratio <= 0.25) return 1;
  if (ratio <= 0.5) return 2;
  if (ratio <= 0.75) return 3;
  if (ratio < 1) return 4;
  return 5;
}

// Empty is an outline, never the palest fill — "no data" must not read as
// "barely worked".
const BUCKET_CLASS = [
  "bg-transparent border border-slate-200 dark:border-slate-700",
  "bg-sky-100 dark:bg-sky-950",
  "bg-sky-300 dark:bg-sky-800",
  "bg-sky-500 dark:bg-sky-600",
  "bg-sky-700 dark:bg-sky-400",
  "bg-sky-900 dark:bg-sky-200",
];

export function ActivityHeatmap({ days, range, compact = false }: Props) {
  const { cells, max } = useMemo(() => {
    const byDay = new Map(days.map((d) => [d.day, d]));
    const out: { key: string; day: ActivityDay | null }[] = [];
    const today = new Date();
    for (let i = range - 1; i >= 0; i--) {
      const d = new Date(today);
      d.setDate(d.getDate() - i);
      const key = d.toISOString().slice(0, 10);
      out.push({ key, day: byDay.get(key) ?? null });
    }
    return { cells: out, max: Math.max(0, ...days.map((d) => d.score)) };
  }, [days, range]);

  const size = compact ? "h-2 w-2" : "h-3 w-3";

  return (
    <div
      className="grid grid-flow-col gap-[3px]"
      style={{ gridTemplateRows: "repeat(7, minmax(0, 1fr))" }}
      role="img"
      aria-label={`So'nggi ${range} kunlik faollik`}
    >
      {cells.map(({ key, day }) => {
        const score = day?.score ?? 0;
        const title = day
          ? `${key}: ${score} ball, ${day.count} amal`
          : `${key}: ma'lumot yo'q`;
        return (
          <div
            key={key}
            title={title}
            className={`${size} rounded-[2px] ${BUCKET_CLASS[bucketOf(score, max)]}`}
          />
        );
      })}
    </div>
  );
}
```

- [ ] **Step 3: Write the recursive tree component**

Create `frontend/src/app/(app)/staff/_components/StaffTree.tsx`:

```tsx
"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  fetchActivity,
  fetchRollup,
  type StaffDeptNode,
  type StaffMember,
  type StaffRange,
} from "@/lib/staffApi";
import { ActivityHeatmap } from "./ActivityHeatmap";

function collectIds(m: StaffMember): string[] {
  return [m.id, ...m.reports.flatMap(collectIds)];
}

function MemberRow({
  member,
  range,
  depth,
}: {
  member: StaffMember;
  range: StaffRange;
  depth: number;
}) {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    queryKey: ["staff", "activity", member.id, range],
    queryFn: () => fetchActivity([member.id], range),
    staleTime: 60_000,
  });
  const days = data?.[0]?.days ?? [];
  const total = data?.[0]?.total_score ?? 0;

  return (
    <div style={{ marginLeft: depth * 16 }} className="border-l border-slate-200 pl-3 dark:border-slate-700">
      <div className="flex items-center gap-3 py-1.5">
        {member.reports.length > 0 ? (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="text-xs text-slate-500 hover:text-slate-900 dark:hover:text-slate-100"
          >
            {open ? "▾" : "▸"}
          </button>
        ) : (
          <span className="w-3" />
        )}
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{member.full_name}</div>
          {member.job_title ? (
            <div className="truncate text-xs text-slate-500">{member.job_title}</div>
          ) : null}
        </div>
        <div className="hidden sm:block">
          <ActivityHeatmap days={days} range={range} compact />
        </div>
        <div className="w-12 text-right text-xs tabular-nums text-slate-500">{total}</div>
      </div>
      {open
        ? member.reports.map((r) => (
            <MemberRow key={r.id} member={r} range={range} depth={depth + 1} />
          ))
        : null}
    </div>
  );
}

function DeptBlock({ node, range }: { node: StaffDeptNode; range: StaffRange }) {
  const [open, setOpen] = useState(false);
  const { data: rollup } = useQuery({
    queryKey: ["staff", "rollup", node.id, range],
    queryFn: () => fetchRollup(node.id, range),
    staleTime: 60_000,
  });

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-start justify-between gap-3 text-left"
      >
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500">{open ? "▾" : "▸"}</span>
            <h3 className="truncate font-semibold">{node.name}</h3>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {node.member_count} xodim · {node.children.length} bo'linma
          </p>
        </div>
        <div className="shrink-0 text-right">
          <ActivityHeatmap days={rollup?.days ?? []} range={range} compact />
          <div className="mt-1 text-xs tabular-nums text-slate-500">
            {rollup?.total_score ?? 0} ball
          </div>
        </div>
      </button>

      {open ? (
        <div className="mt-3 space-y-1">
          {node.heads.map((h) => (
            <MemberRow key={h.id} member={h} range={range} depth={0} />
          ))}
          {node.children.map((c) => (
            <div key={c.id} className="mt-3">
              <DeptBlock node={c} range={range} />
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}

export function StaffTree({
  roots,
  range,
  columns,
}: {
  roots: StaffDeptNode[];
  range: StaffRange;
  columns: 1 | 2;
}) {
  return (
    <div className={`grid gap-4 ${columns === 2 ? "md:grid-cols-2" : "grid-cols-1"}`}>
      {roots.map((r) => (
        <DeptBlock key={r.id} node={r} range={range} />
      ))}
    </div>
  );
}
```

- [ ] **Step 4: Write the page**

Create `frontend/src/app/(app)/staff/page.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useHasPermission } from "@/hooks/use-permissions";
import { fetchStaffTree, type StaffRange } from "@/lib/staffApi";
import { StaffTree } from "./_components/StaffTree";

const RANGES: StaffRange[] = [30, 90, 365];
const COLUMNS_KEY = "staff:columns";

export default function StaffPage() {
  const allowed = useHasPermission("staff:view");
  const [range, setRange] = useState<StaffRange>(90);
  const [columns, setColumns] = useState<1 | 2>(1);

  useEffect(() => {
    const saved = window.localStorage.getItem(COLUMNS_KEY);
    if (saved === "2") setColumns(2);
  }, []);

  useEffect(() => {
    window.localStorage.setItem(COLUMNS_KEY, String(columns));
  }, [columns]);

  const { data, isLoading } = useQuery({
    queryKey: ["staff", "tree"],
    queryFn: fetchStaffTree,
    staleTime: 30_000,
    enabled: allowed,
  });

  if (!allowed) {
    return (
      <div className="p-6">
        <div className="rounded-lg border border-slate-200 p-8 text-center dark:border-slate-700">
          <p className="font-medium">Ruxsat yo&apos;q</p>
          <p className="mt-1 text-sm text-slate-500">
            Bu bo&apos;limni ko&apos;rish uchun administratordan ruxsat so&apos;rang.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Xodimlar nazorati</h1>
          <p className="text-sm text-slate-500">
            {data?.scope === "all" ? "Butun tashkilot" : "Mening bo'limim"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-md border border-slate-200 dark:border-slate-700">
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRange(r)}
                aria-pressed={range === r}
                className={`px-3 py-1.5 text-sm ${
                  range === r ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900" : ""
                }`}
              >
                {r} kun
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setColumns((c) => (c === 1 ? 2 : 1))}
            className="hidden rounded-md border border-slate-200 px-3 py-1.5 text-sm md:block dark:border-slate-700"
          >
            {columns === 1 ? "2 ustun" : "1 ustun"}
          </button>
        </div>
      </header>

      {isLoading ? (
        <p className="text-sm text-slate-500">Yuklanmoqda…</p>
      ) : (
        <StaffTree roots={data?.roots ?? []} range={range} columns={columns} />
      )}
    </div>
  );
}
```

- [ ] **Step 5: Write the manager-assignment dialog**

Create `frontend/src/app/(app)/staff/_components/ManagerAssignDialog.tsx`:

```tsx
"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { assignManager, type StaffMember } from "@/lib/staffApi";

type Props = {
  user: StaffMember;
  candidates: StaffMember[];
  open: boolean;
  onClose: () => void;
};

export function ManagerAssignDialog({ user, candidates, open, onClose }: Props) {
  const [selected, setSelected] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const qc = useQueryClient();

  const mutation = useMutation({
    mutationFn: () => assignManager(user.id, selected || null),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["staff", "tree"] });
      setError(null);
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-sm rounded-lg bg-white p-4 dark:bg-slate-900">
        <h2 className="font-semibold">{user.full_name} — rahbarni belgilash</h2>
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
          className="mt-3 w-full rounded-md border border-slate-200 p-2 text-sm dark:border-slate-700 dark:bg-slate-800"
        >
          <option value="">Rahbarsiz (bo&apos;lim darajasi)</option>
          {candidates
            .filter((c) => c.id !== user.id)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name}
              </option>
            ))}
        </select>
        {error ? <p className="mt-2 text-sm text-red-600">{error}</p> : null}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="px-3 py-1.5 text-sm">
            Bekor qilish
          </button>
          <button
            type="button"
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900"
          >
            Saqlash
          </button>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 6: Typecheck and build**

```bash
docker compose exec frontend npx tsc --noEmit
```
Expected: no errors.

- [ ] **Step 7: Browser verification**

Dispatch the `ui-verifier` subagent against `http://localhost:8080/staff` as a super admin. Required outcome: no console errors, and the layout intact at 390px width (the range toggle wraps rather than overflowing; per-member heatmaps are hidden below `sm` by design, and the rolled-up dept heatmap still fits).

- [ ] **Step 8: Commit**

```bash
git add "frontend/src/app/(app)/staff/"
git commit -m "feat(staff): staff monitoring page with activity heatmaps"
```

---

### Task 9: Full verification and review

**Files:** none created; this task gates the branch.

- [ ] **Step 1: Run the full backend suite**

```bash
docker compose exec api pytest backend/tests/test_staff_permission.py backend/tests/test_staff_manager.py backend/tests/test_staff_weights.py backend/tests/test_staff_service.py backend/tests/test_staff_hierarchy.py backend/tests/test_staff_api.py -v
```
Expected: all pass. Per the project's testing note, judge by per-file runs.

- [ ] **Step 2: Confirm no regression in auth tests**

Task 3 modified `auth/api.py`. Run whatever auth tests exist:

```bash
docker compose exec api pytest backend/tests/ -k "auth or login" -v
```
Expected: no new failures. If a test breaks because a login endpoint gained a `Request` parameter, fix the test's call, not the endpoint.

- [ ] **Step 3: Run the project verification gate**

```bash
bash .claude/verify.sh
```
Expected: PASS. Per the project's independence rule, fight through failures yourself for up to 3 cycles before escalating; if it still fails, report precisely what is blocking.

- [ ] **Step 4: Confirm a single alembic head**

```bash
docker compose exec api alembic heads
```
Expected: exactly one revision, `aa01staff03`.

- [ ] **Step 5: Reviewer subagent**

Dispatch the `reviewer` subagent over the branch diff. Required outcome: MERGE OK with no blockers.

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "chore(staff): verification pass for staff monitoring module"
```

---

## Self-Review

**Spec coverage:** every spec section maps to a task — `manager_id` and its guards (Task 2), `activity_weights` (Task 3), login emission (Task 3), composite index (Task 3), scope resolution (Task 4), aggregation with unknown-action-zero (Task 4), hierarchy with multiple heads (Task 5), the four routes with rollup as its own route (Task 6), permission registration with zero role grants (Task 1), sidebar entry (Task 7), page plus heatmap plus column toggle plus range toggle (Task 8), and all eight named test cases across Tasks 1-6.

**Type consistency:** `resolve_scope` returns `set[UUID] | None` (None = unbounded) in Tasks 4, 5, and 6. `activity_series` takes `(db, user_ids, date_from, date_to)` and returns `list[DayPoint]` in Tasks 4 and 6. `assign_manager` raises `ManagerAssignmentError` in Tasks 2 and 6. `StaffMember.reports` and `StaffDeptNode.heads`/`children` are consistent across Tasks 5, 7, and 8. `ActivityDay` field names (`day`, `score`, `count`, `breakdown`) match between the Python schema (Task 5) and the TypeScript type (Task 7).

**Known deviation from the spec, resolved deliberately:** the spec described `resolve_scope` as returning a `set`; the plan returns `None` for the unbounded case rather than materialising every user id in the organisation, which would be a pointless full-table read on every super-admin request. All three call sites handle `None`.

## Risks carried into implementation

1. **`zz01merge_roledesc_form` is assumed to still be the sole alembic head.** Task 1 Step 5 verifies this; if a migration landed meanwhile, rebase `aa01staff01` onto the new tip.
2. **Aggregation performance on real `audit_logs` volume is unmeasured.** The composite index is the mitigation. If a 365-day rollup over a large department is slow, the next step is a materialised daily-summary table — deliberately not built now.
3. **The three login call sites are assumed complete.** If another code path issues tokens without touching `last_login_at`, its logins will not appear. Task 3 Step 7 checks real rows appear; a full audit of token issuance is out of scope.
4. **`request: Request` may be absent from one or both of the first two login endpoints.** Task 3 Step 5 gives the fallback (`ip_address=None`) rather than restructuring signatures.
