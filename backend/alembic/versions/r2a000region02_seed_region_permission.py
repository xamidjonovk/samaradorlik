"""region:view ruxsatini katalog + role_permissions ga seed qilish.

Idempotent (ON CONFLICT DO NOTHING). Sidebar submenusi shu ruxsat bilan
boshqariladi (admin panelidan rol/foydalanuvchi darajasida o'zgartiriladi).

Revision ID: r2a000region02
Revises: r1a000region01
Create Date: 2026-06-25
"""
from alembic import op
from sqlalchemy import text

revision = "r2a000region02"
down_revision = "r1a000region01"
branch_labels = None
depends_on = None


REGION_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    ("region:view", "region", "Hududiy tahlilni ko'rish", "Просмотр региональной аналитики",
     "View regional analytics", "Toshkent viloyati hududiy analitik platformasi"),
]

# region_analyzer faqat ko'rish (read-only) platformasi — barcha asosiy rollarga beriladi.
ROLE_GRANTS = {
    "kuzatuvchi": ["region:view"],
    "xodim": ["region:view"],
    "reviewer": ["region:view"],
    "bolim_boshlighi": ["region:view"],
    "rahbar": ["region:view"],
    "super_admin": ["region:view"],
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
    for key, category, label_uz, label_ru, label_en, description in REGION_PERMISSIONS:
        conn.execute(perm_insert, {
            "key": key, "category": category, "label_uz": label_uz,
            "label_ru": label_ru, "label_en": label_en, "description": description,
        })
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
    keys = [p[0] for p in REGION_PERMISSIONS]
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(
            keys=tuple(keys)
        )
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key IN :keys").bindparams(keys=tuple(keys))
    )
