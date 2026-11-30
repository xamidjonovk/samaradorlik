"""Dashboard files bounded context — ORM models.

An admin registers an *item*: a recurring data request aimed at one employee
("har oy savdo hisobotini yubor"), optionally filed under a category and
optionally shipped with a template Excel the employee downloads and fills in.

The employee answers with a *submission*: a title, the filled Excel and an
optional extra instruction. The LLM turns all of that — the admin's prompt, the
employee's prompt and the sheet — into a text summary the employee may edit and
then approve. Approved summaries are the tickets shown at the bottom of the
dashboard.

`period` drives the nag loop: `next_notify_at` is the moment the assignee is
reminded again, and it keeps advancing until an approved submission exists for
the current cycle (see app/celery/tasks/dashboard_items.py).
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class DashboardPeriod(str, enum.Enum):
    """How often the assignee is asked again. Same cadence vocabulary as
    RecurrenceType, but its own PG type — the two are unrelated features and
    sharing a type would couple their migrations."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class SubmissionStatus(str, enum.Enum):
    ANALYSED = "analysed"   # LLM produced a summary; the author may still edit it
    APPROVED = "approved"   # frozen and visible on the dashboard


class DashboardItemCategory(Base):
    """Free-form grouping for items. Optional by design — the dashboard shows
    uncategorised tickets by default, so "no category" is a real state, not a
    missing value."""

    __tablename__ = "dashboard_item_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<DashboardItemCategory {self.name}>"


class DashboardItem(Base):
    __tablename__ = "dashboard_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # SET NULL, not CASCADE: deleting a category must not delete the work.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dashboard_item_categories.id", ondelete="SET NULL"),
        index=True,
    )
    assignee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    period: Mapped[DashboardPeriod] = mapped_column(
        SAEnum(
            DashboardPeriod,
            name="dashboardperiod",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    #: The instruction handed to the LLM on every submission for this item.

    template_minio_key: Mapped[str | None] = mapped_column(String(512))
    template_filename: Mapped[str | None] = mapped_column(String(255))
    template_size_bytes: Mapped[int | None] = mapped_column(Integer)

    #: QO'LDA quriladigan dashboard uchun (`spec.py`, `version: 3`). Shablon
    #: fayl SHAKLI — varaq nomlari, ustun sarlavhalari va har varaqdagi qator
    #: soni — admin ko'rsatilgan katakchalar fayl bilan mos ekanini
    #: tasdiqlaganda olinadi. Har yuklama shunga solishtiriladi
    #: (`fingerprint.compare`). NULL — bu item eski, LLM yo'li bilan ishlaydi.
    template_fingerprint: Mapped[dict | None] = mapped_column(JSONB)

    #: Admin qurilgan katak to'rini fayl bilan solishtirib tasdiqlagan payt.
    #: Faqat qo'lda quriladigan yo'l uchun; LLM yo'lida NULL bo'lib qolaveradi.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    #: Dashboard TA'RIFI — qaysi ustundan qanday blok chiqadi (`dashboard.py`).
    #: Admin uni topshiriq yaratishda shablon bo'yicha ko'rib, tahrirlab
    #: saqlaydi. To'ldirilgan bo'lsa har davrda bir xil ko'rinish qaytariladi
    #: va xodim fayl yuklaganda AI umuman chaqirilmaydi. NULL bo'lsa — har
    #: yuklamada o'sha faylning o'zidan AI tuzadi.
    dashboard_spec: Mapped[dict | None] = mapped_column(JSONB)

    #: Kategoriya ichidagi dashboard kartochkalarining admin belgilagan tartibi.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    #: Next reminder. NULL disables nagging for this item.
    next_notify_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    #: Deadline for the concrete recurring occurrence.  Unlike the old
    #: `next_notify_at` this lets the scheduler distinguish 19:00 and 21:00.
    cycle_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    #: User-selectable recurrence deadline definition. NULL means the legacy
    #: defaults (20:00; Friday; day 10; quarter-end dates).
    deadline_schedule: Mapped[dict | None] = mapped_column(JSONB)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    category: Mapped["DashboardItemCategory | None"] = relationship(
        "DashboardItemCategory", lazy="joined"
    )
    assignee = relationship("User", foreign_keys=[assignee_id], lazy="joined")
    submissions: Mapped[list["DashboardSubmission"]] = relationship(
        "DashboardSubmission",
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="DashboardSubmission.created_at.desc()",
    )

    def __repr__(self) -> str:
        return f"<DashboardItem {self.title}>"


class DashboardSubmission(Base):
    __tablename__ = "dashboard_submissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dashboard_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    minio_key: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: The employee's own extra instruction, appended after the admin prompt.
    user_prompt: Mapped[str | None] = mapped_column(Text)

    #: parse_excel() output — kept so a re-analysis never needs the blob again.
    parsed: Mapped[dict | None] = mapped_column(JSONB)
    summary_text: Mapped[str | None] = mapped_column(Text)
    #: Set when the LLM call failed; the row still exists so the upload is not lost.
    ai_error: Mapped[str | None] = mapped_column(Text)

    #: Shu fayldan HISOBLANGAN dashboard — raqamlar bilan (`dashboard.compute`).
    #: Har yangi yuklamada qaytadan hisoblanadi, ya'ni dashboard fayl bilan
    #: birga avtomatik yangilanadi.
    dashboard: Mapped[dict | None] = mapped_column(JSONB)
    #: Shu yuklamada aslida ishlatilgan spec (item'niki yoki AI tuzgani) —
    #: keyinchalik qayta hisoblash uchun saqlanadi.
    dashboard_spec: Mapped[dict | None] = mapped_column(JSONB)

    #: Fayl shakli shablondan farq qilsa to'ldiriladi (`drift.check`) — masalan
    #: qator soni o'zgargan. Saqlangan oraliqlar eski kataklarga qarab qoladi,
    #: shuning uchun foydalanuvchi tekshirib chiqishi kerak. Faqat qo'lda
    #: quriladigan yo'lda ishlatiladi.
    drift: Mapped[dict | None] = mapped_column(JSONB)

    status: Mapped[SubmissionStatus] = mapped_column(
        SAEnum(
            SubmissionStatus,
            name="dashboardsubmissionstatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=SubmissionStatus.ANALYSED,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    item: Mapped["DashboardItem"] = relationship("DashboardItem", back_populates="submissions")
    author = relationship("User", foreign_keys=[author_id], lazy="joined")

    def __repr__(self) -> str:
        return f"<DashboardSubmission {self.title} {self.status}>"
