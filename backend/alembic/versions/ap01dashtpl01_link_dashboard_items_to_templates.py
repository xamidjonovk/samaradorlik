"""dashboard_items ni hisobot shabloniga bog'lash + yuklama natijalari

Admin «Yangi topshiriq» yaratayotganda hisobot shablonini tanlashi mumkin.
Tanlangan payda shablonning NASHR QILINGAN versiyasi ham yozib qo'yiladi
(`report_template_version_id`) — keyin shablon yangilansa ham shu topshiriq
o'zgarmagan sozlama bilan ishlab turaveradi.

Xodim fayl yuklaganda o'sha versiyaning qoidalari va bloklari faylga
qo'llanadi: natija `dashboard_submissions.template_dashboard` da saqlanadi,
tekshiruv hisoboti esa `template_validation` da. Har davrda yangi yuklama —
yangi qator, ya'ni tarix o'z-o'zidan yig'iladi va grafiklar yangilanadi.

Revision ID: ap01dashtpl01
Revises: ao01reporttpl01
Create Date: 2026-08-05 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "ap01dashtpl01"
down_revision: Union[str, None] = "ao01reporttpl01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SET NULL, not CASCADE: o'chirilgan shablon topshiriqni ham, yuklangan
    # fayllarni ham olib ketmasligi kerak — ular hisobot tarixi.
    op.add_column("dashboard_items", sa.Column("report_template_id", sa.UUID(), nullable=True))
    op.add_column(
        "dashboard_items", sa.Column("report_template_version_id", sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        "fk_dashboard_items_report_template",
        "dashboard_items", "report_templates",
        ["report_template_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_dashboard_items_report_template_version",
        "dashboard_items", "report_template_versions",
        ["report_template_version_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index(
        "ix_dashboard_items_report_template_id", "dashboard_items", ["report_template_id"]
    )

    op.add_column(
        "dashboard_submissions",
        sa.Column("template_dashboard", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "dashboard_submissions",
        sa.Column("template_validation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("dashboard_submissions", "template_validation")
    op.drop_column("dashboard_submissions", "template_dashboard")

    op.drop_index("ix_dashboard_items_report_template_id", table_name="dashboard_items")
    op.drop_constraint(
        "fk_dashboard_items_report_template_version", "dashboard_items", type_="foreignkey"
    )
    op.drop_constraint("fk_dashboard_items_report_template", "dashboard_items", type_="foreignkey")
    op.drop_column("dashboard_items", "report_template_version_id")
    op.drop_column("dashboard_items", "report_template_id")
