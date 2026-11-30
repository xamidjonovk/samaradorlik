"""rename dashboard_files permission labels to "Hisobotlar tahlili"

The sidebar module was renamed, and Ruxsatlarni boshqarish renders the label
straight off the `permissions` row — so leaving the old wording there would
show admins a permission whose name no longer matches any menu.

Keys are untouched: they are referenced from code, role_permissions and
user_permission_overrides, so only the display strings move.

Revision ID: ak01dashfileslabel01
Revises: aj01dashfilesmanage01
Create Date: 2026-08-03 20:10:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ak01dashfileslabel01"
down_revision: Union[str, None] = "aj01dashfilesmanage01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE permissions
            SET label_uz = 'Hisobotlar tahlili',
                label_ru = 'Анализ отчётов',
                label_en = 'Report analysis'
            WHERE key = 'dashboard_files:view'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE permissions
            SET label_uz = 'Hisobotlar tahlili — boshqaruv',
                label_ru = 'Анализ отчётов — управление',
                label_en = 'Report analysis — manage'
            WHERE key = 'dashboard_files:manage'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE permissions
            SET label_uz = 'Dashboardga fayllar',
                label_ru = 'Файлы для дашборда',
                label_en = 'Dashboard files'
            WHERE key = 'dashboard_files:view'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE permissions
            SET label_uz = 'Dashboard ma''lumotlarini boshqarish',
                label_ru = 'Управление данными дашборда',
                label_en = 'Manage dashboard data items'
            WHERE key = 'dashboard_files:manage'
            """
        )
    )
