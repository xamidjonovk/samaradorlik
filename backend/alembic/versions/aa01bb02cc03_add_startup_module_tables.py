"""add startup module tables (5 tables: startups, startup_links, startup_files, startup_members, startup_status_changes)

Merges heads e1f2a3b4c5d6 and c1d2e3f4a5b6 and adds startup module tables.

Revision ID: aa01bb02cc03
Revises: e1f2a3b4c5d6, c1d2e3f4a5b6
Create Date: 2026-05-12 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "aa01bb02cc03"
down_revision: Union[str, tuple, None] = ("e1f2a3b4c5d6", "c1d2e3f4a5b6")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create the startup status enum (idempotent — same pattern as audio pipeline)
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE startupstatus AS ENUM ('idea', 'mvp', 'dev', 'prod');
        EXCEPTION WHEN duplicate_object THEN null; END $$;
        """
    )

    op.create_table(
        "startups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("idea", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "idea", "mvp", "dev", "prod",
                name="startupstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="idea",
        ),
        sa.Column("department_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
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
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_startups_status", "startups", ["status"])
    op.create_index("ix_startups_department_id", "startups", ["department_id"])
    op.create_index("ix_startups_deleted_at", "startups", ["deleted_at"])
    op.create_index("ix_startups_title", "startups", ["title"])

    op.create_table(
        "startup_links",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("startup_id", sa.UUID(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("label", sa.String(255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["startup_id"], ["startups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_startup_links_startup_id", "startup_links", ["startup_id"])

    op.create_table(
        "startup_files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("startup_id", sa.UUID(), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("minio_key", sa.Text(), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["startup_id"], ["startups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_startup_files_startup_id", "startup_files", ["startup_id"])

    op.create_table(
        "startup_members",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("startup_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_label", sa.String(100), nullable=False),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["startup_id"], ["startups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("startup_id", "user_id", name="uq_startup_members_startup_user"),
    )
    op.create_index("ix_startup_members_startup_id", "startup_members", ["startup_id"])

    op.create_table(
        "startup_status_changes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("startup_id", sa.UUID(), nullable=False),
        sa.Column(
            "from_status",
            postgresql.ENUM(
                "idea", "mvp", "dev", "prod",
                name="startupstatus",
                create_type=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "to_status",
            postgresql.ENUM(
                "idea", "mvp", "dev", "prod",
                name="startupstatus",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("changed_by", sa.UUID(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["startup_id"], ["startups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_startup_status_changes_startup_id", "startup_status_changes", ["startup_id"]
    )


def downgrade() -> None:
    op.drop_table("startup_status_changes")
    op.drop_table("startup_members")
    op.drop_table("startup_files")
    op.drop_table("startup_links")
    op.drop_table("startups")
    op.execute("DROP TYPE IF EXISTS startupstatus")
