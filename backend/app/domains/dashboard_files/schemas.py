from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.dashboard_files.models import DashboardPeriod, SubmissionStatus


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class CategoryOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


#: Jamlash usuli — `dashboard.AGGREGATES` bilan bir xil ro'yxat.
Aggregate = Literal["sum", "avg", "max", "min", "count"]


Tone = Literal["primary", "success", "warning", "danger", "info"]


class ReportKpiSpec(BaseModel):
    """Bitta ko'rsatkich blokining ta'rifi.

    `source="column"` (odatdagi holat) — raqam jadvaldan hisoblanadi.
    `source="manual"` — raqamni admin o'zi kiritadi (masalan yillik reja,
    jadvalda yo'q ko'rsatkich). Bu «raqam har doim jadvaldan» qoidasini
    buzmaydi: qiymatni odam kiritadi, AI emas.
    """

    label: str = Field(min_length=1, max_length=120)
    #: Varaq nomi. Bo'sh bo'lsa faylning asosiy (eng katta) varag'i olinadi.
    sheet: str = Field(default="", max_length=255)
    #: `source="manual"` bo'lganda bo'sh bo'lishi mumkin.
    column: str = Field(default="", max_length=255)
    aggregate: Aggregate = "sum"
    source: Literal["column", "manual"] = "column"
    manual_value: Optional[float] = None
    unit: str = Field(default="", max_length=24)
    tone: Tone = "primary"


class ReportHighlightSpec(BaseModel):
    """«Eng yaxshi / eng past» blokining ta'rifi."""

    title: str = Field(min_length=1, max_length=120)
    sheet: str = Field(default="", max_length=255)
    category_column: str = Field(min_length=1, max_length=255)
    value_column: str = Field(min_length=1, max_length=255)
    aggregate: Aggregate = "sum"
    direction: Literal["best", "worst"] = "best"
    #: Blokda nechta qator ko'rsatiladi.
    limit: int = Field(default=5, ge=2, le=10)
    unit: str = Field(default="", max_length=24)


class ReportNoteSpec(BaseModel):
    """Erkin matnli izoh bloki — admin yozadi, jadvaldan olinmaydi.

    Dashboardda raqamlar yonida turadigan qisqa tushuntirish uchun
    («Ma'lumot moliya bo'limidan olinadi», «Reja 2026-yil uchun»).
    """

    title: str = Field(default="", max_length=120)
    text: str = Field(min_length=1, max_length=2000)
    tone: Tone = "info"


class ReportChartSpec(BaseModel):
    """Diagramma ta'rifi — promtda so'ralgan bo'lsa AI shu blokni beradi.

    Qiymatlar bu yerda ham yo'q: `x_column` bo'yicha guruhlab, `y_columns`
    ustunlari `dashboard.compute()` da hisoblanadi.
    """

    title: str = Field(min_length=1, max_length=160)
    sheet: str = Field(default="", max_length=255)
    type: Literal["bar", "line", "area", "pie"] = "bar"
    x_column: str = Field(min_length=1, max_length=255)
    y_columns: List[str] = Field(min_length=1)
    aggregate: Aggregate = "sum"
    unit: str = Field(default="", max_length=24)


class ReportDashboardSpec(BaseModel):
    kpis: List[ReportKpiSpec] = []
    highlights: List[ReportHighlightSpec] = []
    charts: List[ReportChartSpec] = []
    notes: List[ReportNoteSpec] = []


class SheetOut(BaseModel):
    """Fayldagi bitta varaq — tahrirlash oynasidagi tanlovlar uchun."""

    sheet_name: str
    row_count: int = 0
    columns: List[dict] = []


class DashboardPreviewOut(BaseModel):
    """Admin topshiriq yaratayotganda ko'radigan oldindan ko'rinish.

    `spec` — tahrirlanadigan ta'rif, `dashboard` — shablon faylga o'sha spec
    qo'llangandagi natija, `columns` esa admin blok qo'shmoqchi bo'lganda
    tanlaydigan ustunlar ro'yxati.
    """

    spec: ReportDashboardSpec
    dashboard: dict
    #: Fayldagi hamma varaq — admin blokni qaysi varaqdan olishini tanlaydi.
    sheets: List[SheetOut] = []
    #: Birinchi varaq ustunlari. `sheets` kelgunga qadar yozilgan mijozlar
    #: uchun qoldirilgan — yangi kod `sheets` dan foydalanadi.
    columns: List[dict] = []
    row_count: int = 0
    ai_error: Optional[str] = None


class SubmissionOut(BaseModel):
    id: UUID
    item_id: UUID
    title: str
    filename: str
    size_bytes: int
    user_prompt: Optional[str] = None
    summary_text: Optional[str] = None
    ai_error: Optional[str] = None
    #: Fayldan hisoblangan raqamli ko'rinish (`dashboard.compute`).
    dashboard: Optional[dict] = None
    status: SubmissionStatus
    author_id: UUID
    author_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DashboardItemOut(BaseModel):
    id: UUID
    title: str
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    assignee_id: UUID
    assignee_name: Optional[str] = None
    period: DashboardPeriod
    prompt_text: str
    has_template: bool = False
    template_filename: Optional[str] = None
    is_active: bool = True
    next_notify_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    submission_count: int = 0
    #: Newest submission for the current cycle — what the employee is working on.
    latest: Optional[SubmissionOut] = None
    #: Admin tasdiqlagan dashboard ta'rifi (bo'lmasligi mumkin).
    dashboard_spec: Optional[ReportDashboardSpec] = None

    model_config = {"from_attributes": True}


class DashboardItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    # `category_id` is genuinely nullable: sending null clears the category.
    # Pydantic cannot tell "absent" from "null" on Optional alone, so the router
    # reads model_fields_set to decide whether the caller meant to clear it.
    category_id: Optional[UUID] = None
    assignee_id: Optional[UUID] = None
    period: Optional[DashboardPeriod] = None
    prompt_text: Optional[str] = Field(default=None, min_length=1)
    is_active: Optional[bool] = None
    # Dashboard ta'rifi. `category_id` kabi bu ham haqiqiy nullable: null
    # yuborilsa ta'rif o'chadi va keyingi yuklamada AI qaytadan tuzadi.
    dashboard_spec: Optional[ReportDashboardSpec] = None


class SubmissionUpdate(BaseModel):
    summary_text: str = Field(min_length=1)


class SummaryTicketOut(BaseModel):
    """One approved summary as rendered on the dashboard."""

    id: UUID
    item_id: UUID
    title: str
    summary_text: str
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    author_id: UUID
    author_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    #: The sheet this summary was derived from — downloadable from the ticket.
    filename: Optional[str] = None
    size_bytes: int = 0
    #: When the employee uploaded that sheet. Distinct from `approved_at`: the
    #: summary can be edited and approved days after the upload.
    uploaded_at: Optional[datetime] = None
    #: Shu faylning raqamli ko'rinishi — sahifada matndan oldin turadi.
    dashboard: Optional[dict] = None

    model_config = {"from_attributes": True}


class TicketCategoryOut(BaseModel):
    """A dashboard tile: one category and how many approved summaries it holds.

    `id` is null for the uncategorised bucket, which is a real grouping here —
    an item without a category still produces summaries someone must reach.
    """

    id: Optional[UUID] = None
    name: str
    ticket_count: int = 0


class SummaryTicketPage(BaseModel):
    categories: List[CategoryOut] = []
    tickets: List[SummaryTicketOut] = []
