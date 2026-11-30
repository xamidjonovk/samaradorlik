"""Seed initiative permissions into catalog + role_permissions.

New catalog keys:
  initiative:view          — all roles (default-allow)
  initiative:create        — all roles
  initiative:approve       — bolim_boshlighi, rahbar, super_admin
  initiative:share         — bolim_boshlighi, rahbar, super_admin
  initiative:manage_files  — all roles

Idempotent: re-running upgrade is a no-op (ON CONFLICT DO NOTHING).
Downgrade removes the inserted rows.

Revision ID: w2a000init02
Revises: w1a000init01
Create Date: 2026-06-30 00:01:00.000000
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "w2a000init02"
down_revision: Union[str, tuple, None] = "w1a000init01"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


INITIATIVE_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    (
        "initiative:view",
        "initiative",
        "Tashabbuslarni ko'rish",
        "Просмотр инициатив",
        "View initiatives",
        None,
    ),
    (
        "initiative:create",
        "initiative",
        "Tashabbus yaratish",
        "Создание инициативы",
        "Create initiative",
        None,
    ),
    (
        "initiative:approve",
        "initiative",
        "Tashabbusni tasdiqlash",
        "Утверждение инициативы",
        "Approve initiative",
        None,
    ),
    (
        "initiative:share",
        "initiative",
        "Tashabbusni ulashish",
        "Поделиться инициативой",
        "Share initiative",
        None,
    ),
    (
        "initiative:manage_files",
        "initiative",
        "Tashabbus fayllarini boshqarish",
        "Управление файлами инициативы",
        "Manage initiative files",
        None,
    ),
]

# Roles that get all basic permissions (view + create + manage_files).
ALL_ROLES = ["kuzatuvchi", "xodim", "bolim_boshlighi", "rahbar", "super_admin"]

# Roles that get elevated permissions (approve + share).
ELEVATED_ROLES = ["bolim_boshlighi", "rahbar", "super_admin"]

ROLE_GRANTS = (
    # (role, permission_key)
    [(role, "initiative:view") for role in ALL_ROLES]
    + [(role, "initiative:create") for role in ALL_ROLES]
    + [(role, "initiative:manage_files") for role in ALL_ROLES]
    + [(role, "initiative:approve") for role in ELEVATED_ROLES]
    + [(role, "initiative:share") for role in ELEVATED_ROLES]
)


def upgrade() -> None:
    conn = op.get_bind()

    perm_insert = text(
        """
        INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system, created_at)
        VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE, now())
        ON CONFLICT (key) DO NOTHING
        """
    )
    for key, category, label_uz, label_ru, label_en, description in INITIATIVE_PERMISSIONS:
        conn.execute(
            perm_insert,
            {
                "key": key,
                "category": category,
                "label_uz": label_uz,
                "label_ru": label_ru,
                "label_en": label_en,
                "description": description,
            },
        )

    role_insert = text(
        """
        INSERT INTO role_permissions (role, permission_key, granted_at)
        VALUES (:role, :permission_key, now())
        ON CONFLICT (role, permission_key) DO NOTHING
        """
    )
    for role, perm_key in ROLE_GRANTS:
        conn.execute(role_insert, {"role": role, "permission_key": perm_key})


def downgrade() -> None:
    conn = op.get_bind()

    keys = [p[0] for p in INITIATIVE_PERMISSIONS]
    for role, perm_key in ROLE_GRANTS:
        conn.execute(
            text(
                "DELETE FROM role_permissions WHERE role = :role AND permission_key = :perm_key"
            ),
            {"role": role, "perm_key": perm_key},
        )
    for key in keys:
        conn.execute(
            text("DELETE FROM permissions WHERE key = :key"),
            {"key": key},
        )
