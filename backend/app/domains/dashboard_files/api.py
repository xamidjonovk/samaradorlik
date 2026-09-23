import logging
import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.domains.dashboard_files import service as svc
from app.domains.dashboard_files.analysis import summarize
from app.domains.dashboard_files.models import (
    DashboardItem,
    DashboardPeriod,
    DashboardSubmission,
    SubmissionStatus,
)
from app.domains.dashboard_files.schemas import (
    GridOut,
    CategoryCreate,
    CategoryOut,
    DashboardDeadlineSchedule,
    DashboardItemOut,
    DashboardItemUpdate,
    DashboardPreviewOut,
    SheetOut,
    SubmissionDashboardUpdate,
    SubmissionOut,
    SubmissionUpdate,
    SummaryTicketOut,
    TicketReorderIn,
    TicketCategoryOut,
)
from app.domains.dashboard_files.dashboard import skipped_note
from app.domains.dashboard_files import compute as compute_mod
from app.domains.dashboard_files import drift as drift_mod
from app.domains.dashboard_files import fingerprint as fp_mod
from app.domains.dashboard_files import grid as grid_mod
from app.domains.dashboard_files import spec as spec_mod
from app.domains.dashboard_files.excel_text import WorkbookTextError, workbook_to_text
from app.domains.data_reports.excel import ExcelParseError, parse_excel, parse_workbook
from app.domains.permissions import service as perm_service
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db
from app.shared.notifications import publisher as notifier
from app.shared.notifications.events import NotificationEvent
from app.shared.storage.minio_client import delete_object, get_object_stream, put_object

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/dashboard-files", tags=["dashboard-files"])

#: Notification contract. `notif_type` matches NotificationType.DASHBOARD_ITEM_DUE;
#: `event_type` is the policy key the push/Telegram consumers look up. Both the
#: assignment notice and the pre-deadline reminder use them, so a user who mutes
#: the event silences the whole feature rather than half of it.
_NOTIF_TYPE = "dashboard_item_due"
_EVENT_TYPE = "dashboard.item_due"

#: Cadence phrased for a notification body, not a form label.
PERIOD_BODY = {
    DashboardPeriod.DAILY: "Har kuni",
    DashboardPeriod.WEEKLY: "Har hafta",
    DashboardPeriod.MONTHLY: "Har oy",
    DashboardPeriod.QUARTERLY: "Har chorak",
}


async def _notify_item_created(
    db: AsyncSession, item: DashboardItem, sender_id: uuid.UUID
) -> None:
    """Send assignment through the shared publisher, but Telegram only."""
    await notifier.publish(
        db,
        NotificationEvent(
            user_id=item.assignee_id,
            notif_type=_NOTIF_TYPE,
            event_type=_EVENT_TYPE,
            title=f"Yangi ma'lumot topshirig'i: {item.title}",
            body=f"{PERIOD_BODY[item.period]} Excel fayl yuklashingiz kerak.",
            data={
                "item_id": str(item.id),
                "kind": "dashboard_item",
                "telegram_only": True,
            },
            sender_id=sender_id,
        ),
    )

#: Same ceiling as data-reports — the sheet is parsed fully in memory.
MAX_EXCEL_BYTES = 15 * 1024 * 1024

_XLSX_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/octet-stream",  # some browsers send this for .xlsx
}


# ── helpers ─────────────────────────────────────────────────────────────────


async def _user_name(db: AsyncSession, user_id: uuid.UUID | None) -> Optional[str]:
    if user_id is None:
        return None
    return await db.scalar(select(User.full_name).where(User.id == user_id))


async def _submission_out(db: AsyncSession, submission: DashboardSubmission) -> SubmissionOut:
    return SubmissionOut(
        id=submission.id,
        item_id=submission.item_id,
        title=submission.title,
        filename=submission.filename,
        size_bytes=submission.size_bytes,
        user_prompt=submission.user_prompt,
        summary_text=submission.summary_text,
        ai_error=submission.ai_error,
        dashboard=submission.dashboard,
        dashboard_spec=submission.dashboard_spec,
        status=submission.status,
        author_id=submission.author_id,
        author_name=await _user_name(db, submission.author_id),
        approved_at=submission.approved_at,
        created_at=submission.created_at,
        updated_at=submission.updated_at,
    )


async def _item_out(db: AsyncSession, item: DashboardItem) -> DashboardItemOut:
    current = svc.current_submission(item)
    return DashboardItemOut(
        id=item.id,
        title=item.title,
        category_id=item.category_id,
        category_name=item.category.name if item.category else None,
        assignee_id=item.assignee_id,
        assignee_name=await _user_name(db, item.assignee_id),
        period=item.period,
        deadline_schedule=svc.normalized_deadline_schedule(item.deadline_schedule),
        confirmed_at=item.confirmed_at,
        created_by=item.created_by,
        has_template=bool(item.template_minio_key),
        template_filename=item.template_filename,
        is_active=item.is_active,
        next_notify_at=item.next_notify_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
        submission_count=len(item.submissions),
        latest=await _submission_out(db, current) if current else None,
        dashboard_spec=item.dashboard_spec,
    )


def _parse_excel_bytes(data: bytes) -> tuple[dict, dict, dict]:
    """Returns (parse_workbook, parse_excel metadata, workbook text).

    Uch xil o'qish, uchtasi ham kerak:
      • `parse_workbook` — HAMMA visible varaqning typed jadvali. Dashboard shundan
        quriladi, chunki promtda «falon varaqdan ol» deyilishi mumkin.
      • `parse_excel`    — eng katta varaq. Qatorda saqlanadigan eski maydon
        (`submission.parsed`) shu shaklda qoladi, uni o'zgartirish boshqa
        joylarni buzardi.
      • `workbook_to_text` — matnli xulosa uchun visible varaqlar CSV ko'rinishida.
    """
    try:
        sheets = parse_workbook(data)
        parsed = parse_excel(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 — buzuq fayl 500 emas, tushunarli xato bersin
        logger.warning("dashboard_files: excel parse failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=400, detail=f"Excel faylni o'qib bo'lmadi: {exc}"
        ) from exc
    try:
        workbook = workbook_to_text(data)
    except WorkbookTextError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.warning("dashboard_files: workbook text failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=400, detail=f"Excel faylni o'qib bo'lmadi: {exc}"
        ) from exc
    return sheets, parsed, workbook


async def _upload_bytes(file: UploadFile) -> bytes:
    """Yuklangan faylni o'qish va hajm/tur bo'yicha tekshirish."""
    if file.content_type and file.content_type not in _XLSX_TYPES:
        raise HTTPException(status_code=400, detail="Faqat Excel (.xlsx) fayl yuklanadi")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Fayl bo'sh")
    if len(data) > MAX_EXCEL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Fayl hajmi {MAX_EXCEL_BYTES // (1024 * 1024)} MB dan oshmasligi kerak",
        )
    return data


async def _read_excel(file: UploadFile) -> tuple[bytes, dict, dict, dict]:
    """`_upload_bytes` + `_parse_excel_bytes` — yuklash yo'llari uchun."""
    data = await _upload_bytes(file)
    sheets, parsed, workbook = _parse_excel_bytes(data)
    return data, sheets, parsed, workbook


def _safe_name(filename: str | None, fallback: str) -> str:
    return (filename or fallback).replace("/", "_")[:255]


#: «Qaysi qator» tanlovi uchun bitta ustundan shuncha qiymat beriladi. Ro'yxat
#: uzun bo'lsa tanlash osonlashmaydi, javob esa og'irlashadi.
_MAX_DISTINCT_VALUES = 200


def _distinct_values(sheet: dict) -> dict[str, list[str]]:
    """Matn/sana ustunlaridagi takrorlanmas qiymatlar, jadvaldagi tartibda.

    Admin ko'rsatkichni «Tuman = Chirchiq» qatoriga bog'laganda qiymatni
    qo'lda yozmaydi — ro'yxatdan tanlaydi. Raqamli ustunlar chiqarilmaydi:
    ular o'lchanadigan qiymat, qator belgisi emas.
    """
    rows = sheet.get("rows") or []
    out: dict[str, list[str]] = {}
    for col in sheet.get("columns") or []:
        if col.get("type") == "number":
            continue
        name = col["name"]
        seen: dict[str, None] = {}
        for row in rows:
            raw = row.get(name)
            if raw is None:
                continue
            text = str(raw).strip()
            if text and text not in seen:
                seen[text] = None
                if len(seen) >= _MAX_DISTINCT_VALUES:
                    break
        if seen:
            out[name] = list(seen)
    return out


def _parse_spec_field(raw: str | None) -> dict | None:
    """The `dashboard_spec` JSON of a multipart form.

    Shape-checked here, cell-checked later: validate_spec needs the grid to
    know whether B4:B15 exists, and this runs before any file is read. Broken
    JSON is NOT swallowed — if the client sent something and it was not
    accepted, the user has to be told.
    """
    text = (raw or "").strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=400, detail=f"Dashboard ta'rifi noto'g'ri: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Dashboard ta'rifi noto'g'ri")
    return None if spec_mod.is_empty(data) else data


def _parse_deadline_schedule(raw: str | None) -> dict:
    text = (raw or "").strip()
    if not text:
        return svc.normalized_deadline_schedule()
    try:
        return DashboardDeadlineSchedule.model_validate_json(text).model_dump()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=400, detail=f"Muddat sozlamasi noto'g'ri: {exc}"
        ) from exc


def _stream_object(minio_key: str, filename: str) -> StreamingResponse:
    stream = get_object_stream(minio_key)

    def _iter_and_release():
        try:
            yield from stream.stream(32 * 1024)
        finally:
            stream.close()
            stream.release_conn()

    quoted = quote(filename, safe="")
    return StreamingResponse(
        _iter_and_release(),
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


# ── categories ──────────────────────────────────────────────────────────────


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Readable by any authenticated user — the dashboard filter needs it."""
    return [CategoryOut.model_validate(c) for c in await svc.list_categories(db)]


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,
    # Boshqaruv ruxsati talab qilinmaydi: xodim ham «Rahbar dashboardiga»
    # formasida o'z hisobotiga kategoriya qo'sha oladi. Nomi takrorlanmasligi
    # `svc.create_category` da tekshiriladi, ya'ni ro'yxat ko'payib ketmaydi.
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        category = await svc.create_category(db, body.name.strip(), current_user.id)
    except svc.DashboardFilesError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return CategoryOut.model_validate(category)


# ── items (admin catalogue) ─────────────────────────────────────────────────


@router.get("/items", response_model=list[DashboardItemOut])
async def list_items(
    category_id: Optional[uuid.UUID] = Query(None),
    assignee_id: Optional[uuid.UUID] = Query(None),
    is_active: Optional[bool] = Query(None),
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    items = await svc.list_items(
        db, category_id=category_id, assignee_id=assignee_id, is_active=is_active
    )
    return [await _item_out(db, i) for i in items]


@router.get("/items/mine", response_model=list[DashboardItemOut])
async def list_my_items(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Active items assigned to the caller — the /dashboard-files page."""
    items = await svc.list_items(db, assignee_id=current_user.id, is_active=True)
    return [await _item_out(db, i) for i in items]


@router.post("/items", response_model=DashboardItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(
    title: str = Form(...),
    assignee_id: uuid.UUID = Form(...),
    period: DashboardPeriod = Form(...),
    category_id: Optional[uuid.UUID] = Form(None),
    template: Optional[UploadFile] = File(None),
    dashboard_spec: Optional[str] = Form(
        None, description="JSON: admin tahrirlagan dashboard ta'rifi (ixtiyoriy)"
    ),
    deadline_schedule: Optional[str] = Form(None),
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Nomi kiritilishi shart")

    assignee = await db.scalar(select(User).where(User.id == assignee_id))
    if assignee is None:
        raise HTTPException(status_code=400, detail="Bunday xodim topilmadi")
    if category_id is not None and await svc.get_category(db, category_id) is None:
        raise HTTPException(status_code=400, detail="Bunday kategoriya topilmadi")

    # The template is not optional. Everything downstream is anchored to it:
    # the fingerprint that says the employee uploaded the right file, the
    # confirm step that makes the item usable at all, and the coordinates of
    # every range they drag. An item created without one could never be
    # confirmed, so its assignee would see the topshiriq and be refused on
    # upload forever, with no way for the admin to attach a file afterwards.
    if template is None or not template.filename:
        raise HTTPException(status_code=400, detail="Shablon Excel fayli shart")

    schedule = _parse_deadline_schedule(deadline_schedule)
    item = DashboardItem(
        title=title,
        category_id=category_id,
        assignee_id=assignee_id,
        period=period,
        dashboard_spec=_parse_spec_field(dashboard_spec),
        created_by=current_user.id,
        deadline_schedule=schedule,
        cycle_due_at=svc.next_due_at(period, schedule=schedule),
        next_notify_at=None,
    )
    db.add(item)
    await db.flush()
    item.next_notify_at = svc.first_notify_at(item.cycle_due_at)

    data = await template.read()
    if not data:
        raise HTTPException(status_code=400, detail="Shablon fayli bo'sh")
    if len(data) > MAX_EXCEL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Shablon hajmi {MAX_EXCEL_BYTES // (1024 * 1024)} MB dan oshmasligi kerak",
        )
    name = _safe_name(template.filename, "shablon.xlsx")
    key = f"dashboard-items/{item.id}/template/{name}"
    put_object(key, data, template.content_type)
    item.template_minio_key = key
    item.template_filename = name
    item.template_size_bytes = len(data)

    await db.commit()

    await _notify_item_created(db, item, current_user.id)

    item = await svc.get_item(db, item.id)
    return await _item_out(db, item)


@router.post("/items/self", response_model=DashboardItemOut, status_code=status.HTTP_201_CREATED)
async def create_own_item(
    title: str = Form(...),
    period: DashboardPeriod = Form(...),
    category_id: Optional[uuid.UUID] = Form(None),
    file: Optional[UploadFile] = File(None),
    deadline_schedule: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Xodim o'ziga o'zi topshiriq yaratadi («Rahbar dashboardiga»).

    Boshqaruv ruxsati kerak emas — mas'ul har doim chaqiruvchining o'zi. Fayl
    yuklansa u ham shablon, ham birinchi hisobot bo'ladi, shuning uchun
    topshiriq darhol tasdiqlangan holda yaratiladi: o'z fayliga o'zi qarab
    turgan odamdan uni yana tasdiqlashni so'rash ortiqcha qadam.

    Dashboard shu yerda tuzilmaydi — uni xodim yuklama tahrirlagichida
    kataklarni tanlab yig'adi.
    """
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Nomi kiritilishi shart")
    # Same reason as /items: the file is what confirms the item, and an
    # unconfirmed item refuses every upload for good. Here it is stricter
    # still — the file IS the first report.
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail="Excel fayl shart")
    if category_id is not None and await svc.get_category(db, category_id) is None:
        raise HTTPException(status_code=400, detail="Bunday kategoriya topilmadi")

    schedule = _parse_deadline_schedule(deadline_schedule)
    item = DashboardItem(
        title=title,
        category_id=category_id,
        assignee_id=current_user.id,
        period=period,
        created_by=current_user.id,
        deadline_schedule=schedule,
        cycle_due_at=svc.next_due_at(period, schedule=schedule),
        next_notify_at=None,
    )
    db.add(item)
    await db.flush()
    item.next_notify_at = svc.first_notify_at(item.cycle_due_at)

    data = await _upload_bytes(file)
    try:
        fingerprint = fp_mod.take(data)
        parsed = parse_workbook(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    name = _safe_name(file.filename, "shablon.xlsx")
    key = f"dashboard-items/{item.id}/template/{name}"
    put_object(key, data, file.content_type)
    item.template_minio_key = key
    item.template_filename = name
    item.template_size_bytes = len(data)
    item.template_fingerprint = fingerprint
    item.confirmed_at = datetime.now(timezone.utc)

    submission = DashboardSubmission(
        item_id=item.id,
        author_id=current_user.id,
        title=title,
        minio_key="",
        filename=_safe_name(file.filename, "hisobot.xlsx"),
        size_bytes=len(data),
        parsed=parsed,
        status=SubmissionStatus.ANALYSED,
    )
    db.add(submission)
    await db.flush()
    submission.minio_key = f"dashboard-submissions/{submission.id}/{submission.filename}"
    put_object(submission.minio_key, data, file.content_type)

    await db.commit()
    item = await svc.get_item(db, item.id)
    return await _item_out(db, item)


@router.patch("/items/{item_id}", response_model=DashboardItemOut)
async def update_item(
    item_id: uuid.UUID,
    body: DashboardItemUpdate,
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)

    if body.title is not None:
        item.title = body.title.strip()
    if body.assignee_id is not None:
        if await db.scalar(select(User.id).where(User.id == body.assignee_id)) is None:
            raise HTTPException(status_code=400, detail="Bunday xodim topilmadi")
        item.assignee_id = body.assignee_id
    schedule_changed = "deadline_schedule" in body.model_fields_set
    if schedule_changed:
        item.deadline_schedule = (
            body.deadline_schedule.model_dump()
            if body.deadline_schedule
            else svc.normalized_deadline_schedule()
        )
    if body.period is not None:
        item.period = body.period
    if body.period is not None or schedule_changed:
        item.cycle_due_at = svc.next_due_at(
            item.period, schedule=item.deadline_schedule
        )
        item.next_notify_at = svc.first_notify_at(item.cycle_due_at)
    if body.is_active is not None:
        item.is_active = body.is_active
    # Aynan `category_id` kabi: aniq null — ta'rifni o'chirish, kalit umuman
    # bo'lmasa — tegilmaydi.
    if "dashboard_spec" in body.model_fields_set:
        spec = body.dashboard_spec
        item.dashboard_spec = None if (not spec or spec_mod.is_empty(spec)) else spec
    # Explicit null clears the category; an absent key leaves it alone.
    if "category_id" in body.model_fields_set:
        if body.category_id is not None and await svc.get_category(db, body.category_id) is None:
            raise HTTPException(status_code=400, detail="Bunday kategoriya topilmadi")
        item.category_id = body.category_id

    await db.commit()
    item = await svc.get_item(db, item_id)
    return await _item_out(db, item)


@router.delete("/items/{item_id}", status_code=204)
async def delete_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Topshiriqni o'chirish — boshqaruvchi, yoki uni O'ZI yaratgan odam.

    «Rahbar dashboardiga» sahifasida xodim o'ziga o'zi topshiriq yaratadi
    (`/items/self`). Uni o'chirishni faqat adminga qoldirish — xato nom bilan
    yoki noto'g'ri fayl bilan yaratilgan topshiriqni tozalash uchun har safar
    admin so'rashga majbur qilardi. Shuning uchun YARATGAN odam o'zinikini
    o'chira oladi.

    Boshqa birovning topshirig'i uchun hamon boshqaruv ruxsati kerak: xodim
    o'ziga biriktirilgan (lekin admin yaratgan) topshiriqni o'chira olmaydi —
    u topshiriqni bermagan, faqat bajaradi.
    """
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)

    if item.created_by != current_user.id:
        redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        if not await perm_service.has_permission(
            current_user, Permission.DASHBOARD_FILES_MANAGE, db=db, redis=redis
        ):
            raise HTTPException(
                status_code=403,
                detail="Faqat o'zingiz yaratgan topshiriqni o'chira olasiz",
            )

    keys = [s.minio_key for s in item.submissions]
    if item.template_minio_key:
        keys.append(item.template_minio_key)
    await db.delete(item)
    await db.commit()
    # Best-effort blob cleanup — a stale object is harmless, a failed request is not.
    for key in keys:
        try:
            delete_object(key)
        except Exception:  # noqa: BLE001
            pass


@router.get("/items/{item_id}/template")
async def download_template(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)
    if not item.template_minio_key:
        raise HTTPException(status_code=404, detail="Bu topshiriqda shablon yo'q")
    return _stream_object(item.template_minio_key, item.template_filename or "shablon.xlsx")


# ── submissions ─────────────────────────────────────────────────────────────


@router.post(
    "/items/{item_id}/submissions",
    response_model=SubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_submission(
    item_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str = Form(...),
    # Steers the prose summary only — it can reach no figure on the dashboard.
    user_prompt: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload the filled sheet.

    No model is called for the dashboard. The file is checked against the
    template's fingerprint, its shape is compared with the one the saved
    layout was built against, and the numbers are recomputed. Building or
    changing the layout happens in the editor, not here.
    """
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)
    if item.assignee_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="Bu topshiriq sizga biriktirilmagan"
        )
    if item.confirmed_at is None:
        raise HTTPException(
            status_code=400,
            detail="Topshiriq hali tasdiqlanmagan — administrator shablonni tekshirishi kerak",
        )

    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Sarlavha kiritilishi shart")

    data = await _upload_bytes(file)
    try:
        uploaded_fp = fp_mod.take(data)
        _sheets, parsed, workbook = _parse_excel_bytes(data)
        grid = grid_mod.read_grid(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Is this the right file? Named differences, never a bare "wrong file" —
    # a wrong file, a renamed sheet and an edited header need three fixes.
    problems = fp_mod.compare(item.template_fingerprint or {}, uploaded_fp)
    if problems:
        raise HTTPException(
            status_code=400,
            detail="Yuklangan fayl shablonga mos kelmaydi. " + " ".join(problems),
        )

    # Has it changed shape under the saved layout? Same shape recomputes
    # silently; a different one is flagged and blocks approval until answered.
    drift = drift_mod.check(
        item.dashboard_spec or {}, item.template_fingerprint or {}, uploaded_fp
    )

    # The optional prose summary — the only LLM call left in the product, and
    # it touches no figure. With no key it returns None and we carry on; a
    # configured provider failing IS worth telling the uploader about.
    summary: str | None = None
    notes: list[str] = []
    try:
        summary = await summarize(
            admin_prompt=item.title,
            user_prompt=(user_prompt or "").strip() or None,
            workbook=workbook,
        )
    except Exception as exc:  # noqa: BLE001 — surfaced verbatim, upload still saved
        notes.append(str(exc))

    effective_spec: dict | None = None
    computed: dict | None = None
    if item.dashboard_spec:
        effective_spec, rejects = spec_mod.validate_spec(item.dashboard_spec, grid)
        computed = compute_mod.compute(effective_spec, grid)
        notes.extend(rejects)

    skipped = skipped_note(parsed).strip()
    if skipped:
        notes.append(skipped)
    if drift["drifted"]:
        notes.append(drift["message"])

    # Serialize the occurrence hand-off with the 19:00/21:00 scheduler.
    item = await svc.get_item(db, item_id, for_update=True)
    if not item:
        raise HTTPException(status_code=404)
    if item.assignee_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="Bu topshiriq sizga biriktirilmagan"
        )

    submission = DashboardSubmission(
        item_id=item.id,
        author_id=current_user.id,
        title=title,
        minio_key="",
        filename=_safe_name(file.filename, "hisobot.xlsx"),
        size_bytes=len(data),
        parsed=parsed,
        user_prompt=(user_prompt or "").strip() or None,
        summary_text=summary,
        ai_error="\n".join(notes) or None,
        dashboard=computed,
        dashboard_spec=effective_spec,
        drift=drift if drift["drifted"] else None,
        status=SubmissionStatus.ANALYSED,
    )
    db.add(submission)
    await db.flush()
    submission.minio_key = f"dashboard-submissions/{submission.id}/{submission.filename}"
    put_object(submission.minio_key, data, file.content_type)
    await db.commit()
    await db.refresh(submission)
    return await _submission_out(db, submission)


@router.post("/grid-preview", response_model=GridOut)
async def grid_preview(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
):
    """The grid for a file that has not been saved yet.

    The admin picks a template in the create dialog and must see the sheet
    BEFORE the item exists — "upload the template and the same table renders
    just below it" is the whole point of the step. /items/{id}/grid cannot
    serve that: there is no id yet.

    Nothing is stored. The file is read, drawn, and dropped.
    """
    data = await _upload_bytes(file)
    try:
        grid = grid_mod.read_grid(data)
        note = skipped_note(parse_workbook(data)).strip()
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return GridOut(**grid, note=note or None)


@router.get("/items/{item_id}/grid", response_model=GridOut)
async def item_grid(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The template sheet, exactly as it sits in the file.

    What the admin compares against the file before confirming. Cells carry
    their real A1 addresses, blank rows and merged ranges included — the
    normalised parse would have tidied away precisely the things a person
    checks for.
    """
    item = await svc.get_item(db, item_id)
    if not item or not item.template_minio_key:
        raise HTTPException(status_code=404, detail="Bu topshiriqda shablon yo'q")
    try:
        data = await run_in_threadpool(_read_stored_excel, item.template_minio_key)
        grid = grid_mod.read_grid(data)
        note = skipped_note(parse_workbook(data)).strip()
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 — MinIO nosozligi 500 emas
        raise HTTPException(
            status_code=503, detail=f"Saqlangan faylni o'qib bo'lmadi: {exc}"
        )
    return GridOut(**grid, note=note or None)


@router.post("/items/{item_id}/confirm", response_model=DashboardItemOut)
async def confirm_item(
    item_id: uuid.UUID,
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    """The admin has compared the rendered grid with the template.

    Takes the fingerprint — sheet names, column headers, data-row counts — and
    makes the item usable. Until this happens it is not offered to its
    assignee: a misread sheet has to be caught before anyone builds a layout
    on top of it, because every range they drag would be anchored to the wrong
    cells and nothing would look wrong.
    """
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)
    if not item.template_minio_key:
        raise HTTPException(status_code=400, detail="Bu topshiriqda shablon yo'q")

    try:
        data = await run_in_threadpool(_read_stored_excel, item.template_minio_key)
        item.template_fingerprint = fp_mod.take(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=503, detail=f"Saqlangan faylni o'qib bo'lmadi: {exc}"
        )

    item.confirmed_at = datetime.now(timezone.utc)
    await db.commit()
    item = await svc.get_item(db, item_id)
    return await _item_out(db, item)


@router.patch("/submissions/{submission_id}", response_model=SubmissionOut)
async def update_submission(
    submission_id: uuid.UUID,
    body: SubmissionUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Edit the generated summary before approving it."""
    submission = await svc.get_submission(db, submission_id)
    if not submission:
        raise HTTPException(status_code=404)
    if submission.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Faqat muallif tahrirlay oladi")
    if submission.status is SubmissionStatus.APPROVED:
        raise HTTPException(
            status_code=409, detail="Tasdiqlangan xulosani tahrirlab bo'lmaydi"
        )

    submission.summary_text = body.summary_text.strip()
    await db.commit()
    await db.refresh(submission)
    return await _submission_out(db, submission)


def _read_stored_excel(minio_key: str) -> bytes:
    """Saqlangan faylni MinIO'dan o'qish.

    Dashboardni qayta hisoblash uchun HAMMA varaq kerak, `submission.parsed`
    esa faqat asosiy varaqni saqlaydi. Faylning o'zi baribir turibdi, shuning
    uchun uni qayta o'qigan ma'qul — bu yangi ustun qo'shishdan arzonroq.
    """
    stream = get_object_stream(minio_key)
    try:
        return stream.read()
    finally:
        stream.close()
        stream.release_conn()


@router.get("/submissions/{submission_id}/sheets", response_model=list[SheetOut])
async def submission_sheets(
    submission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Yuklangan faylning varaqlari va ustunlari — tahrirlagich tanlovlari uchun.

    Ularsiz «Element qo'shish» tugmalari o'chiq turadi: yangi blok qaysi
    ustundan quriladi — noma'lum. Ilgari ro'yxat faqat «qayta hisoblash»
    javobida kelardi, ya'ni birinchi ochilishda hech qanday blok qo'shib
    bo'lmasdi.
    """
    submission = await svc.get_submission(db, submission_id)
    if not submission:
        raise HTTPException(status_code=404)

    try:
        data = await run_in_threadpool(_read_stored_excel, submission.minio_key)
        sheets = parse_workbook(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 — MinIO nosozligi 500 emas
        raise HTTPException(
            status_code=503, detail=f"Saqlangan faylni o'qib bo'lmadi: {exc}"
        )

    return [
        SheetOut(
            sheet_name=s["sheet_name"],
            row_count=s.get("row_count") or 0,
            columns=s.get("columns") or [],
            values=_distinct_values(s),
        )
        for s in sheets.get("sheets") or []
    ]


@router.patch("/submissions/{submission_id}/dashboard", response_model=DashboardPreviewOut)
async def update_submission_dashboard(
    submission_id: uuid.UUID,
    body: SubmissionDashboardUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save the layout the user built by picking cells.

    The endpoint the builder saves through. The spec arrives addressed by
    cell, is validated against THIS file's grid, and is computed. No model is
    involved at any point.

    The result is written in two places: to this submission (what is on
    screen) and to the item itself, so the next upload of the same shape
    recomputes into the same layout without anyone rebuilding it. That
    persistence is the whole reason the layout is worth building carefully.
    """
    submission = await svc.get_submission(db, submission_id)
    if not submission:
        raise HTTPException(status_code=404)

    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    is_manager = await perm_service.has_permission(
        current_user, Permission.DASHBOARD_FILES_MANAGE, db=db, redis=redis
    )
    if submission.author_id != current_user.id and not is_manager:
        raise HTTPException(status_code=403, detail="Faqat muallif tahrirlay oladi")

    requested_title = (body.title or submission.title).strip()
    if not requested_title:
        raise HTTPException(status_code=400, detail="Sarlavha bo'sh bo'lishi mumkin emas")

    try:
        data = await run_in_threadpool(_read_stored_excel, submission.minio_key)
        grid = grid_mod.read_grid(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 — MinIO nosozligi 500 emas
        raise HTTPException(
            status_code=503, detail=f"Saqlangan faylni o'qib bo'lmadi: {exc}"
        )

    effective, rejects = spec_mod.validate_spec(body.spec, grid)
    computed = compute_mod.compute(effective, grid)

    submission.title = requested_title
    submission.dashboard_spec = effective
    submission.dashboard = computed
    # Editing the layout answers the drift warning: the ranges have just been
    # looked at by the person who built them.
    submission.drift = None
    if body.save_to_item:
        item = await db.get(DashboardItem, submission.item_id)
        if item is not None and not spec_mod.is_empty(effective):
            item.dashboard_spec = effective
    await db.commit()
    await db.refresh(submission)

    sheets = [
        SheetOut(
            sheet_name=sheet["name"],
            columns=[],
            row_count=sheet.get("n_rows") or 0,
        )
        for sheet in (grid.get("sheets") or [])
    ]
    return DashboardPreviewOut(
        spec=effective,
        dashboard=computed,
        sheets=sheets,
        columns=[],
        row_count=(grid.get("sheets") or [{}])[0].get("n_rows") or 0,
        # The rejected blocks. A definition that stopped resolving must say so
        # — a block that silently vanished looks like a figure that was never
        # added.
        ai_error="\n".join(rejects) or None,
    )


@router.post("/submissions/{submission_id}/approve", response_model=SubmissionOut)
async def approve_submission(
    submission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Freeze the summary and publish it to the dashboard."""
    submission = await svc.get_submission(db, submission_id)
    if not submission:
        raise HTTPException(status_code=404)
    if submission.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Faqat muallif tasdiqlay oladi")
    # The empty-summary guard is gone. It predates the prose summary being
    # optional: with no OPENAI_API_KEY nothing could EVER be approved, which
    # would make a key the product does not otherwise need mandatory.
    if submission.drift:
        # The file changed shape under the saved layout. Approving now would
        # publish a dashboard whose ranges point at the old rows — complete on
        # screen, quietly missing whatever was added. Editing the layout
        # clears this, because that means someone looked at the ranges.
        raise HTTPException(
            status_code=400,
            detail="Fayl tuzilishi o'zgargan — dashboard oraliqlarini tekshiring va saqlang",
        )

    if submission.status is not SubmissionStatus.APPROVED:
        submission.status = SubmissionStatus.APPROVED
        submission.approved_at = datetime.now(timezone.utc)
        # db.get, NOT svc.get_item: the latter eager-loads `submissions` with
        # populate_existing=True, which would overwrite the pending status
        # change above with the row still on disk and silently lose the approval.
        item = await db.get(DashboardItem, submission.item_id)
        if item is not None:
            # Cycle answered — stop nagging until the next one opens.
            # Cycle answered — the next warning belongs to the following cycle.
            item.cycle_due_at = svc.next_due_at(
                item.period, schedule=item.deadline_schedule
            )
            item.next_notify_at = svc.first_notify_at(item.cycle_due_at)
        await db.commit()
        await db.refresh(submission)

    return await _submission_out(db, submission)


@router.get("/submissions/{submission_id}/file")
async def download_submission_file(
    submission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    submission = await svc.get_submission(db, submission_id)
    if not submission:
        raise HTTPException(status_code=404)
    return _stream_object(submission.minio_key, submission.filename)


# ── dashboard tickets ───────────────────────────────────────────────────────


@router.get("/ticket-categories", response_model=list[TicketCategoryOut])
async def list_ticket_categories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The dashboard's category tiles. Only categories that actually hold an
    approved summary are returned."""
    return [
        TicketCategoryOut(id=category_id, name=name, ticket_count=count)
        for category_id, name, count in await svc.ticket_category_counts(
            db, assignee_ids=await svc.visible_assignee_ids(db, current_user)
        )
    ]


@router.post("/tickets/reorder", status_code=status.HTTP_204_NO_CONTENT)
async def reorder_tickets(
    body: TicketReorderIn,
    category_id: Optional[uuid.UUID] = Query(None),
    all_categories: bool = Query(False),
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    try:
        await svc.reorder_tickets(
            db,
            item_ids=body.item_ids,
            category_id=category_id,
            uncategorized=not all_categories,
        )
    except svc.DashboardFilesError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/tickets", response_model=list[SummaryTicketOut])
async def list_tickets(
    category_id: Optional[uuid.UUID] = Query(
        None, description="Filter by category. Omit for the uncategorised default."
    ),
    all_categories: bool = Query(
        False, description="Ignore the uncategorised default and return everything."
    ),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Approved summaries as dashboard tickets.

    Default (no params) = items with no category, per spec.
    """
    rows = await svc.approved_tickets(
        db,
        category_id=category_id,
        uncategorized=not all_categories,
        limit=limit,
        assignee_ids=await svc.visible_assignee_ids(db, current_user),
    )
    return [
        SummaryTicketOut(
            id=submission.id,
            item_id=item.id,
            title=submission.title,
            summary_text=submission.summary_text or "",
            category_id=item.category_id,
            category_name=item.category.name if item.category else None,
            author_id=submission.author_id,
            author_name=await _user_name(db, submission.author_id),
            executor_name=item.assignee.full_name if item.assignee else None,
            executor_avatar_url=(
                f"/api/v1/users/{item.assignee_id}/avatar"
                if item.assignee and item.assignee.avatar_key
                else None
            ),
            upload_overdue=submission.created_at < svc.occurrence_start(item),
            approved_at=submission.approved_at,
            filename=submission.filename,
            size_bytes=submission.size_bytes,
            uploaded_at=submission.created_at,
            dashboard=submission.dashboard,
            dashboard_spec=submission.dashboard_spec,
        )
        for submission, item in rows
    ]
