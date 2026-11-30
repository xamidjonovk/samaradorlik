"""dashboard:price_ticker ruxsatini katalog + role_permissions ga seed qilish.

Dashboarddagi avtomatik aylanuvchi narx (ticker) widgetini boshqaradi. Default —
faqat admin (super_admin). Boshqa rollarga admin panelidan beriladi.
Idempotent (ON CONFLICT DO NOTHING).

Revision ID: r5a000region05
Revises: r4a000region04
Create Date: 2026-06-25
"""
from alembic import op
from sqlalchemy import text

revision = "r5a000region05"
down_revision = "r4a000region04"
branch_labels = None
depends_on = None


DASHBOARD_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    ("dashboard:price_ticker", "dashboard", "Narx ticker widgeti",
     "Виджет бегущей строки цен", "Price ticker widget",
     "Dashboarddagi avtomatik aylanuvchi narx (ticker) lavhasi"),
]

# Default — faqat admin.
ROLE_GRANTS = {
    "super_admin": ["dashboard:price_ticker"],
}


def upgrade() -> None:
    conn = op.get_bind()
    # created_at/granted_at set explicitly: depending on how this DB's tables
    # were built (alembic DDL vs. model metadata), the columns may lack a
    # server-side default, so a raw INSERT must supply them.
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
