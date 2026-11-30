"""add report_templates + report_template_versions + report_template_visualizations

Admin hisobot shablonlari: namunaviy Excel fayl bo'yicha kutilayotgan tuzilma,
tekshiruv qoidalari, grafik/KPI bloklari va dashboard joylashuvi tavsiflanadi.
Har bir nashr qilingan versiya o'zgarmas — kelajakdagi davriy topshiriq aynan
o'sha versiyaga bog'lanadi, shuning uchun tahrir yangi qoralama versiya ochadi.

Shu bilan birga daraxtdagi uchta ochiq head birlashtiriladi
(ad1d000merge01 + af01merge_final_single_head + an01reportdashboard01), shunda
`alembic upgrade head` yana yagona head'ga keladi.

Revision ID: ao01reporttpl01
Revises: ad1d000merge01, af01merge_final_single_head, an01reportdashboard01
Create Date: 2026-08-05 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

revision: str = "ao01reporttpl01"
down_revision: Union[str, Sequence[str], None] = (
    "ad1d000merge01",
    "af01merge_final_single_head",
    "an01reportdashboard01",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


VISUALIZATION_TYPES = (
    "kpi", "bar", "horizontal_bar", "line", "area", "pie", "donut",
    "grouped_bar", "stacked_bar", "table", "ranking_table",
    "top_performers", "bottom_performers", "plan_vs_actual",
    "percentage_change", "period_comparison", "comparison", "heatmap",
)

# key, category, label_uz, label_ru, label_en, description
PERMISSIONS = [
    ("report_template:view", "report_template", "Hisobot shablonlarini ko'rish",
     "Просмотр шаблонов отчётов", "View report templates",
     "Hisobot shablonlari ro'yxati, versiyalari va oldindan ko'rinishi"),
    ("report_template:create", "report_template", "Hisobot shabloni yaratish",
     "Создание шаблона отчёта", "Create report template",
     "Yangi shablon yaratish va mavjudidan nusxa olish"),
    ("report_template:update", "report_template", "Hisobot shablonini tahrirlash",
     "Редактирование шаблона отчёта", "Update report template",
     "Qoralama versiyani tahrirlash: namunaviy fayl, bloklar, qoidalar, layout"),
    ("report_template:publish", "report_template", "Hisobot shablonini nashr qilish",
     "Публикация шаблона отчёта", "Publish report template",
     "Qoralama versiyani nashr qilib, shablonni faol holatga o'tkazish"),
    ("report_template:archive", "report_template", "Hisobot shablonini arxivlash",
     "Архивирование шаблона отчёта", "Archive report template",
     "Shablonni arxivga olish va arxivdan qaytarish"),
    ("report_template:delete", "report_template", "Hisobot shablonini o'chirish",
     "Удаление шаблона отчёта", "Delete report template",
     "Faqat hech qachon nashr qilinmagan qoralama shablonni o'chirish"),
    ("report_template:manage_versions", "report_template", "Shablon versiyalarini boshqarish",
     "Управление версиями шаблона", "Manage template versions",
     "Yangi qoralama versiya ochish va qoralama versiyani o'chirish"),
]

# Default — faqat admin. Boshqa rollarga admin panelidan beriladi.
ROLE_GRANTS = {"super_admin": [key for key, *_ in PERMISSIONS]}


def upgrade() -> None:
    # Postgres has no "CREATE TYPE IF NOT EXISTS" — DO block + duplicate_object
    # catch is the idiom used by every other enum migration here.
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE reporttemplatestatus AS ENUM ('draft', 'active', 'archived'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE reporttemplateversionstatus AS ENUM ('draft', 'published', 'archived'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )
    values = ", ".join(f"'{v}'" for v in VISUALIZATION_TYPES)
    op.execute(
        "DO $$ BEGIN "
        f"CREATE TYPE reporttemplatevisualizationtype AS ENUM ({values}); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )

    op.create_table(
        "report_templates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "draft", "active", "archived",
                name="reporttemplatestatus", create_type=False,
            ),
            nullable=False,
            server_default="draft",
        ),
        # No FK: report_templates ↔ report_template_versions reference each
        # other, and a circular constraint would need deferred checks on every
        # insert. The service keeps the pointer honest.
        sa.Column("current_version_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_report_templates_code"),
    )
    op.create_index("ix_report_templates_code", "report_templates", ["code"])
    op.create_index("ix_report_templates_status", "report_templates", ["status"])
    op.create_index("ix_report_templates_category", "report_templates", ["category"])
    op.create_index(
        "ix_report_templates_status_category", "report_templates", ["status", "category"]
    )
    # Case-insensitive uniqueness — `code` is a machine key a future task
    # picker resolves, so "SANOAT" and "sanoat" must not both exist.
    op.execute(
        "CREATE UNIQUE INDEX uq_report_templates_lower_code "
        "ON report_templates (lower(code))"
    )

    op.create_table(
        "report_template_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "draft", "published", "archived",
                name="reporttemplateversionstatus", create_type=False,
            ),
            nullable=False,
            server_default="draft",
        ),
        sa.Column("sample_minio_key", sa.String(length=512), nullable=True),
        sa.Column("sample_filename", sa.String(length=255), nullable=True),
        sa.Column("sample_size_bytes", sa.Integer(), nullable=True),
        sa.Column("sample_content_type", sa.String(length=160), nullable=True),
        sa.Column("sample_sha256", sa.String(length=64), nullable=True),
        sa.Column("sample_meta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        # Chart-ready results computed once (at publish) so opening a dashboard
        # never re-parses the workbook.
        sa.Column("preview_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "expected_structure", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "validation_rules", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "dashboard_layout", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("change_description", sa.Text(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["template_id"], ["report_templates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "version_no", name="uq_report_template_versions_no"),
    )
    op.create_index(
        "ix_report_template_versions_template_id", "report_template_versions", ["template_id"]
    )
    op.create_index("ix_report_template_versions_status", "report_template_versions", ["status"])

    op.create_table(
        "report_template_visualizations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("subtitle", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "viz_type",
            postgresql.ENUM(
                *VISUALIZATION_TYPES,
                name="reporttemplatevisualizationtype", create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "source_mapping", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "transform_config", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "display_config", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "layout_config", postgresql.JSONB(astext_type=sa.Text()),
            nullable=False, server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id"], ["report_template_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_report_template_visualizations_version_id",
        "report_template_visualizations", ["version_id"],
    )
    op.create_index(
        "ix_rt_visualizations_version_order",
        "report_template_visualizations", ["version_id", "order_index"],
    )

    # ── permissions (idempotent) ────────────────────────────────────────────
    conn = op.get_bind()
    perm_insert = text(
        """
        INSERT INTO permissions (key, category, label_uz, label_ru, label_en, description, is_system, created_at)
        VALUES (:key, :category, :label_uz, :label_ru, :label_en, :description, TRUE, NOW())
        ON CONFLICT (key) DO NOTHING
        """
    )
    for key, category, label_uz, label_ru, label_en, description in PERMISSIONS:
        conn.execute(perm_insert, {
            "key": key, "category": category, "label_uz": label_uz,
            "label_ru": label_ru, "label_en": label_en, "description": description,
        })

    role_insert = text(
        """
        INSERT INTO role_permissions (role, permission_key, granted_at)
        VALUES (:role, :permission_key, NOW())
        ON CONFLICT DO NOTHING
        """
    )
    for role, perms in ROLE_GRANTS.items():
        for perm in perms:
            conn.execute(role_insert, {"role": role, "permission_key": perm})


def downgrade() -> None:
    conn = op.get_bind()
    keys = tuple(key for key, *_ in PERMISSIONS)
    conn.execute(
        text("DELETE FROM role_permissions WHERE permission_key = ANY(:keys)"),
        {"keys": list(keys)},
    )
    conn.execute(
        text("DELETE FROM permissions WHERE key = ANY(:keys)"), {"keys": list(keys)}
    )

    op.drop_index("ix_rt_visualizations_version_order", table_name="report_template_visualizations")
    op.drop_index(
        "ix_report_template_visualizations_version_id",
        table_name="report_template_visualizations",
    )
    op.drop_table("report_template_visualizations")

    op.drop_index("ix_report_template_versions_status", table_name="report_template_versions")
    op.drop_index("ix_report_template_versions_template_id", table_name="report_template_versions")
    op.drop_table("report_template_versions")

    op.execute("DROP INDEX IF EXISTS uq_report_templates_lower_code")
    op.drop_index("ix_report_templates_status_category", table_name="report_templates")
    op.drop_index("ix_report_templates_category", table_name="report_templates")
    op.drop_index("ix_report_templates_status", table_name="report_templates")
    op.drop_index("ix_report_templates_code", table_name="report_templates")
    op.drop_table("report_templates")

    op.execute("DROP TYPE IF EXISTS reporttemplatevisualizationtype")
    op.execute("DROP TYPE IF EXISTS reporttemplateversionstatus")
    op.execute("DROP TYPE IF EXISTS reporttemplatestatus")
