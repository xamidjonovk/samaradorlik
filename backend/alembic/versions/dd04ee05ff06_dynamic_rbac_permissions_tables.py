"""dynamic RBAC permissions tables: permissions, role_permissions, user_permission_overrides

Revision ID: dd04ee05ff06
Revises: cc03dd04ee05
Create Date: 2026-05-12 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "dd04ee05ff06"
down_revision: Union[str, tuple, None] = "cc03dd04ee05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ---------------------------------------------------------------------------
# Seed data derived from rbac.py enums (hardcoded to avoid import at migrate time)
# ---------------------------------------------------------------------------

PERMISSION_SEEDS = [
    # key, category, label_uz, label_ru, label_en, description
    ("task:create",           "task",    "Vazifa yaratish",           "Создание задачи",              "Create task",            None),
    ("task:read",             "task",    "Vazifani ko'rish",          "Просмотр задачи",              "Read task",              None),
    ("task:update",           "task",    "Vazifani tahrirlash",       "Редактирование задачи",        "Update task",            None),
    ("task:delete",           "task",    "Vazifani o'chirish",        "Удаление задачи",              "Delete task",            None),
    ("task:assign",           "task",    "Vazifa tayinlash",          "Назначение задачи",            "Assign task",            None),
    ("task:reassign",         "task",    "Vazifani qayta tayinlash",  "Переназначение задачи",        "Reassign task",          None),
    ("task:approve_deadline", "task",    "Muddatni tasdiqlash",       "Утверждение дедлайна",         "Approve deadline",       None),
    ("blocker:create",        "blocker", "To'siq yaratish",           "Создание блокера",             "Create blocker",         None),
    ("blocker:resolve",       "blocker", "To'siqni hal etish",        "Решение блокера",              "Resolve blocker",        None),
    ("report:view",           "report",  "Hisobotni ko'rish",         "Просмотр отчёта",              "View report",            None),
    ("report:export",         "report",  "Hisobotni eksport qilish",  "Экспорт отчёта",               "Export report",          None),
    ("admin:users",           "admin",   "Foydalanuvchilarni boshqarish", "Управление пользователями","Manage users",           None),
    ("admin:departments",     "admin",   "Bo'limlarni boshqarish",    "Управление отделами",          "Manage departments",     None),
    ("admin:settings",        "admin",   "Sozlamalarni boshqarish",   "Управление настройками",       "Manage settings",        None),
    ("admin:audit",           "admin",   "Audit jurnalini ko'rish",   "Просмотр журнала аудита",      "View audit log",         None),
    # new key introduced by this epic
    ("admin:permissions",     "admin",   "Ruxsatlarni boshqarish",    "Управление разрешениями",      "Manage permissions",     "Admin-managed dynamic permissions"),
]

# role → list of permission keys  (mirrors ROLE_PERMISSIONS in rbac.py)
ROLE_PERMISSION_SEEDS = {
    "kuzatuvchi": [
        "task:read",
        "report:view",
        "report:export",
    ],
    "xodim": [
        "task:read",
        "task:update",
        "blocker:create",
        "report:view",
    ],
    "bolim_boshlighi": [
        "task:create",
        "task:read",
        "task:update",
        "task:assign",
        "task:reassign",
        "task:approve_deadline",
        "blocker:create",
        "blocker:resolve",
        "report:view",
        "report:export",
    ],
    "rahbar": [
        "task:create",
        "task:read",
        "task:update",
        "task:delete",
        "task:assign",
        "task:reassign",
        "task:approve_deadline",
        "blocker:create",
        "blocker:resolve",
        "report:view",
        "report:export",
        "admin:users",
        "admin:departments",
        "admin:audit",
    ],
    "super_admin": [
        "task:create",
        "task:read",
        "task:update",
        "task:delete",
        "task:assign",
        "task:reassign",
        "task:approve_deadline",
        "blocker:create",
        "blocker:resolve",
        "report:view",
        "report:export",
        "admin:users",
        "admin:departments",
        "admin:settings",
        "admin:audit",
        "admin:permissions",
    ],
}


def upgrade() -> None:
    # ------------------------------------------------------------------ #
    # 1. Create tables                                                     #
    # ------------------------------------------------------------------ #
    op.create_table(
        "permissions",
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("label_uz", sa.String(128), nullable=False),
        sa.Column("label_ru", sa.String(128), nullable=False),
        sa.Column("label_en", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_permissions_category", "permissions", ["category"])

    op.create_table(
        "role_permissions",
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("permission_key", sa.String(64), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "granted_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["permission_key"],
            ["permissions.key"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("role", "permission_key"),
    )
    op.create_index("ix_role_permissions_role", "role_permissions", ["role"])

    op.create_table(
        "user_permission_overrides",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("permission_key", sa.String(64), nullable=False),
        sa.Column("allow", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "granted_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["permission_key"],
            ["permissions.key"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("user_id", "permission_key"),
    )
    op.create_index(
        "ix_user_permission_overrides_user",
        "user_permission_overrides",
        ["user_id"],
    )

    # ------------------------------------------------------------------ #
    # 2. Seed data (idempotent via ON CONFLICT DO NOTHING)                #
    # ------------------------------------------------------------------ #
    conn = op.get_bind()

    # permissions catalog
    for key, category, label_uz, label_ru, label_en, description in PERMISSION_SEEDS:
        conn.execute(
            sa.text(
                """
                INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
                VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE)
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {
                "key": key,
                "category": category,
                "label_uz": label_uz,
                "label_ru": label_ru,
                "label_en": label_en,
                "description": description,
            },
        )

    # role_permissions
    for role, keys in ROLE_PERMISSION_SEEDS.items():
        for perm_key in keys:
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
    op.drop_table("user_permission_overrides")
    op.drop_index("ix_role_permissions_role", "role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_permissions_category", "permissions")
    op.drop_table("permissions")
