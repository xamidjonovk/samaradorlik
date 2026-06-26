"""virtual_office:view / :manage ruxsatlarini katalog + role_permissions ga seed.

Idempotent (ON CONFLICT DO NOTHING). Sidebar submenusi `virtual_office:view`
bilan boshqariladi; ovoz/chat orqali topshiriq yaratish `virtual_office:manage`.
Raxbar + bo'lim boshlig'i ofis egasi — ikkala ruxsatni oladi.

Revision ID: s2a000voffice02
Revises: s1a000voffice01
Create Date: 2026-06-26
"""
from alembic import op
from sqlalchemy import text

revision = "s2a000voffice02"
down_revision = "s1a000voffice01"
branch_labels = None
depends_on = None


VO_PERMISSIONS = [
    ("virtual_office:view", "virtual_office", "Virtual ofisni ko'rish",
     "Просмотр виртуального офиса", "View virtual office", "Ovozli kotib + dinamik ofis tuzilmasi"),
    ("virtual_office:manage", "virtual_office", "Virtual ofis — topshiriq yaratish",
     "Виртуальный офис — создание задач", "Virtual office — create tasks",
     "Ovoz/chat orqali topshiriq belgilash"),
]

ROLE_GRANTS = {
    "bolim_boshlighi": ["virtual_office:view", "virtual_office:manage"],
    "rahbar": ["virtual_office:view", "virtual_office:manage"],
    "super_admin": ["virtual_office:view", "virtual_office:manage"],
}


def upgrade() -> None:
    conn = op.get_bind()
    perm_insert = text(
        """
        INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system, created_at)
        VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE, NOW())
        ON CONFLICT (key) DO NOTHING
        """
    )
    for key, category, label_uz, label_ru, label_en, description in VO_PERMISSIONS:
        conn.execute(perm_insert, {
            "key": key, "category": category, "label_uz": label_uz,
            "label_ru": label_ru, "label_en": label_en, "description": description,
        })
    role_insert = text(
        """
        INSERT INTO role_permissions (role, permission_key, granted_at)
        VALUES (:role, :permission_key, NOW())
        ON CONFLICT DO NOTHING
        """
    )
    for role, perms in ROLE_GRANTS.items():
        for perm in perms:
            conn.execute(role_insert, {"role": role, "permission_key": perm})


def downgrade() -> None:
    conn = op.get_bind()
    keys = [p[0] for p in VO_PERMISSIONS]
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(keys=tuple(keys))
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key IN :keys").bindparams(keys=tuple(keys))
    )
