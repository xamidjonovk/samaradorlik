"""org_tree:view ruxsatini katalog + role_permissions ga seed qilish.

Tashkiliy daraxt sahifasini (bo'lim → xodim → joriy ish hajmi) boshqaradi.
Default — faqat admin (super_admin). Boshqa rollarga (masalan bo'lim
boshlig'i) admin panelidan beriladi. Idempotent (ON CONFLICT DO NOTHING).

Bu migration ayni vaqtda ikkita ochiq head'ni (i3j4k5l6m7n8 + t1a000profile01)
birlashtiradi, shunda daraxt yagona head'ga keladi.

Revision ID: u1a000orgtree01
Revises: i3j4k5l6m7n8, t1a000profile01
Create Date: 2026-06-29
"""
from alembic import op
from sqlalchemy import text

revision = "u1a000orgtree01"
down_revision = ("i3j4k5l6m7n8", "t1a000profile01")
branch_labels = None
depends_on = None


ORG_TREE_PERMISSIONS = [
    # key, category, label_uz, label_ru, label_en, description
    ("org_tree:view", "org_tree", "Tashkiliy daraxt",
     "Организационное дерево", "Organization tree",
     "Bo'lim ierarxiyasi, xodimlar va ularning joriy ish hajmini daraxt ko'rinishida ko'rish"),
]

# Default — faqat admin.
ROLE_GRANTS = {
    "super_admin": ["org_tree:view"],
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
    for key, category, label_uz, label_ru, label_en, description in ORG_TREE_PERMISSIONS:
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
    keys = [p[0] for p in ORG_TREE_PERMISSIONS]
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(
            keys=tuple(keys)
        )
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key IN :keys").bindparams(keys=tuple(keys))
    )
