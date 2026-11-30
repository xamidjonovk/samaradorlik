"""seed missing permission keys

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-05-12 00:00:00.000000

Data migration for projects-q6kd: insert 5 new permission keys into
the permissions catalog and assign them to appropriate roles.

New permissions:
  task:cancel         — Rahbar, Bolim boshlighi
  task:admin_assign   — Rahbar, Super admin
  recurrence:admin    — Rahbar, Super admin
  admin:fcm           — Super admin only
  admin:tasks         — Rahbar, Super admin
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "c3d4e5f6a7b8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
# The `permissions` / `role_permissions` tables are created by dd04ee05ff06 on a
# parallel branch. Without this dependency Alembic may run this data seed before
# those tables exist, so replaying from base fails with UndefinedTable.
depends_on = "dd04ee05ff06"


NEW_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en
    (
        "task:cancel", "task",
        "Vazifani bekor qilish", "Отмена задачи", "Cancel task",
    ),
    (
        "task:admin_assign", "task",
        "Admin tayinlash", "Административное назначение", "Admin assign task",
    ),
    (
        "recurrence:admin", "recurrence",
        "Takroriy vazifalar", "Управление повторяющимися задачами", "Manage recurrences",
    ),
    (
        "admin:fcm", "admin",
        "FCM boshqarish", "Управление FCM", "Manage FCM",
    ),
    (
        "admin:tasks", "admin",
        "Vazifalar admin paneli", "Панель администратора задач", "Admin tasks panel",
    ),
]

ROLE_GRANTS = [
    # (role, permission_key)
    ("bolim_boshlighi", "task:cancel"),
    ("rahbar", "task:cancel"),
    ("rahbar", "task:admin_assign"),
    ("rahbar", "recurrence:admin"),
    ("rahbar", "admin:tasks"),
    ("super_admin", "task:cancel"),
    ("super_admin", "task:admin_assign"),
    ("super_admin", "recurrence:admin"),
    ("super_admin", "admin:fcm"),
    ("super_admin", "admin:tasks"),
]


def upgrade() -> None:
    conn = op.get_bind()

    for key, category, label_uz, label_ru, label_en in NEW_PERMISSIONS:
        conn.execute(
            sa.text(
                """
                INSERT INTO permissions (key, category, label_uz, label_ru, label_en, is_system)
                VALUES (:key, :category, :label_uz, :label_ru, :label_en, TRUE)
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {
                "key": key,
                "category": category,
                "label_uz": label_uz,
                "label_ru": label_ru,
                "label_en": label_en,
            },
        )

    for role, perm_key in ROLE_GRANTS:
        conn.execute(
            sa.text(
                """
                INSERT INTO role_permissions (role, permission_key)
                VALUES (:role, :permission_key)
                ON CONFLICT (role, permission_key) DO NOTHING
                """
            ),
            {"role": role, "permission_key": perm_key},
        )


def downgrade() -> None:
    conn = op.get_bind()

    for role, perm_key in ROLE_GRANTS:
        conn.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE role=:role AND permission_key=:perm_key"
            ),
            {"role": role, "perm_key": perm_key},
        )

    for key, *_ in NEW_PERMISSIONS:
        conn.execute(
            sa.text("DELETE FROM permissions WHERE key=:key"),
            {"key": key},
        )
