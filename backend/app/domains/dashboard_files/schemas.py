from datetime import datetime
from typing import Any, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.dashboard_files.models import DashboardPeriod, SubmissionStatus


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class CategoryOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TicketReorderIn(BaseModel):
    item_ids: List[UUID] = Field(min_length=1, max_length=1000)


#: Jamlash usuli — `dashboard.AGGREGATES` bilan bir xil ro'yxat.
#: `first`/`last` jamlamaydi: `row_column`/`row_value` bilan birga AYNAN
#: bitta qatorning katagini oladi.
Aggregate = Literal["sum", "avg", "max", "min", "count", "first", "last"]


Tone = Literal["primary", "success", "warning", "danger", "info"]


TableDirection = Literal[
    "best",
    "worst",
    "ascending_green",
    "descending_red",
]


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
    #: Bo'sh — eski avtomatik format; 0..6 — verguldan keyingi aniq xonalar.
    decimal_places: Optional[int] = Field(default=None, ge=0, le=6)
    value_format: Literal["auto", "raw"] = "auto"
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
    decimal_places: Optional[int] = Field(default=None, ge=0, le=6)
    value_format: Literal["auto", "raw"] = "auto"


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
    decimal_places: Optional[int] = Field(default=None, ge=0, le=6)
    value_format: Literal["auto", "raw"] = "auto"


class ReportTableColumnSpec(BaseModel):
    """Mini jadvalning bitta Excel yoki hisoblangan farq ustuni."""

    column: str = Field(min_length=1, max_length=255)
    calculation: Literal["source", "difference"] = "source"
    #: `calculation="difference"` bo'lsa: fact_column - plan_column.
    plan_column: str = Field(default="", max_length=255)
    fact_column: str = Field(default="", max_length=255)
    #: Ko'rinadigan sarlavha. Bo'sh — ustunning Exceldagi o'z nomi.
    label: str = Field(default="", max_length=60)
    #: Har bir ustunning o'z o'lchov birligi bor: bitta mini jadvalda
    #: «mlrd.so'm», «%» va «ta» kabi turli birliklar yonma-yon turishi mumkin.
    unit: str = Field(default="", max_length=24)
    #: Mini jadvalda aniqlik ham ustun bo'yicha mustaqil sozlanadi.
    decimal_places: Optional[int] = Field(default=None, ge=0, le=6)
    value_format: Literal["auto", "raw"] = "auto"


class ReportTableRowSpec(BaseModel):
    """Qo'lda qo'shilgan qator — jadvalda yo'q, lekin ko'rsatilishi kerak.

    `ReportKpiSpec.source="manual"` bilan bir xil mantiq: qiymatni ODAM
    kiritadi, AI emas. Jadvalda «qo'lda» deb belgilanadi, ya'ni o'quvchi uni
    fayldan kelgan qatordan ajrata oladi.
    """

    name: str = Field(min_length=1, max_length=160)
    #: {ustun nomi: qiymat}. Ustun jadvalda bo'lmasa e'tiborsiz qoladi.
    values: dict[str, float | str] = {}


class ReportTableFilterSpec(BaseModel):
    """Mini jadval qatorlariga qiymat bo'yicha qo'llanadigan bitta filtr."""

    column: str = Field(min_length=1, max_length=255)
    operator: Literal["gt", "gte", "lt", "lte", "eq", "ne", "contains"] = "gte"
    value: float | str


class ReportTableDrilldownGroupSpec(BaseModel):
    """Bitta Excel qatoridagi semantik ustunlar guruhi (masalan soha)."""

    label: str = Field(min_length=1, max_length=160)
    columns: List[ReportTableColumnSpec] = Field(default_factory=list)


class ReportTableDrilldownSpec(BaseModel):
    """Mini jadval qatori bosilganda ko'rsatiladigan bog'liq Excel qatorlari.

    `mode="rows"` da `columns`ning birinchisi bola nomi. `column_groups` da
    har bir `groups[]` bitta soha va o'sha sohaning ustunlarini ifodalaydi.
    """

    title: str = Field(default="Tafsilotlar", max_length=120)
    mode: Literal["rows", "column_groups"] = "rows"
    sheet: str = Field(default="", max_length=255)
    parent_column: str = Field(default="", max_length=255)
    columns: List[ReportTableColumnSpec] = Field(default_factory=list)
    groups: List[ReportTableDrilldownGroupSpec] = Field(default_factory=list, max_length=100)
    sort_by: str = Field(default="", max_length=255)
    aggregate: Aggregate = "sum"
    direction: TableDirection = "best"
    limit: int = Field(default=20, ge=1, le=1000)
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True


class ReportTableSpec(BaseModel):
    """«Mini jadval» — tanlangan Excel ustunlaridan iborat oddiy jadval.

    BIRINCHI ustun — qatorlar nomi (hudud/tashkilot); qolganlari o'sha nom
    bo'yicha guruhlanib ko'rsatiladi. Raqamli ustunlar `aggregate` bilan
    jamlanadi, matnli ustundan guruhning birinchi qiymati olinadi. Foiz ham,
    boshqa har qanday ko'rsatkich ham — Excelning o'z ustuni: dashboardda
    fayldagi kataklardan boshqa raqam ko'rinmaydi.
    """

    title: str = Field(min_length=1, max_length=120)
    sheet: str = Field(default="", max_length=255)
    #: Jadval ustunlari, ko'rinadigan tartibda. Birinchisi — nomlar ustuni.
    columns: List[ReportTableColumnSpec] = Field(default_factory=list)
    #: Qaysi ustun bo'yicha tartiblanadi. Bo'sh — jadvaldagi tartib saqlanadi.
    sort_by: str = Field(default="", max_length=255)
    #: Masalan: foiz ustuni > 100. Barcha filtrlar AND bilan birlashadi.
    filters: List[ReportTableFilterSpec] = Field(default_factory=list, max_length=8)
    #: Faqat shu Excel qatorlarini ko'rsatish. Bir nechta nom OR bilan
    #: tanlanadi; promptda aytilgan hudud/tashkilotlarni aniq saqlash uchun.
    include_rows: List[str] = Field(default_factory=list, max_length=100)
    #: Jadvaldan chiqarib tashlanadigan qatorlar (nomi bo'yicha, katta-kichik
    #: harfga bardoshli).
    exclude_rows: List[str] = []
    #: Qatorning KO'RINADIGAN nomi: {Exceldagi nom: yangi nom}. Faqat yozuv
    #: almashadi, qiymatlar o'sha qatorning o'z kataklaridan olinaveradi.
    row_labels: dict[str, str] = {}
    #: Qo'lda qo'shilgan qatorlar — qiymatlarni ODAM kiritadi (AI emas:
    #: `dashboard.validate_spec(trusted=False)` ularni tashlab yuboradi).
    extra_rows: List["ReportTableRowSpec"] = []
    aggregate: Aggregate = "sum"
    #: Tartiblash va rang birga saqlanadi. Eski `best`/`worst` qiymatlari
    #: mos ravishda kattadan kichikka yashil va kichikdan kattaga qizil.
    direction: TableDirection = "best"
    limit: int = Field(default=5, ge=1, le=1000)
    row_from: Optional[int] = Field(default=None, ge=1)
    row_to: Optional[int] = Field(default=None, ge=1)
    skip_totals: bool = True
    #: Ixtiyoriy qator tafsiloti. Bo'sh bo'lsa jadvalning eski xatti-harakati.
    drilldown: Optional[ReportTableDrilldownSpec] = None
    #: Eski dashboardlarda butun mini jadval uchun bitta birlik saqlangan.
    #: Endi birlik `columns[].unit` da; maydon faqat eski JSONni o'qish uchun.
    unit: str = Field(default="", max_length=24)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_unit(cls, value):
        """Eski umumiy birlikni qiymat ustunlariga bir marta ko'chiradi."""
        if not isinstance(value, dict):
            return value
        legacy_unit = str(value.get("unit") or "").strip()[:24]
        if legacy_unit.lower() in {"(bo'sh)", "(bosh)", "none", "null"}:
            legacy_unit = ""
        raw_columns = value.get("columns")
        if not legacy_unit or not isinstance(raw_columns, list):
            return value

        migrated = dict(value)
        columns = []
        for index, raw_column in enumerate(raw_columns):
            if not isinstance(raw_column, dict):
                columns.append(raw_column)
                continue
            column = dict(raw_column)
            if index > 0 and not str(column.get("unit") or "").strip():
                column["unit"] = legacy_unit
            columns.append(column)
        migrated["columns"] = columns
        # Yangi mijoz birlikni alohida ustunda tozalay olishi uchun eski
        # qiymat javobga qayta chiqmasin va keyingi saqlashda qo'llanmasin.
        migrated["unit"] = ""
        return migrated

    #: ── eski ta'riflar bilan moslik ────────────────────────────────────────
    #: Saqlangan dashboardlarda ustunlar shu maydonlarda yotardi. Ular faqat
    #: O'QILADI: `dashboard.validate_spec` ularni `columns` ga aylantiradi va
    #: keyin ta'rifda yangi shakl saqlanadi. Migratsiya shu — DB'da JSON.
    category_column: str = Field(default="", max_length=255)
    plan_column: str = Field(default="", max_length=255)
    fact_column: str = Field(default="", max_length=255)
    percent_column: str = Field(default="", max_length=255)
    category_label: str = Field(default="", max_length=60)
    plan_label: str = Field(default="", max_length=60)
    fact_label: str = Field(default="", max_length=60)
    percent_label: str = Field(default="", max_length=60)
    extra_columns: List[ReportTableColumnSpec] = []
    hidden_columns: List[Literal["plan", "fact", "percent"]] = []


class ReportBannerSectorSpec(BaseModel):
    """Banner ichidagi bitta soha — viloyat jami qatoridagi uchta katak."""

    label: str = Field(min_length=1, max_length=160)
    sheet: str = Field(default="", max_length=255)
    row_column: str = Field(default="", max_length=255)
    row_value: str = Field(default="", max_length=255)
    plan_column: str = Field(default="", max_length=255)
    fact_column: str = Field(default="", max_length=255)
    percent_column: str = Field(default="", max_length=255)
    #: Yangi umumiy format: banner ustuni kaliti -> shu sohaning Excel ustuni.
    values: dict[str, str] = {}


class ReportBannerColumnSpec(BaseModel):
    """Bannerning bitta, mustaqil sozlanadigan qiymat ustuni."""

    #: Ichki barqaror kalit. Eski bannerlarda percent/plan/fact/difference.
    key: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=60)
    source: Literal["excel", "manual"] = "excel"
    manual_value: Optional[float] = None
    #: Bitta banner ichida turli varaqlardagi ko'rsatkichlarni birlashtirish.
    #: Bo'sh bo'lsa bannerning asosiy varag'i/qatori ishlatiladi.
    sheet: str = Field(default="", max_length=255)
    row_column: str = Field(default="", max_length=255)
    row_value: str = Field(default="", max_length=255)
    column: str = Field(default="", max_length=255)
    calculation: Literal["source", "difference"] = "source"
    plan_column: str = Field(default="", max_length=255)
    fact_column: str = Field(default="", max_length=255)
    unit: str = Field(default="", max_length=24)
    decimal_places: Optional[int] = Field(default=None, ge=0, le=6)
    value_format: Literal["auto", "raw"] = "auto"


def _default_banner_columns() -> list[ReportBannerColumnSpec]:
    return [
        ReportBannerColumnSpec(key="percent", label="Foizda"),
        ReportBannerColumnSpec(key="plan", label="Reja"),
        ReportBannerColumnSpec(key="fact", label="Amalda"),
        ReportBannerColumnSpec(key="difference", label="Farq"),
    ]


class ReportBannerSpec(BaseModel):
    """Davr banneri: umumiy KPI + ochiladigan sohalar + past hududlar."""

    title: str = Field(min_length=1, max_length=160)
    sheet: str = Field(default="", max_length=255)
    sheets: List[str] = Field(default_factory=list, max_length=50)
    total_row_column: str = Field(min_length=1, max_length=255)
    total_row_value: str = Field(min_length=1, max_length=255)
    plan_column: str = Field(default="", max_length=255)
    fact_column: str = Field(default="", max_length=255)
    percent_column: str = Field(default="", max_length=255)
    #: Promtda so'ralgan tartibda ko'rinadigan ustunlar. Eski saqlangan
    #: bannerlarda maydon yo'q — ular oldingi to'rtta ustun bilan ochiladi.
    columns: List[ReportBannerColumnSpec] = Field(
        default_factory=_default_banner_columns, min_length=1, max_length=10
    )
    row_count: int = Field(default=1, ge=1, le=4)
    value_font_size: int = Field(default=26, ge=14, le=64)
    value_font_weight: Literal["medium", "semibold", "bold", "extrabold", "black"] = "black"
    label_position: Literal["top", "bottom"] = "bottom"
    label_font_size: int = Field(default=10, ge=8, le=24)
    #: Ochiladigan sohalar jadvalining nomi.
    sectors_title: str = Field(default="Sohalar kesimida", max_length=120)
    #: `None` — eski dashboardlar kabi barcha banner ustunlari ko'rinadi;
    #: bo'sh ro'yxat — faqat soha nomi ko'rinadi.
    sector_columns: Optional[List[str]] = Field(default=None, max_length=10)
    sectors: List[ReportBannerSectorSpec] = []
    #: Yangi bannerlar to'liq ReportTableSpec mini-jadvalidan foydalanadi.
    #: None bo'lsa banner ostida mini-jadval umuman ko'rinmaydi.
    mini_table: Optional[ReportTableSpec] = None
    #: Eski saqlangan bannerlarning hudud jadvali bilan moslik.
    rank_by: Optional[Literal["percent", "plan", "fact", "difference"]] = None
    region_column: str = Field(default="", max_length=255)
    region_plan_column: str = Field(default="", max_length=255)
    region_fact_column: str = Field(default="", max_length=255)
    region_percent_column: str = Field(default="", max_length=255)
    region_limit: int = Field(default=10, ge=1, le=100)
    unit: str = Field(default="ta", max_length=24)


class ReportDashboardSpec(BaseModel):
    banners: List[ReportBannerSpec] = []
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

    spec: dict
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

    spec: dict
    #: Dashboard kartochkasi tepasida ko'rinadigan hisobot nomi. Tahrirlash
    #: rejimida spec bilan birga saqlanadi; DB ustuni String(255).
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    save_to_item: bool = True
    #: `False` — the result is RETURNED but written nowhere. That is how the
    #: builder previews each step while the dashboard other people see only
    #: changes when Save is pressed.
    persist: bool = True

    #: Qo'lda tahrirlangan joriy ko'rinish. U faqat shu submissionga yoziladi;
    #: keyingi Excel yuklanganda qiymatlar `dashboard_spec` bilan qayta hisoblanadi.
    manual_dashboard: Optional[dict] = None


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
    #: The cell-addressed layout — see dashboard_files/spec.py, which
    #: validates it against the grid. Typed as a plain dict here: the
    #: old ReportDashboardSpec described column names, and whether
    #: B4:B15 exists cannot be answered without the file.
    dashboard_spec: Optional[dict] = None
    status: SubmissionStatus
    author_id: UUID
    author_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DashboardDeadlineSchedule(BaseModel):
    """Recurring deadline controls, interpreted in Asia/Tashkent time."""

    use_default: bool = True
    time: str = Field(default="20:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    weekday: int = Field(default=4, ge=0, le=6)  # Monday=0
    month_day: int = Field(default=10, ge=1, le=31)
    quarterly_dates: List[str] = Field(
        default_factory=lambda: ["03-31", "06-30", "09-30", "12-31"],
        min_length=4,
        max_length=4,
    )

    @field_validator("quarterly_dates")
    @classmethod
    def validate_quarterly_dates(cls, values: List[str]) -> List[str]:
        from datetime import datetime as dt

        for index, value in enumerate(values):
            try:
                parsed = dt.strptime(f"2024-{value}", "%Y-%m-%d")
            except ValueError as exc:
                raise ValueError("Chorak sanasi MM-DD formatida bo'lishi kerak") from exc
            allowed_months = (
                {1, 2, 3, 4},
                {4, 5, 6, 7},
                {7, 8, 9, 10},
                {10, 11, 12, 1},
            )[index]
            if parsed.month not in allowed_months:
                raise ValueError(
                    f"{index + 1}-chorak sanasi chorak ichida yoki undan keyingi oyda bo'lishi kerak"
                )
        return values


class DashboardItemOut(BaseModel):
    id: UUID
    title: str
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    assignee_id: UUID
    assignee_name: Optional[str] = None
    period: DashboardPeriod
    deadline_schedule: DashboardDeadlineSchedule = Field(
        default_factory=DashboardDeadlineSchedule
    )
    confirmed_at: Optional[datetime] = None
    #: Kim yaratgan. Front shu bo'yicha «o'chirish» tugmasini ko'rsatadi:
    #: o'zi yaratgan topshiriqni xodim o'zi o'chira oladi.
    created_by: Optional[UUID] = None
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
    #: The cell-addressed layout — see dashboard_files/spec.py, which
    #: validates it against the grid. Typed as a plain dict here: the
    #: old ReportDashboardSpec described column names, and whether
    #: B4:B15 exists cannot be answered without the file.
    dashboard_spec: Optional[dict] = None

    model_config = {"from_attributes": True}


class DashboardItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    # `category_id` is genuinely nullable: sending null clears the category.
    # Pydantic cannot tell "absent" from "null" on Optional alone, so the router
    # reads model_fields_set to decide whether the caller meant to clear it.
    category_id: Optional[UUID] = None
    assignee_id: Optional[UUID] = None
    period: Optional[DashboardPeriod] = None
    deadline_schedule: Optional[DashboardDeadlineSchedule] = None
    is_active: Optional[bool] = None
    # Dashboard ta'rifi. `category_id` kabi bu ham haqiqiy nullable: null
    # yuborilsa ta'rif o'chadi va keyingi yuklamada AI qaytadan tuzadi.
    #: The cell-addressed layout — see dashboard_files/spec.py, which
    #: validates it against the grid. Typed as a plain dict here: the
    #: old ReportDashboardSpec described column names, and whether
    #: B4:B15 exists cannot be answered without the file.
    dashboard_spec: Optional[dict] = None


class SubmissionUpdate(BaseModel):
    #: Empty is allowed: the prose summary is optional and, with no
    #: OPENAI_API_KEY, always absent. Rejecting "" here made clearing a
    #: generated summary impossible and turned an optional field into a
    #: mandatory one at the API boundary.
    summary_text: str = Field(default="", max_length=20000)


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
    executor_name: Optional[str] = None
    executor_avatar_url: Optional[str] = None
    #: Joriy davr uchun fayl hali yuklanmagan bo'lsa qizil holat ko'rsatiladi.
    upload_overdue: bool = False
    approved_at: Optional[datetime] = None
    #: The sheet this summary was derived from — downloadable from the ticket.
    filename: Optional[str] = None
    size_bytes: int = 0
    #: When the employee uploaded that sheet. Distinct from `approved_at`: the
    #: summary can be edited and approved days after the upload.
    uploaded_at: Optional[datetime] = None
    #: Shu faylning raqamli ko'rinishi — sahifada matndan oldin turadi.
    dashboard: Optional[dict] = None
    #: Shu ko'rinish qaysi ta'rifdan chiqqani — tahrirlash rejimi shundan
    #: boshlanadi (admin uchun; oddiy foydalanuvchi uni ishlatmaydi).
    #: The cell-addressed layout — see dashboard_files/spec.py, which
    #: validates it against the grid. Typed as a plain dict here: the
    #: old ReportDashboardSpec described column names, and whether
    #: B4:B15 exists cannot be answered without the file.
    dashboard_spec: Optional[dict] = None
    #: Topshiriqning oxirgi promti — tahrirlash rejimida u ham o'zgartiriladi.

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


class GridSheetOut(BaseModel):
    """One sheet as it sits in the file — see dashboard_files/grid.py."""

    name: str
    #: The TRUE size, so the UI can say what it is not showing rather than
    #: presenting a capped sheet as the whole file.
    n_rows: int = 0
    n_cols: int = 0
    #: What was actually returned, after the cap.
    rows: int = 0
    cols: int = 0
    truncated: bool = False
    #: Row-major. Numbers stay numbers; blanks are null.
    values: List[List[Any]] = []
    #: Sparse: only cells whose number_format is not "General". Presentation
    #: is the client's job — a percent cell arrives as 0.927 with "0.0%".
    formats: dict = {}
    merges: List[str] = []
    error: Optional[str] = None


class GridOut(BaseModel):
    sheets: List[GridSheetOut] = []
    sheet_names: List[str] = []
    truncated: bool = False
    #: Sheets the normalised parser could not read. They would otherwise
    #: vanish silently and an instruction naming one would look ignored.
    note: Optional[str] = None
