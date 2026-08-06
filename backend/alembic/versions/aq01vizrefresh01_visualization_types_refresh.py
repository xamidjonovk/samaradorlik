"""Blok turlarini tozalash: takrorlarni olib tashlash + yangi turlar

Olib tashlanadi (bir xil rasm chizardi):
  * `comparison`        → `grouped_bar`
  * `period_comparison` → `grouped_bar`
  * `percentage_change` → `line`

Qo'shiladi: `spline`, `radar`, `scatter`, `histogram`.

Postgres enum'dan qiymat o'chirib bo'lmaydi, shuning uchun yangi tur yaratilib,
ustun unga ko'chiriladi va eskisi tashlanadi. Mavjud qatorlar yo'qolmaydi —
CASE orqali yangi turga o'giriladi.

Revision ID: aq01vizrefresh01
Revises: ap01dashtpl01
"""
from __future__ import annotations

from alembic import op

revision = "aq01vizrefresh01"
down_revision = "ap01dashtpl01"
branch_labels = None
depends_on = None

ENUM = "reporttemplatevisualizationtype"

NEW_TYPES = [
    "kpi",
    "bar",
    "horizontal_bar",
    "line",
    "spline",
    "area",
    "pie",
    "donut",
    "grouped_bar",
    "stacked_bar",
    "plan_vs_actual",
    "radar",
    "scatter",
    "histogram",
    "table",
    "ranking_table",
    "top_performers",
    "bottom_performers",
    "heatmap",
]

OLD_TYPES = [
    "kpi",
    "bar",
    "horizontal_bar",
    "line",
    "area",
    "pie",
    "donut",
    "grouped_bar",
    "stacked_bar",
    "table",
    "ranking_table",
    "top_performers",
    "bottom_performers",
    "plan_vs_actual",
    "percentage_change",
    "period_comparison",
    "comparison",
    "heatmap",
]

#: Eski qiymat → yangi qiymat. Ro'yxatda yo'q turlar o'zgarishsiz ko'chadi.
FORWARD = {
    "comparison": "grouped_bar",
    "period_comparison": "grouped_bar",
    "percentage_change": "line",
}

#: Orqaga qaytishda yangi turlar eng yaqin eski turga tushadi — aks holda
#: downgrade ma'lumotni yo'qotardi.
BACKWARD = {
    "spline": "line",
    "radar": "bar",
    "scatter": "bar",
    "histogram": "bar",
}


def _swap(new_values: list[str], mapping: dict[str, str]) -> None:
    values = ", ".join(f"'{v}'" for v in new_values)
    cases = " ".join(
        f"WHEN '{old}' THEN '{new}'" for old, new in mapping.items()
    )
    using = (
        f"(CASE viz_type::text {cases} ELSE viz_type::text END)::{ENUM}_new"
        if cases
        else f"viz_type::text::{ENUM}_new"
    )
    op.execute(f"CREATE TYPE {ENUM}_new AS ENUM ({values})")
    op.execute(
        "ALTER TABLE report_template_visualizations "
        f"ALTER COLUMN viz_type TYPE {ENUM}_new USING {using}"
    )
    op.execute(f"DROP TYPE {ENUM}")
    op.execute(f"ALTER TYPE {ENUM}_new RENAME TO {ENUM}")


def upgrade() -> None:
    _swap(NEW_TYPES, FORWARD)


def downgrade() -> None:
    _swap(OLD_TYPES, BACKWARD)
