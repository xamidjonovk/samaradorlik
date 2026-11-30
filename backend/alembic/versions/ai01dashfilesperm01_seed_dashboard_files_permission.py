"""seed dashboard_files:view permission

Registers the "Dashboardga fayllar" permission key. Without this row the module
is invisible to everyone except SUPER_ADMIN: effective permissions for other
roles come from the `permissions` catalogue + `role_permissions` tables, not
from the static ROLE_PERMISSIONS map in shared/core/rbac.py (that map is only
the enum floor the super admin falls back to).

Unlike staff:view this is NOT default-deny — an admin assigns items to ordinary
employees, so xodim/bolim_boshlighi/rahbar need the page by default or the
assignment has nowhere to land. The key stays admin-manageable afterwards.

Revision ID: ai01dashfilesperm01
Revises: ah01dashfiles01
Create Date: 2026-08-03 13:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ai01dashfilesperm01"
down_revision: Union[str, None] = "ah01dashfiles01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ROLES = ("xodim", "bolim_boshlighi", "rahbar")


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system)
            VALUES (
                'dashboard_files:view', 'dashboard',
                'Dashboardga fayllar',
                'Файлы для дашборда',
                'Dashboard files',
                'Admin biriktirgan davriy Excel topshiriqlarini to''ldirish sahifasi',
                false
            )
            ON CONFLICT (key) DO NOTHING
            """
        )
    )

    for role in _ROLES:
        op.execute(
            sa.text(
                """
                INSERT INTO role_permissions (role, permission_key)
                VALUES (:role, 'dashboard_files:view')
                ON CONFLICT (role, permission_key) DO NOTHING
                """
            ).bindparams(role=role)
        )


def downgrade() -> None:
    op.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_key = 'dashboard_files:view'")
    )
    op.execute(
        sa.text(
            "DELETE FROM user_permission_overrides WHERE permission_key = 'dashboard_files:view'"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE key = 'dashboard_files:view'"))
