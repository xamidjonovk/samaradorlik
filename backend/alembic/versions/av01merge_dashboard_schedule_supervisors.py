"""merge dashboard schedule and task supervisors heads

Revision ID: av01merge_dash_sched
Revises: au03dashschedule, zz04merge_dash_sup
Create Date: 2026-08-14
"""
from typing import Sequence, Union


revision: str = "av01merge_dash_sched"
down_revision: Union[str, tuple[str, str], None] = (
    "au03dashschedule",
    "zz04merge_dash_sup",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Join the two already-applied schema branches without changing data."""


def downgrade() -> None:
    """Split the revision graph; parent migrations remain applied."""
