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
#: `first`/`last` jamlamaydi: `row_column`/`row_value` bilan birga AYNAN
#: bitta qatorning katagini oladi.
Aggregate = Literal["sum", "avg", "max", "min", "count", "first", "last"]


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
    #: Aniq qatorni tanlash: `row_column` ustunida `row_value` turgan qator(lar).
    #: Ikkalasi ham to'ldirilganda ishlaydi; `aggregate="first"` bilan birga
    #: bu «shu qatordagi shu katak» degani.
    row_column: str = Field(default="", max_length=255)
    row_value: str = Field(default="", max_length=255)
    #: Qaysi qatorlardan hisoblanadi. 1 dan boshlanadigan, ikki tomoni ham
    #: kiradigan oraliq; bo'sh — chegara yo'q. `skip_totals` «Jami» va
    #: «... viloyati» kabi yig'indi qatorlarini tashlab ketadi (standart: ha).
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True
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
    #: Qaysi qatorlardan hisoblanadi. 1 dan boshlanadigan, ikki tomoni ham
    #: kiradigan oraliq; bo'sh — chegara yo'q. `skip_totals` «Jami» va
    #: «... viloyati» kabi yig'indi qatorlarini tashlab ketadi (standart: ha).
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True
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
    #: `bar` — vertikal ustunli, `hbar` — gorizontal ustunli.
    type: Literal["bar", "hbar", "line", "area", "pie"] = "bar"
    x_column: str = Field(min_length=1, max_length=255)
    y_columns: List[str] = Field(min_length=1)
    aggregate: Aggregate = "sum"
    #: Qaysi qatorlardan hisoblanadi. 1 dan boshlanadigan, ikki tomoni ham
    #: kiradigan oraliq; bo'sh — chegara yo'q. `skip_totals` «Jami» va
    #: «... viloyati» kabi yig'indi qatorlarini tashlab ketadi (standart: ha).
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True
    unit: str = Field(default="", max_length=24)


class ReportTableColumnSpec(BaseModel):
    """Mini jadvalga qo'shilgan qo'shimcha ustun.

    Reja/amalda/foiz uchligi blokning o'zagi (tartiblash o'shanga tayanadi);
    bu esa uning yoniga qo'yiladigan istalgan boshqa raqamli ustun.
    """

    column: str = Field(min_length=1, max_length=255)
    #: Ko'rinadigan sarlavha. Bo'sh — ustunning o'z nomi.
    label: str = Field(default="", max_length=60)


class ReportTableRowSpec(BaseModel):
    """Qo'lda kiritilgan qator — jadvalda yo'q, lekin ko'rsatilishi kerak.

    `ReportKpiSpec.source="manual"` bilan bir xil mantiq: raqamni ODAM
    kiritadi, AI emas, shuning uchun «raqam har doim jadvaldan» qoidasi
    buzilmaydi.
    """

    name: str = Field(min_length=1, max_length=160)
    plan: float = 0
    fact: float = 0


class ReportTableSpec(BaseModel):
    """«Mini jadval» — nom · reja (prognoz) · amalda · foiz.

    `ReportHighlightSpec` bitta o'lchovni reytinglaydi; bu blok esa rejani va
    faktni bir qatorda ko'rsatib, bajarilish foizini o'zi hisoblaydi va AYNAN
    o'sha foiz bo'yicha tartiblaydi. Foiz ta'rifda yo'q — u har safar jadvaldan
    chiqadi, ya'ni «raqam har doim jadvaldan» qoidasi buzilmaydi.
    """

    title: str = Field(min_length=1, max_length=120)
    sheet: str = Field(default="", max_length=255)
    category_column: str = Field(min_length=1, max_length=255)
    #: Reja/prognoz ustuni. Nol bo'lgan qator foizsiz qoladi va tartiblashga
    #: kirmaydi — nolga bo'lib bo'lmaydi.
    plan_column: str = Field(min_length=1, max_length=255)
    fact_column: str = Field(min_length=1, max_length=255)
    #: Jadvalda KO'RINADIGAN ustun sarlavhalari. Bo'sh qoldirilsa Excel
    #: ustunining o'z nomi ishlatiladi — «Nomi/Reja/Amalda» hech qayerda qotib
    #: qolmagan, chunki har bir hisobotda ular boshqacha ataladi.
    category_label: str = Field(default="", max_length=60)
    plan_label: str = Field(default="", max_length=60)
    fact_label: str = Field(default="", max_length=60)
    percent_label: str = Field(default="", max_length=60)
    #: Reja/amalda/foizdan TASHQARI ustunlar.
    extra_columns: List[ReportTableColumnSpec] = []
    #: Jadvalda KO'RSATILMAYDIGAN o'zak ustunlar. Foiz yashirilsa ham u
    #: hisoblanaveradi — tartiblash o'shanga tayanadi.
    hidden_columns: List[Literal["plan", "fact", "percent"]] = []
    #: Jadvaldan chiqarib tashlanadigan qatorlar (nomi bo'yicha, katta-kichik
    #: harfga bardoshli).
    exclude_rows: List[str] = []
    #: Qo'lda qo'shilgan qatorlar — jadvaldagilar bilan birga tartiblanadi.
    extra_rows: List[ReportTableRowSpec] = []
    aggregate: Aggregate = "sum"
    #: `best` — foizi eng yuqori (yashil), `worst` — eng past (qizil).
    direction: Literal["best", "worst"] = "best"
    #: Nima bo'yicha tartiblanadi. `sheet` — jadvaldagi tartib saqlanadi
    #: (reytingsiz oddiy jadval kerak bo'lganda).
    sort_by: Literal["percent", "fact", "plan", "name", "sheet"] = "percent"
    limit: int = Field(default=5, ge=2, le=20)
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True
    unit: str = Field(default="", max_length=24)


class ReportDashboardSpec(BaseModel):
    kpis: List[ReportKpiSpec] = []
    highlights: List[ReportHighlightSpec] = []
    charts: List[ReportChartSpec] = []
    notes: List[ReportNoteSpec] = []
    tables: List[ReportTableSpec] = []


class SheetOut(BaseModel):
    """Fayldagi bitta varaq — tahrirlash oynasidagi tanlovlar uchun.

    `values` — har bir matn ustunidagi takrorlanmas qiymatlar (cheklangan).
    Admin «qaysi qator» ni qo'lda yozmasdan ro'yxatdan tanlashi uchun kerak:
    noto'g'ri yozilgan nom hech qanday qatorga tushmasdi.
    """

    sheet_name: str
    row_count: int = 0
    columns: List[dict] = []
    values: dict[str, List[str]] = {}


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


class SubmissionDashboardUpdate(BaseModel):
    """Yuklangan hisobot dashboardini tahrirlash.

    `save_to_item` — tahrirlangan ko'rinishni topshiriqning o'ziga ham yozish.
    Standart holatda yoqilgan: xodim bir marta moslab qo'ysa, keyingi fayl ham
    shu ko'rinishda chiqishi kerak.
    """

    spec: ReportDashboardSpec
    save_to_item: bool = True
    #: To'ldirilsa — AI mavjud ta'rif USTIGA shu ko'rsatmani qo'shadi (blok
    #: qo'shadi yoki so'ralganini to'g'rilaydi) va natija qayta hisoblanadi.
    #: Bo'sh bo'lsa AI umuman chaqirilmaydi: oddiy tahrir tez va arzon qoladi.
    ai_prompt: Optional[str] = Field(default=None, max_length=2000)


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
    #: Shu yuklamada ishlatilgan ta'rif — tahrirlagichni to'ldirish uchun.
    dashboard_spec: Optional[ReportDashboardSpec] = None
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
