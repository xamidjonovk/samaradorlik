"""activity_weights table + seed, and the audit_logs heatmap index

Weights are seeded but intentionally have no admin UI: the right numbers are
unknowable before real data exists (spec decision #3). Tune with
`UPDATE activity_weights SET weight = N WHERE action = '...'`.

The composite (user_id, created_at) index is what makes a per-user time series
cheap; today user_id is not indexed at all.

Revision ID: aa01staff03
Revises: aa01staff02
Create Date: 2026-07-31
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "aa01staff03"
down_revision = "aa01staff02"
branch_labels = None
depends_on = None

# (action, category, weight, label_uz)
SEED = [
    ("login", "auth", 1, "Tizimga kirish"),
    ("created", "task", 8, "Topshiriq yaratildi"),
    ("updated", "task", 3, "Topshiriq tahrirlandi"),
    ("status_changed", "task", 5, "Holat o'zgartirildi"),
    ("assignee_status_changed", "task", 5, "Ijrochi holati o'zgardi"),
    ("assignees_updated", "task", 4, "Ijrochilar o'zgartirildi"),
    ("response_submitted", "task", 10, "Javob yuborildi"),
    ("assignee_reviewed", "task", 7, "Ijro ko'rib chiqildi"),
    ("approval_decided", "task", 7, "Tasdiq qarori"),
    ("file_uploaded", "task", 4, "Fayl yuklandi"),
    ("file_deleted", "task", 1, "Fayl o'chirildi"),
    ("cancelled", "task", 3, "Bekor qilindi"),
    ("resolved", "other", 8, "To'siq hal qilindi"),
    ("rejected", "other", 4, "Rad etildi"),
    ("approved", "other", 6, "Tasdiqlandi"),
    ("executor_removal_requested", "other", 3, "Ijrochini olib tashlash so'raldi"),
    ("password_changed", "auth", 1, "Parol o'zgartirildi"),
]


def upgrade() -> None:
    op.create_table(
        "activity_weights",
        sa.Column("action", sa.String(50), primary_key=True),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("label_uz", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.bulk_insert(
        sa.table(
            "activity_weights",
            sa.column("action", sa.String),
            sa.column("category", sa.String),
            sa.column("weight", sa.Integer),
            sa.column("label_uz", sa.String),
        ),
        [{"action": a, "category": c, "weight": w, "label_uz": l} for a, c, w, l in SEED],
    )
    op.create_index(
        "ix_audit_logs_user_created", "audit_logs", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_user_created", table_name="audit_logs")
    op.drop_table("activity_weights")
