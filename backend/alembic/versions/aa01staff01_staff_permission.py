"""seed staff:view permission

Registers the staff monitoring module's permission key. Deliberately seeds
NO role_permissions rows: the module is default-deny and must be granted
per-user via the admin permission manager (spec decision #8). Super admin
still reaches it through the enum floor in permissions/service.py.

Revision ID: aa01staff01
Revises: ab01jobtitle01
Create Date: 2026-07-31
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "aa01staff01"
down_revision = "ab01jobtitle01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
            VALUES (
                'staff:view', 'staff',
                'Xodimlar nazoratini ko''rish',
                'Просмотр мониторинга сотрудников',
                'View staff monitoring',
                'Bo''lim xodimlarining faollik ko''rsatkichlarini ko''rish',
                false
            )
            ON CONFLICT (key) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM role_permissions WHERE permission_key = 'staff:view'"))
    op.execute(sa.text("DELETE FROM user_permission_overrides WHERE permission_key = 'staff:view'"))
    op.execute(sa.text("DELETE FROM permissions WHERE key = 'staff:view'"))
