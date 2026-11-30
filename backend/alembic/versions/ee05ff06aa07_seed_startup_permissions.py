"""Seed startup permissions into catalog + role_permissions.

Idempotent: re-running upgrade is a no-op (ON CONFLICT DO NOTHING).
Downgrade removes the inserted rows.

Revision ID: ee05ff06aa07
Revises: dd04ee05ff06
Create Date: 2026-05-12
"""
from alembic import op
from sqlalchemy import text

revision = "ee05ff06aa07"
down_revision = "dd04ee05ff06"
branch_labels = None
depends_on = None


STARTUP_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    ("startup:read",            "startup", "Startaplarni ko'rish",       "Просмотр стартапов",       "Read startups",          None),
    ("startup:create",          "startup", "Startup yaratish",           "Создание стартапа",        "Create startup",         None),
    ("startup:update",          "startup", "Startupni tahrirlash",       "Редактирование стартапа",  "Update startup",         None),
    ("startup:delete",          "startup", "Startupni o'chirish",        "Удаление стартапа",        "Delete startup",         None),
    ("startup:transition",      "startup", "Startup holatini o'zgartirish", "Смена статуса стартапа", "Transition startup status", None),
    ("startup:manage_files",    "startup", "Startup fayllarini boshqarish", "Управление файлами стартапа", "Manage startup files", None),
    ("startup:manage_members",  "startup", "Startup a'zolarini boshqarish", "Управление участниками стартапа", "Manage startup members", None),
]


ROLE_GRANTS = {
    "kuzatuvchi": ["startup:read"],
    "xodim": [
        "startup:read",
        "startup:create",
        "startup:update",
        "startup:transition",
        "startup:manage_files",
        "startup:manage_members",
    ],
    "bolim_boshlighi": [
        "startup:read",
        "startup:create",
        "startup:update",
        "startup:delete",
        "startup:transition",
        "startup:manage_files",
        "startup:manage_members",
    ],
    "rahbar": [
        "startup:read",
        "startup:create",
        "startup:update",
        "startup:delete",
        "startup:transition",
        "startup:manage_files",
        "startup:manage_members",
    ],
    "super_admin": [
        "startup:read",
        "startup:create",
        "startup:update",
        "startup:delete",
        "startup:transition",
        "startup:manage_files",
        "startup:manage_members",
    ],
}


def upgrade() -> None:
    conn = op.get_bind()
    perm_insert = text(
        """
        INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
        VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE)
        ON CONFLICT (key) DO NOTHING
        """
    )
    for key, category, label_uz, label_ru, label_en, description in STARTUP_PERMISSIONS:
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
        INSERT INTO role_permissions (role, permission_key)
        VALUES (:role, :permission_key)
        ON CONFLICT DO NOTHING
        """
    )
    for role, perms in ROLE_GRANTS.items():
        for perm in perms:
            conn.execute(role_insert, {"role": role, "permission_key": perm})


def downgrade() -> None:
    conn = op.get_bind()
    keys = [p[0] for p in STARTUP_PERMISSIONS]
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(
            keys=tuple(keys)
        ).execution_options(autocommit=False)
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key IN :keys").bindparams(
            keys=tuple(keys)
        )
    )
