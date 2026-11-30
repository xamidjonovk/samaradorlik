"""Data reports bounded context — ORM models.

An employee uploads an Excel sheet plus a free-text prompt; the AI turns it
into a chart spec that the dashboard renders. Each upload is a new
DataReportVersion, so "har kuni jadvalni yangilaydi" keeps history and the
charts re-derive from whatever the newest sheet contains.

Visibility is a snapshot: `department_id` is copied off the owner at creation
so a later transfer does not retroactively move the report to a new branch of
the org tree.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class DataReport(Base):
    __tablename__ = "data_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    # The instruction the author gave the AI ("oylik reja va fakt taqqoslansin").
    # Reused verbatim on every re-upload so charts stay comparable across versions.
    prompt: Mapped[str | None] = mapped_column(Text)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    # Snapshot of the owner's department at creation — drives who sees it.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id"), index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    versions: Mapped[list["DataReportVersion"]] = relationship(
        "DataReportVersion",
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="DataReportVersion.version_no.desc()",
    )

    def __repr__(self) -> str:
        return f"<DataReport {self.title}>"


class DataReportVersion(Base):
    __tablename__ = "data_report_versions"
    __table_args__ = (
        UniqueConstraint("report_id", "version_no", name="uq_data_report_versions_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)

    minio_key: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    sheet_name: Mapped[str | None] = mapped_column(String(255))
    # [{"name": "Oy", "type": "text"}, ...] — inferred by the Excel parser.
    columns: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Chart specs with their series already computed server-side, so the
    # frontend renders without knowing the source sheet. See analysis.py.
    charts: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # Short AI bullet points ("Fakt 3-oyda rejadan 12% orqada").
    insights: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    summary: Mapped[str | None] = mapped_column(Text)
    # Non-null when the AI step failed — the version still exists with parsed
    # columns so the upload is never silently lost.
    ai_error: Mapped[str | None] = mapped_column(Text)

    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    report: Mapped["DataReport"] = relationship("DataReport", back_populates="versions")
