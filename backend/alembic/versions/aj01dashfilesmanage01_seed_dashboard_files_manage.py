"""seed dashboard_files:manage permission

Splits the "Dashboardga fayllar" admin screen off admin:settings and onto its
own key, so it can be handed out from Ruxsatlarni boshqarish without also
opening every other system setting.

Existing access is preserved rather than reset: every role that already holds
admin:settings gets the new key, because those roles could reach the screen
before this migration and a permission split should not quietly revoke it.

Revision ID: aj01dashfilesmanage01
Revises: ai01dashfilesperm01
Create Date: 2026-08-03 19:30:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "aj01dashfilesmanage01"
down_revision: Union[str, None] = "ai01dashfilesperm01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
            VALUES (
                'dashboard_files:manage', 'dashboard',
                'Dashboard ma''lumotlarini boshqarish',
                'Управление данными дашборда',
                'Manage dashboard data items',
                'Xodimlarga davriy Excel topshiriqlarini biriktirish, kategoriya va shablon boshqaruvi',
                false
            )
            ON CONFLICT (key) DO NOTHING
            """
        )
    )

    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role, permission_key)
            SELECT role, 'dashboard_files:manage'
            FROM role_permissions
            WHERE permission_key = 'admin:settings'
            ON CONFLICT (role, permission_key) DO NOTHING
            """
        )
    )

    # Same reasoning for per-user grants: an override that opened the screen
    # keeps opening it.
    op.execute(
        sa.text(
            """
            INSERT INTO user_permission_overrides (user_id, permission_key, allow)
            SELECT user_id, 'dashboard_files:manage', true
            FROM user_permission_overrides
            WHERE permission_key = 'admin:settings' AND allow = true
            ON CONFLICT (user_id, permission_key) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM user_permission_overrides "
            "WHERE permission_key = 'dashboard_files:manage'"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_key = 'dashboard_files:manage'"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE key = 'dashboard_files:manage'"))
