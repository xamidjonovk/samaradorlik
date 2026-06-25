"""dashboard:region_map ruxsatini katalog + role_permissions ga seed qilish.

Dashboarddagi interaktiv hududiy xarita widgetini boshqaradi. Default —
faqat admin (super_admin). Boshqa rollarga admin panelidan beriladi.
Idempotent (ON CONFLICT DO NOTHING).

Revision ID: r4a000region04
Revises: r3a000region03
Create Date: 2026-06-25
"""
from alembic import op
from sqlalchemy import text

revision = "r4a000region04"
down_revision = "r3a000region03"
branch_labels = None
depends_on = None


DASHBOARD_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    ("dashboard:region_map", "dashboard", "Hududiy xarita widgeti",
     "Виджет региональной карты", "Region map widget",
     "Dashboarddagi interaktiv hududiy xarita widgeti"),
]

# Default — faqat admin.
ROLE_GRANTS = {
    "super_admin": ["dashboard:region_map"],
}


def upgrade() -> None:
    conn = op.get_bind()
    # created_at is set explicitly: depending on how this DB's `permissions`
    # table was built (alembic DDL vs. model metadata), the column may lack a
    # server-side default, so a raw INSERT must supply it.
    perm_insert = text(
        """
        INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system, created_at)
        VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE, NOW())
        ON CONFLICT (key) DO NOTHING
        """
    )
    for key, category, label_uz, label_ru, label_en, description in DASHBOARD_PERMISSIONS:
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
    keys = [p[0] for p in DASHBOARD_PERMISSIONS]
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(
            keys=tuple(keys)
        )
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key IN :keys").bindparams(keys=tuple(keys))
    )
