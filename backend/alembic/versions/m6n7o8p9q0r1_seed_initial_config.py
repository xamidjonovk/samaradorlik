"""seed initial config (bootstrap data for a fresh database)

Problem this solves: deploying to a fresh server runs ``alembic upgrade head``,
which creates every table but leaves the operational tables EMPTY. With no rows
the app is unusable — there is no account to log in with, the assignment policy
is default-deny so even a Rahbar can assign nobody, and the singleton
``system_config`` row does not exist yet.

This is a DATA migration. It is fully idempotent (every insert is guarded), so
re-running ``alembic upgrade head`` on a database that already has these rows is
a no-op. It seeds:

  1. system_config      — the work-hours singleton (id=1).
  2. departments        — a root "Hokimiyat" department (stable UUID).
  3. users              — the SUPER_ADMIN bootstrap account.
  4. task_flow_rules    — permissive defaults for RAHBAR / BO'LIM BOSHLIG'I so
                          assignment works out of the box (super_admin is a
                          hard override and needs no rule).

permissions / role_permissions are already seeded by migration dd04ee05ff06, so
they are intentionally NOT touched here.

Default admin credentials (override via env before migrating):
    ADMIN_USERNAME  (default: admin)
    ADMIN_EMAIL     (default: admin@hokimiyat.uz)
    ADMIN_PASSWORD  (default: Admin1234!)
The account is created with must_change_password=True, so the operator is
forced to rotate the password on first login.

Revision ID: m6n7o8p9q0r1
Revises: k5l6m7n8o9p0
Create Date: 2026-06-25

"""
import os
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

from app.shared.core.security import hash_password

revision: str = "m6n7o8p9q0r1"
down_revision: Union[str, None] = "k5l6m7n8o9p0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Stable UUIDs so re-running / cross-server deploys keep referential identity.
ROOT_DEPT_ID = "00000000-0000-0000-0000-0000000000d1"
ADMIN_USER_ID = "00000000-0000-0000-0000-0000000000a1"


def upgrade() -> None:
    bind = op.get_bind()

    # ------------------------------------------------------------------
    # 1. system_config singleton (id=1). work_days: 0=Mon .. 4=Fri.
    # ------------------------------------------------------------------
    bind.execute(
        text(
            """
            INSERT INTO system_config
                (id, work_start_hour, work_end_hour, work_days, timezone, updated_at)
            VALUES
                (1, 9, 18, '[0, 1, 2, 3, 4]', 'Asia/Tashkent', now())
            ON CONFLICT (id) DO NOTHING
            """
        )
    )

    # ------------------------------------------------------------------
    # 2. Root department. code is unique -> ON CONFLICT keeps it idempotent.
    # ------------------------------------------------------------------
    bind.execute(
        text(
            """
            INSERT INTO departments (id, name, code, created_at)
            VALUES (:id, :name, :code, now())
            ON CONFLICT (code) DO NOTHING
            """
        ),
        {"id": ROOT_DEPT_ID, "name": "Hokimiyat", "code": "HQ"},
    )

    # ------------------------------------------------------------------
    # 3. SUPER_ADMIN bootstrap account. Guarded by username so a re-run
    #    never duplicates and never re-hashes the password.
    #    NOTE: the Postgres ``role`` enum stores UPPERCASE names.
    # ------------------------------------------------------------------
    admin_username = os.environ.get("ADMIN_USERNAME", "admin")
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@hokimiyat.uz")
    admin_password = os.environ.get("ADMIN_PASSWORD", "Admin1234!")

    bind.execute(
        text(
            """
            INSERT INTO users (
                id, username, email, full_name, hashed_password, role,
                department_id, score, level, is_active, token_version,
                must_change_password, totp_enabled, can_send_manual_fcm,
                assignment_locked, created_at, updated_at
            )
            SELECT
                :id, :username, :email, 'Super Admin', :pw, 'SUPER_ADMIN',
                NULL, 100, 1, true, 0,
                true, false, false,
                false, now(), now()
            WHERE NOT EXISTS (
                SELECT 1 FROM users WHERE username = :username
            )
            """
        ),
        {
            "id": ADMIN_USER_ID,
            "username": admin_username,
            "email": admin_email,
            "pw": hash_password(admin_password),
        },
    )

    # ------------------------------------------------------------------
    # 4. Default assignment-flow rules. Without these the default-deny
    #    policy blocks RAHBAR / BO'LIM BOSHLIG'I from assigning anyone.
    #    Guarded by (name) so re-runs do not duplicate.
    #      - RAHBAR: org-wide, cross-department.
    #      - BO'LIM BOSHLIG'I: within own department only.
    # ------------------------------------------------------------------
    default_rules = [
        {
            "name": "Default: Rahbar (org-wide)",
            "scope_role": "RAHBAR",
            "allow_cross_dept": True,
        },
        {
            "name": "Default: Bo'lim boshlig'i (own department)",
            "scope_role": "BOLIM_BOSHLIGHI",
            "allow_cross_dept": False,
        },
    ]
    for rule in default_rules:
        bind.execute(
            text(
                """
                INSERT INTO task_flow_rules (
                    id, name, scope_role, scope_department_id,
                    min_level, max_level, allow_cross_dept,
                    allow_assign_creator, enabled, priority,
                    created_at, updated_at
                )
                SELECT
                    gen_random_uuid(), :name, CAST(:scope_role AS role), NULL,
                    1, 9, :allow_cross_dept,
                    false, true, 100,
                    now(), now()
                WHERE NOT EXISTS (
                    SELECT 1 FROM task_flow_rules WHERE name = :name
                )
                """
            ),
            rule,
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            "DELETE FROM task_flow_rules WHERE name IN ("
            "'Default: Rahbar (org-wide)', "
            "'Default: Bo''lim boshlig''i (own department)')"
        )
    )
    bind.execute(text("DELETE FROM users WHERE id = :id"), {"id": ADMIN_USER_ID})
    bind.execute(text("DELETE FROM departments WHERE id = :id"), {"id": ROOT_DEPT_ID})
    bind.execute(text("DELETE FROM system_config WHERE id = 1"))
