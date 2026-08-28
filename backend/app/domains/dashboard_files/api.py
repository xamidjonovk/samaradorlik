import logging
import uuid
from datetime import datetime, timedelta, timezone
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
    CategoryCreate,
    CategoryOut,
    DashboardDeadlineSchedule,
    DashboardItemOut,
    DashboardItemUpdate,
    DashboardPreviewOut,
    ReportDashboardSpec,
    SheetOut,
    SubmissionDashboardUpdate,
    SubmissionOut,
    SubmissionUpdate,
    SummaryTicketOut,
    TicketReorderIn,
    TicketCategoryOut,
)
from app.domains.dashboard_files import dashboard as dash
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
        prompt_text=item.prompt_text,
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
    """Multipart formadagi `dashboard_spec` JSON matnini o'qiydi.

    Bo'sh yoki bo'sh spec — «ta'rif yo'q» degani (NULL saqlanadi), shunda
    keyingi yuklamada AI o'zi tuzadi. Shakli buzuq JSON esa jimgina yutilmaydi:
    admin nimadir yuborgan bo'lsa va u qabul qilinmasa, buni bilishi kerak.
    """
    text = (raw or "").strip()
    if not text:
        return None
    try:
        spec = ReportDashboardSpec.model_validate_json(text)
    except Exception as exc:  # noqa: BLE001 — pydantic/JSON xatosi bir xil javob beradi
        raise HTTPException(
            status_code=400, detail=f"Dashboard ta'rifi noto'g'ri: {exc}"
        ) from exc
    data = spec.model_dump()
    return None if dash.is_empty(data) else data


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
    prompt_text: str = Form(...),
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
    prompt_text = prompt_text.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Nomi kiritilishi shart")
    if not prompt_text:
        raise HTTPException(status_code=400, detail="Prompt matni kiritilishi shart")

    assignee = await db.scalar(select(User).where(User.id == assignee_id))
    if assignee is None:
        raise HTTPException(status_code=400, detail="Bunday xodim topilmadi")
    if category_id is not None and await svc.get_category(db, category_id) is None:
        raise HTTPException(status_code=400, detail="Bunday kategoriya topilmadi")

    schedule = _parse_deadline_schedule(deadline_schedule)
    item = DashboardItem(
        title=title,
        category_id=category_id,
        assignee_id=assignee_id,
        period=period,
        prompt_text=prompt_text,
        dashboard_spec=_parse_spec_field(dashboard_spec),
        created_by=current_user.id,
        deadline_schedule=schedule,
        cycle_due_at=svc.next_due_at(period, schedule=schedule),
        next_notify_at=None,
    )
    db.add(item)
    await db.flush()
    item.next_notify_at = svc.first_notify_at(item.cycle_due_at)

    if template is not None and template.filename:
        data = await template.read()
        if data:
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
    prompt_text: str = Form(...),
    category_id: Optional[uuid.UUID] = Form(None),
    template: Optional[UploadFile] = File(None),
    dashboard_spec: Optional[str] = Form(
        None, description="JSON: tahrirlangan dashboard ta'rifi (ixtiyoriy)"
    ),
    deadline_schedule: Optional[str] = Form(None),
    publish: bool = Form(
        False,
        description="Shablon faylni shu zahoti topshiriq ijrosi sifatida qabul qilib, dashboardga chiqarish",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Xodim o'ziga o'zi hisobot topshirig'ini yaratadi («Rahbar dashboardiga»).

    `POST /items` dan farqi ikkitasi:
      • mas'ul har doim chaqiruvchining o'zi — biror xodimga ish biriktirib
        bo'lmaydi, shuning uchun boshqaruv ruxsati talab qilinmaydi;
      • `publish=true` bo'lsa yuklangan fayl ayni shu so'rovda ijro sifatida
        qabul qilinadi va tasdiqlanadi — dashboardda darhol ko'rinadi.

    Biriktirish xabari yuborilmaydi: odam o'ziga o'zi bergan ishdan xabardor.
    """
    title = title.strip()
    prompt_text = prompt_text.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Nomi kiritilishi shart")
    if not prompt_text:
        raise HTTPException(status_code=400, detail="Prompt matni kiritilishi shart")
    if category_id is not None and await svc.get_category(db, category_id) is None:
        raise HTTPException(status_code=400, detail="Bunday kategoriya topilmadi")

    data: bytes | None = None
    if template is not None and template.filename:
        data = await _upload_bytes(template)
    if publish and not data:
        raise HTTPException(
            status_code=400, detail="Dashboardga chiqarish uchun Excel fayl kerak"
        )
    # Faylni saqlashdan OLDIN o'qiladi: buzuq Excel bo'lsa 400 qaytadi va
    # MinIO'da hech qanday egasiz obyekt qolmaydi.
    sheets: dict = {}
    parsed: dict = {}
    workbook: dict = {}
    if publish and data:
        sheets, parsed, workbook = _parse_excel_bytes(data)

    schedule = _parse_deadline_schedule(deadline_schedule)
    item = DashboardItem(
        title=title,
        category_id=category_id,
        assignee_id=current_user.id,
        period=period,
        prompt_text=prompt_text,
        dashboard_spec=_parse_spec_field(dashboard_spec),
        created_by=current_user.id,
        deadline_schedule=schedule,
        cycle_due_at=svc.next_due_at(period, schedule=schedule),
        next_notify_at=None,
    )
    db.add(item)
    await db.flush()
    item.next_notify_at = svc.first_notify_at(item.cycle_due_at)

    filename = _safe_name(template.filename if template else None, "shablon.xlsx")
    if data:
        key = f"dashboard-items/{item.id}/template/{filename}"
        put_object(key, data, template.content_type if template else None)
        item.template_minio_key = key
        item.template_filename = filename
        item.template_size_bytes = len(data)

    if publish and data:
        summary: str | None = None
        ai_error: str | None = None
        try:
            summary = await summarize(
                admin_prompt=item.prompt_text, user_prompt=None, workbook=workbook
            )
        except Exception as exc:  # noqa: BLE001 — xatoni yuklovchi o'zi ko'radi
            ai_error = str(exc)

        effective_spec, computed, dash_error, generated = await dash.build(
            title=item.title,
            admin_prompt=item.prompt_text,
            summary_text=summary,
            parsed=sheets,
            spec=item.dashboard_spec,
        )
        if generated and dash_error is None and not dash.is_empty(effective_spec):
            item.dashboard_spec = effective_spec
        if dash_error and not ai_error:
            ai_error = dash_error

        submission = DashboardSubmission(
            item_id=item.id,
            author_id=current_user.id,
            # Sarlavha topshiriq nomidan olinadi — xodim ikkinchi marta
            # yozib o'tirmaydi, dashboardda ham topshiriq nomi turadi.
            title=item.title,
            minio_key="",
            filename=filename,
            size_bytes=len(data),
            parsed=parsed,
            summary_text=summary,
            ai_error=ai_error,
            dashboard=computed,
            dashboard_spec=effective_spec,
            status=SubmissionStatus.APPROVED,
            approved_at=datetime.now(timezone.utc),
        )
        db.add(submission)
        await db.flush()
        submission.minio_key = (
            f"dashboard-submissions/{submission.id}/{submission.filename}"
        )
        put_object(
            submission.minio_key, data, template.content_type if template else None
        )
        # Joriy davr yopildi — keyingi ogohlantirish keyingi davrga.
        item.cycle_due_at = svc.next_due_at(
            period, schedule=item.deadline_schedule
        )
        item.next_notify_at = svc.first_notify_at(item.cycle_due_at)

    await db.commit()
    await _notify_item_created(db, item, current_user.id)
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
    if body.prompt_text is not None:
        item.prompt_text = body.prompt_text.strip()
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
        spec = body.dashboard_spec.model_dump() if body.dashboard_spec else None
        item.dashboard_spec = None if (spec is None or dash.is_empty(spec)) else spec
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
    current_user: User = Depends(require_permission(Permission.DASHBOARD_FILES_MANAGE)),
    db: AsyncSession = Depends(get_db),
):
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)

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
    prompt_text: Optional[str] = Form(None),
    user_prompt: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload the filled sheet and ask the AI for a summary."""
    item = await svc.get_item(db, item_id)
    if not item:
        raise HTTPException(status_code=404)
    if item.assignee_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="Bu topshiriq sizga biriktirilmagan"
        )

    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Sarlavha kiritilishi shart")

    # Old clients omit `prompt_text` and keep using the admin-created prompt.
    # When the employee edits the visible prompt before uploading, that value
    # becomes the recurring item's new base instruction as well as the prompt
    # used for this analysis.
    effective_prompt = (
        prompt_text.strip() if prompt_text is not None else item.prompt_text
    )
    if not effective_prompt:
        raise HTTPException(status_code=400, detail="Prompt matni kiritilishi shart")
    prompt_changed = effective_prompt != item.prompt_text

    data, sheets, parsed, workbook = await _read_excel(file)

    summary: str | None = None
    ai_error: str | None = None
    try:
        summary = await summarize(
            admin_prompt=effective_prompt,
            user_prompt=(user_prompt or "").strip() or None,
            workbook=workbook,
        )
    except Exception as exc:  # noqa: BLE001 — surfaced to the uploader verbatim
        ai_error = str(exc)

    # Raqamli dashboard.
    #
    #   • Xodim qo'shimcha ko'rsatma yozgan bo'lsa — ta'rif qaytadan tuziladi:
    #     admin promti + xodim ko'rsatmasi, mavjud ta'rif esa namuna sifatida
    #     beriladi (adminning bloklari yo'qolmaydi). Ilgari bu ko'rsatma
    #     dashboardga umuman ta'sir qilmasdi: saqlangan ta'rif bo'lsa AI
    #     chaqirilmasdi.
    #   • Ko'rsatma yo'q va ta'rif saqlangan bo'lsa — AI chaqirilmaydi, faqat
    #     qayta hisoblanadi: dashboard tarkibi o'zgarmaydi, raqamlar yangilanadi.
    extra_prompt = (user_prompt or "").strip() or None
    effective_spec, computed, dash_error, generated = await dash.build(
        title=item.title,
        admin_prompt=effective_prompt,
        user_prompt=extra_prompt,
        summary_text=summary,
        parsed=sheets,
        spec=item.dashboard_spec,
        regenerate=bool(extra_prompt or prompt_changed),
    )
    # Yangi tuzilgan ta'rif topshiriqqa yozib qo'yiladi — keyingi safar xodim
    # hech qanday promt bermay fayl yuklasa ham dashboard AYNAN shu tarkibda
    # qayta hisoblanadi. Xato bo'lsa (zaxira ta'rif ishlatilgan) saqlanmaydi:
    # vaqtinchalik nosozlik doimiy ko'rinishga aylanib qolmasin.
    generated_item_spec = (
        effective_spec
        if generated and dash_error is None and not dash.is_empty(effective_spec)
        else None
    )
    if generated_item_spec is not None:
        item.dashboard_spec = generated_item_spec
    if dash_error and not ai_error:
        # Matnli xulosa chiqqan bo'lsa, dashboard xatosi yuklashni buzmaydi —
        # lekin xodim nega zaxira ko'rinish turganini bilishi kerak.
        ai_error = dash_error

    # O'qib bo'lmagan varaqlar — ular jimgina yo'qolsa, «falon varaqdan ol»
    # degan ko'rsatma bajarilmagani sababsiz ko'rinadi.
    skipped = dash.skipped_note(sheets).strip()
    if skipped:
        ai_error = f"{ai_error}\n{skipped}" if ai_error else skipped

    # Serialize the occurrence hand-off with the 19:00/21:00 scheduler. The
    # expensive Excel/AI work is already finished, so this lock is held only
    # while the submission row is persisted.
    item = await svc.get_item(db, item_id, for_update=True)
    if not item:
        raise HTTPException(status_code=404)
    if item.assignee_id != current_user.id:
        raise HTTPException(
            status_code=403, detail="Bu topshiriq sizga biriktirilmagan"
        )
    item.prompt_text = effective_prompt
    # `populate_existing` on the locking read intentionally refreshed the row;
    # reapply the newly generated mapping before committing the submission.
    if generated_item_spec is not None:
        item.dashboard_spec = generated_item_spec

    submission = DashboardSubmission(
        item_id=item.id,
        author_id=current_user.id,
        title=title,
        minio_key="",  # set below, once the row has an id
        filename=_safe_name(file.filename, "hisobot.xlsx"),
        size_bytes=len(data),
        user_prompt=(user_prompt or "").strip() or None,
        parsed=parsed,
        summary_text=summary,
        ai_error=ai_error,
        dashboard=computed,
        dashboard_spec=effective_spec,
        status=SubmissionStatus.ANALYSED,
    )
    db.add(submission)
    await db.flush()

    submission.minio_key = f"dashboard-submissions/{submission.id}/{submission.filename}"
    put_object(submission.minio_key, data, file.content_type)
    # An upload, even while it is still being reviewed, satisfies this
    # occurrence for reminder purposes. Keep the deadline so the scheduler can
    # advance it at 21:00 without sending a missing-file warning.
    await db.commit()
    await db.refresh(submission)
    return await _submission_out(db, submission)


@router.post("/dashboard-preview", response_model=DashboardPreviewOut)
async def dashboard_preview(
    file: UploadFile = File(..., description="Shablon yoki namuna Excel"),
    prompt_text: str = Form(""),
    title: str = Form(""),
    spec: Optional[str] = Form(
        None, description="JSON: tahrirlangan ta'rif. Berilsa AI chaqirilmaydi."
    ),
    # Boshqaruv ruxsati talab qilinmaydi: xodim ham «Rahbar dashboardiga»
    # bo'limida o'z faylini ko'rib, ta'rifni sozlaydi. Chaqiruvchi faqat
    # o'zi yuborgan faylni ko'radi — fayl saqlanmaydi ham.
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Topshiriq yaratishdan OLDIN dashboardni ko'rish.

    Ikki holatda chaqiriladi:
      1. `spec` berilmagan — shablon fayl va promt bo'yicha AI ta'rif tuzadi;
      2. `spec` berilgan — admin tahrirlagan ta'rif shu faylga qo'llanadi va
         faqat qayta hisoblanadi (AI chaqirilmaydi, javob bir zumda keladi).

    Fayl saqlanmaydi: bu faqat ko'rish qadami. Saqlash `POST /items` da
    `dashboard_spec` maydoni orqali bo'ladi.
    """
    _, sheets, _, _ = await _read_excel(file)

    effective, computed, error, _ = await dash.build(
        title=title.strip() or (file.filename or "Hisobot"),
        admin_prompt=prompt_text.strip(),
        parsed=sheets,
        spec=_parse_spec_field(spec),
    )
    # Ustunlar varaq bo'yicha qaytadi: tahrirlash oynasida admin avval
    # varaqni, keyin o'sha varaqning ustunini tanlaydi.
    return DashboardPreviewOut(
        spec=ReportDashboardSpec.model_validate(effective),
        dashboard=computed,
        sheets=[
            SheetOut(
                sheet_name=s["sheet_name"],
                row_count=s.get("row_count") or 0,
                columns=s.get("columns") or [],
                values=_distinct_values(s),
            )
            for s in sheets.get("sheets") or []
        ],
        columns=(sheets.get("sheets") or [{}])[0].get("columns") or [],
        row_count=sum(s.get("row_count") or 0 for s in sheets.get("sheets") or []),
        ai_error=error,
    )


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
    """Xodim (yoki admin) dashboardni o'z faylига moslab tahrirlaydi.

    Admin topshiriq yaratishda ko'rinishni sozlab qo'yadi, lekin xodimning
    jadvali har safar bir xil bo'lmaydi: ustun qo'shilishi, varaq nomi
    o'zgarishi mumkin. Shuning uchun yuklagan odam ham AYNAN o'sha
    tahrirlagichdan foydalanadi.

    Natija ikki joyga yoziladi: shu yuklamaga (ko'rilgan holat) va
    topshiriqning o'ziga (`dashboard_spec`) — keyingi safar xodim hech narsa
    sozlamasdan fayl yuklasa ham dashboard shu ko'rinishda chiqadi.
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
    # Tasdiqlangan yuklamaning KO'RINISHI tahrirlanadi, XULOSA MATNI esa yo'q
    # (uni `update_submission` hamon qulflaydi). Sabab: rahbar dashboardida
    # allaqachon chiqib turgan blokni to'g'rilash — eng ko'p so'raladigan ish,
    # va uning yagona yo'li faylni qaytadan yuklash bo'lib qolgan edi.

    try:
        data = await run_in_threadpool(_read_stored_excel, submission.minio_key)
        sheets = parse_workbook(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:  # noqa: BLE001 — MinIO nosozligi 500 emas, aniq xabar
        raise HTTPException(
            status_code=503, detail=f"Saqlangan faylni o'qib bo'lmadi: {exc}"
        )

    spec = body.spec.model_dump()
    effective, _rejects = dash.validate_spec(spec, sheets)

    # «Promtga qo'shimcha qo'shib yangi element qo'shdirish»: mavjud ta'rif
    # AI'ga NAMUNA sifatida beriladi, ustiga so'ralgan blok qo'shiladi. Ta'rif
    # noldan tuzilmaydi — aks holda bitta jumla butun ko'rinishni o'chirardi.
    ai_error: str | None = None
    ai_prompt = (body.ai_prompt or "").strip()
    block_prompt = (body.block_prompt or "").strip()

    if block_prompt and body.block_kind:
        # BITTA element promt bo'yicha qayta yoziladi. Qolgan bloklar shu
        # yerda o'z joyida qoladi — almashtirish ro'yxatning aynan o'sha
        # o'rnida bo'ladi, ya'ni element dashboardda sakramaydi ham.
        item_for_prompt = await db.get(DashboardItem, submission.item_id)
        kind = body.block_kind
        blocks = list(effective.get(kind) or [])
        at = body.block_index if body.block_index is not None else -1
        current_block = blocks[at] if 0 <= at < len(blocks) else None
        new_block, ai_error = await dash.edit_block(
            kind=kind,
            block=current_block,
            instruction=block_prompt,
            title=requested_title,
            admin_prompt=(body.prompt_override or "").strip()
            or (item_for_prompt.prompt_text if item_for_prompt else ""),
            parsed=sheets,
            summary_text=submission.summary_text,
        )
        if new_block and not ai_error:
            if 0 <= at < len(blocks):
                blocks[at] = new_block
            else:
                blocks.append(new_block)
            # `edit_block` AI qiymatlarini allaqachon `trusted=False` bilan
            # tozaladi va mavjud foydalanuvchi manual banner ustunlarini
            # qayta qo'shdi. Ikkinchi tekshiruv ularni yana o'chirmasligi kerak.
            effective, _ = dash.validate_spec(
                {**effective, kind: blocks}, sheets, trusted=True
            )
    elif ai_prompt or body.regenerate:
        item_for_prompt = await db.get(DashboardItem, submission.item_id)
        # Tahrirlash rejimida promt hali saqlanmagan bo'lishi mumkin — admin
        # uni avval SINAB ko'radi, keyin saqlaydi.
        admin_prompt = (body.prompt_override or "").strip() or (
            item_for_prompt.prompt_text if item_for_prompt else ""
        )
        generated, ai_error = await dash.generate_spec(
            title=requested_title,
            admin_prompt=admin_prompt,
            user_prompt=ai_prompt or None,
            summary_text=submission.summary_text,
            parsed=sheets,
            # `regenerate` — namuna berilmaydi, ya'ni natija mavjud ta'rif
            # bilan BIRLASHTIRILMAYDI, uni butunlay almashtiradi.
            base_spec=None if body.regenerate else effective,
        )
        # Zaxira ta'rif (AI ishlamadi) mavjud ko'rinishni yo'q qilib
        # yubormasin — xato bo'lsa tahrirlangan ta'rif o'z holicha qoladi.
        #
        # Va natija ALMASHTIRILMAYDI, BIRLASHTIRILADI: model ba'zan ta'rifning
        # bir qismini qaytarib qolganini tashlab ketardi, ya'ni bitta blok
        # qo'shdirgan odam ikkitasini yo'qotardi.
        if not dash.is_empty(generated) and ai_error is None:
            if body.regenerate:
                effective, _ = dash.validate_spec(generated, sheets)
            else:
                merged, _ = dash.validate_spec(
                    dash.merge_specs(effective, generated), sheets
                )
                effective = merged

    computed = dash.compute(effective, sheets)

    # `persist=False` — tahrirlash rejimidagi oldindan ko'rish. Natija
    # qaytariladi, lekin DB'ga tegilmaydi: boshqalar ko'radigan dashboard
    # faqat «Saqlash» bosilganda (persist=True) o'zgaradi.
    if body.persist:
        if body.title is not None:
            submission.title = requested_title
        submission.dashboard_spec = effective
        # Qo'lda tahrir qilingan matn/qiymatlar faqat HOZIRGI yuklamaga
        # tegishli. `dashboard_spec` o'zgarmaydi, shuning uchun yangi Excel
        # kelganda `compute()` yana fayldagi haqiqiy qiymatlarni chiqaradi.
        submission.dashboard = body.manual_dashboard or computed
        if body.save_to_item:
            item = await db.get(DashboardItem, submission.item_id)
            if item is not None:
                if body.title is not None:
                    item.title = requested_title
                # AI bilan qo'shilgan yoki almashtirilgan blok faqat JSON
                # ta'rifda emas, asosiy promptda ham qoladi. Aks holda yangi
                # fayl yuklanganda eski prompt generatsiyani avvalgi holatga
                # qaytarardi.
                instruction = ai_prompt or block_prompt
                if instruction and ai_error is None:
                    item.prompt_text = dash.append_prompt_instruction(
                        (body.prompt_override or item.prompt_text), instruction
                    )
                if not dash.is_empty(effective):
                    item.dashboard_spec = effective
        await db.commit()
    else:
        # Yuklanmagan o'zgarishlar sessiyada osilib qolmasin.
        db.expunge_all()

    return DashboardPreviewOut(
        spec=ReportDashboardSpec.model_validate(effective),
        dashboard=body.manual_dashboard if body.persist and body.manual_dashboard else computed,
        sheets=[
            SheetOut(
                sheet_name=s["sheet_name"],
                row_count=s.get("row_count") or 0,
                columns=s.get("columns") or [],
                values=_distinct_values(s),
            )
            for s in sheets.get("sheets") or []
        ],
        columns=(sheets.get("sheets") or [{}])[0].get("columns") or [],
        row_count=sum(s.get("row_count") or 0 for s in sheets.get("sheets") or []),
        ai_error=ai_error,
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
    if not (submission.summary_text or "").strip():
        raise HTTPException(status_code=400, detail="Bo'sh xulosani tasdiqlab bo'lmaydi")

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
            prompt_text=item.prompt_text,
        )
        for submission, item in rows
    ]
