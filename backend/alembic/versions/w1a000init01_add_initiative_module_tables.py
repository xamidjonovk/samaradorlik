"""add initiative module tables (4 tables: initiatives, initiative_files, initiative_shares, initiative_status_changes)

Revision ID: w1a000init01
Revises: v1a000voffice03
Create Date: 2026-06-30 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "w1a000init01"
down_revision: Union[str, tuple, None] = "v1a000voffice03"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    # Create the initiativestatus enum (idempotent DO-block mirrors startupstatus pattern)
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE initiativestatus AS ENUM ('draft', 'new', 'approved', 'rejected');
        EXCEPTION WHEN duplicate_object THEN null; END $$;
        """
    )

    op.create_table(
        "initiatives",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "draft", "new", "approved", "rejected",
                name="initiativestatus",
                create_type=False,
            ),
            nullable=False,
            server_default="draft",
        ),
        sa.Column("creator_user_id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["creator_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_initiatives_status", "initiatives", ["status"])
    op.create_index("ix_initiatives_creator_user_id", "initiatives", ["creator_user_id"])
    op.create_index("ix_initiatives_department_id", "initiatives", ["department_id"])
    op.create_index("ix_initiatives_deleted_at", "initiatives", ["deleted_at"])

    op.create_table(
        "initiative_files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("initiative_id", sa.UUID(), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("minio_key", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["initiative_id"], ["initiatives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_initiative_files_initiative_id", "initiative_files", ["initiative_id"]
    )

    op.create_table(
        "initiative_shares",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("initiative_id", sa.UUID(), nullable=False),
        sa.Column("target_department_id", sa.UUID(), nullable=True),
        sa.Column("target_user_id", sa.UUID(), nullable=True),
        sa.Column("shared_by", sa.UUID(), nullable=False),
        sa.Column(
            "shared_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["initiative_id"], ["initiatives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["target_department_id"], ["departments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["shared_by"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_initiative_shares_initiative_id", "initiative_shares", ["initiative_id"]
    )
    op.create_index(
        "ix_initiative_shares_target_department_id",
        "initiative_shares",
        ["target_department_id"],
    )
    op.create_index(
        "ix_initiative_shares_target_user_id",
        "initiative_shares",
        ["target_user_id"],
    )

    op.create_table(
        "initiative_status_changes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("initiative_id", sa.UUID(), nullable=False),
        sa.Column(
            "from_status",
            postgresql.ENUM(
                "draft", "new", "approved", "rejected",
                name="initiativestatus",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "to_status",
            postgresql.ENUM(
                "draft", "new", "approved", "rejected",
                name="initiativestatus",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.UUID(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["initiative_id"], ["initiatives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_initiative_status_changes_initiative_id",
        "initiative_status_changes",
        ["initiative_id"],
    )


def downgrade() -> None:
    op.drop_table("initiative_status_changes")
    op.drop_table("initiative_shares")
    op.drop_table("initiative_files")
    op.drop_table("initiatives")
    op.execute("DROP TYPE IF EXISTS initiativestatus")
