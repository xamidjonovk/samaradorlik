"""Majlis — HTTP layer.

No business logic here: validate, delegate to `service`, serialise. Every write
path goes through `require_permission(...)` plus `service.assert_can_include`,
so switching the capability on later is configuration rather than a rewrite.

Attachments are streamed through a permission-checked endpoint — never a
presigned link, never a public bucket — matching how Topshiriq files are served.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from typing import List, Optional

import redis.asyncio as aioredis
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import (
    get_current_user,
    get_current_user_media,
    require_permission,
)
from app.domains.majlis import service as majlis_svc
from app.domains.majlis.models import (
    MAX_FILES_PER_MAJLIS,
    Majlis,
    MajlisFile,
    MajlisParticipant,
    MajlisStatus,
)
from app.domains.majlis.schemas import (
    MajlisCreate,
    MajlisDayCountOut,
    MajlisListItemOut,
    MajlisOut,
    MajlisPageOut,
    MajlisTodayCountOut,
    MajlisUpdate,
)
from app.domains.permissions import service as perm_service
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db
from app.shared.storage import MAX_UPLOAD_BYTES, get_object_stream, put_object, stat_object

router = APIRouter(prefix="/majlis", tags=["majlis"])

#: Same ceiling the Topshiriq assistenti enforces for one submission.
MAX_TOTAL_BYTES = 28 * 1024 * 1024


# ---------------------------------------------------------------------------
# Permission helpers
# ---------------------------------------------------------------------------

async def _has(user: User, permission: Permission, db: AsyncSession) -> bool:
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    return await perm_service.has_permission(user, permission, db=db, redis=redis)


async def _scope(user: User, db: AsyncSession) -> tuple[bool, bool]:
    """(can_view_all, can_manage_all) for this caller."""
    return (
        await _has(user, Permission.MAJLIS_VIEW_ALL, db),
        await _has(user, Permission.MAJLIS_MANAGE, db),
    )


# ---------------------------------------------------------------------------
# Multipart parsing
# ---------------------------------------------------------------------------

def _parse_participant_ids(raw: Optional[str]) -> List[uuid.UUID]:
    """Accept a JSON array of UUID strings; empty/absent means nobody."""
    if not raw or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Ishtirokchilar ro'yxati noto'g'ri")
    if not isinstance(parsed, list):
        raise HTTPException(status_code=400, detail="Ishtirokchilar ro'yxati noto'g'ri")
    out: List[uuid.UUID] = []
    for item in parsed:
        try:
            uid = uuid.UUID(str(item))
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="Ishtirokchi identifikatori noto'g'ri")
        if uid not in out:
            out.append(uid)
    return out


async def _read_uploads(files: Optional[List[UploadFile]]) -> list[tuple[UploadFile, bytes]]:
    uploads: list[tuple[UploadFile, bytes]] = []
    if not files:
        return uploads
    if len(files) > MAX_FILES_PER_MAJLIS:
        raise HTTPException(
            status_code=400,
            detail=f"Ko'pi bilan {MAX_FILES_PER_MAJLIS} ta fayl biriktirish mumkin",
        )
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"'{f.filename}' hajmi {MAX_UPLOAD_BYTES // (1024 * 1024)} MB dan oshdi",
            )
        uploads.append((f, data))
    total = sum(len(d) for _, d in uploads)
    if total > MAX_TOTAL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Fayllar hajmi {MAX_TOTAL_BYTES // (1024 * 1024)} MB dan oshmasligi kerak",
        )
    return uploads


def _store_uploads(
    db: AsyncSession, majlis_id: uuid.UUID, uploads: list[tuple[UploadFile, bytes]]
) -> None:
    for f, data in uploads:
        key = f"majlis/{majlis_id}/files/{uuid.uuid4()}-{f.filename or 'fayl'}"
        put_object(key, data, content_type=f.content_type or "application/octet-stream")
        db.add(
            MajlisFile(
                majlis_id=majlis_id,
                storage_key=key,
                filename=f.filename or "fayl",
                content_type=f.content_type or "application/octet-stream",
                size_bytes=len(data),
            )
        )


async def _paginate(
    db: AsyncSession,
    stmt,
    order_by,
    page: int,
    page_size: int,
) -> MajlisPageOut:
    """One page of meetings plus the full count, for the list views."""
    total = int(
        (
            await db.execute(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
        ).scalar_one()
        or 0
    )
    rows = (
        (
            await db.execute(
                stmt.order_by(order_by).offset((page - 1) * page_size).limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return MajlisPageOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[majlis_svc.to_list_item(m) for m in rows],
    )


async def _validate_participants(
    db: AsyncSession, participant_ids: List[uuid.UUID]
) -> None:
    if not participant_ids:
        return
    rows = (
        await db.execute(
            select(User.id).where(
                User.id.in_(participant_ids),
                User.is_active == True,  # noqa: E712 — SQL boolean, not identity
                User.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    if len(set(rows)) != len(participant_ids):
        raise HTTPException(
            status_code=400, detail="Tanlangan ishtirokchilardan biri topilmadi"
        )


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@router.post("", response_model=MajlisOut, status_code=status.HTTP_201_CREATED)
async def create_majlis(
    title: str = Form(...),
    starts_at_local: datetime = Form(...),
    description: Optional[str] = Form(None),
    location: Optional[str] = Form(None),
    duration_minutes: int = Form(60),
    participant_ids: Optional[str] = Form(None),
    files: Optional[List[UploadFile]] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.MAJLIS_CREATE)),
) -> MajlisOut:
    """Create a meeting and tell its participants.

    The row is committed BEFORE any Telegram message is attempted, so a dead
    bot or an unlinked account can never lose the meeting itself.
    """
    payload = MajlisCreate(
        title=title,
        description=description,
        location=location,
        starts_at_local=starts_at_local,
        duration_minutes=duration_minutes,
        participant_ids=_parse_participant_ids(participant_ids),
    )

    starts_at = payload.starts_at_utc()
    if starts_at <= majlis_svc.now_utc():
        raise HTTPException(
            status_code=400, detail="O'tgan vaqtga majlis belgilab bo'lmaydi"
        )

    await _validate_participants(db, payload.participant_ids)
    await majlis_svc.assert_can_include(db, current_user, payload.participant_ids)

    uploads = await _read_uploads(files)

    majlis = Majlis(
        title=payload.title,
        description=payload.description,
        starts_at=starts_at,
        duration_minutes=payload.duration_minutes,
        location=payload.location,
        creator_id=current_user.id,
        status=MajlisStatus.SCHEDULED,
        skip_reminder=majlis_svc.should_skip_reminder(starts_at),
        reminder_armed_for=starts_at,
    )
    db.add(majlis)
    await db.flush()

    for uid in payload.participant_ids:
        db.add(MajlisParticipant(majlis_id=majlis.id, user_id=uid))
    _store_uploads(db, majlis.id, uploads)

    await db.commit()

    # Delivery comes after the commit — see the docstring.
    await majlis_svc.send_creation_notices(db, majlis, current_user.full_name)
    await db.commit()

    await db.refresh(majlis)
    await majlis_svc.notify_watchers(db, majlis, majlis_svc.WS_CREATED)
    return majlis_svc.to_detail(majlis, can_manage_flag=True)


# ---------------------------------------------------------------------------
# Read — literal paths first so they are not captured by /{majlis_id}
# ---------------------------------------------------------------------------

@router.get("/month", response_model=List[MajlisDayCountOut])
async def month_counts(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[MajlisDayCountOut]:
    """Per-day counts for one month grid. One month at a time, deliberately.

    Ikkita son qaytadi: kutilayotgan (qizil) va tugagan/bekor qilingan (yashil).
    Ikkalasi ham bir kunda bo'lishi mumkin, shuning uchun yig'ib yuborilmaydi.
    """
    can_view_all, _ = await _scope(current_user, db)
    start_utc, end_utc = majlis_svc.month_bounds_utc(year, month)
    now = majlis_svc.now_utc()

    base = majlis_svc.visible_query(current_user, can_view_all).where(
        Majlis.starts_at >= start_utc,
        Majlis.starts_at < end_utc,
    )
    rows = (await db.execute(base)).scalars().all()

    counts: dict[str, list[int]] = {}
    for m in rows:
        key = majlis_svc.to_tashkent(m.starts_at).date().isoformat()
        cell = counts.setdefault(key, [0, 0])
        cell[1 if majlis_svc.is_finished(m, now) else 0] += 1
    return [
        MajlisDayCountOut(day=d, count=c[0], closed_count=c[1])
        for d, c in sorted(counts.items())
    ]


@router.get("/day", response_model=List[MajlisListItemOut])
async def day_list(
    date_: date = Query(..., alias="date"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[MajlisListItemOut]:
    """Everything scheduled on one Asia/Tashkent day.

    Tugaganlari ham qaytadi, lekin `closed=true` bilan — ekranda alohida
    guruhda, so'nib turgan holda ko'rinadi. Ular umuman qaytmasa, kalendardagi
    yashil belgi bosilganda bo'sh ro'yxat chiqib, ko'rsatkich yolg'on bo'lardi.
    `Tarix` bo'limi o'z o'rnida qoladi.
    """
    can_view_all, _ = await _scope(current_user, db)
    start_utc, end_utc = majlis_svc.day_bounds_utc(date_)
    now = majlis_svc.now_utc()

    stmt = (
        majlis_svc.visible_query(current_user, can_view_all)
        .where(
            Majlis.starts_at >= start_utc,
            Majlis.starts_at < end_utc,
        )
        .order_by(Majlis.starts_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [majlis_svc.to_list_item(m, now=now) for m in rows]


@router.get("/mine", response_model=MajlisPageOut)
async def my_majlis(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    closed: bool = Query(False, description="True — yopilganlarini ko'rsatadi"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MajlisPageOut:
    """Meetings THIS user created.

    Distinct from the calendar, which shows everything they are involved in.
    An organiser needs one place that answers "what did I call?" — including
    meetings nobody else was invited to, which is exactly the case that is
    hardest to find by walking the grid.
    """
    cond = (
        majlis_svc.finished_condition()
        if closed
        else majlis_svc.not_finished_condition()
    )
    order = Majlis.starts_at.desc() if closed else Majlis.starts_at.asc()
    stmt = select(Majlis).where(
        Majlis.deleted_at.is_(None), Majlis.creator_id == current_user.id, cond
    )
    return await _paginate(db, stmt, order, page, page_size)


@router.get("/history", response_model=MajlisPageOut)
async def majlis_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MajlisPageOut:
    """Closed meetings — finished or cancelled — newest first.

    Same visibility scope as the calendar; only the time filter differs.
    """
    can_view_all, _ = await _scope(current_user, db)
    stmt = majlis_svc.visible_query(current_user, can_view_all).where(
        majlis_svc.finished_condition()
    )
    return await _paginate(db, stmt, Majlis.starts_at.desc(), page, page_size)


@router.get("/today-count", response_model=MajlisTodayCountOut)
async def today_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MajlisTodayCountOut:
    """Sidebar badge — today's meetings that have not finished yet."""
    return MajlisTodayCountOut(count=await majlis_svc.today_count(db, current_user))


@router.get("/{majlis_id}", response_model=MajlisOut)
async def get_majlis(
    majlis_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MajlisOut:
    can_view_all, can_manage_all = await _scope(current_user, db)
    majlis = await majlis_svc.load_visible(db, majlis_id, current_user, can_view_all)
    if majlis is None:
        raise HTTPException(status_code=404, detail="Majlis topilmadi")
    return majlis_svc.to_detail(
        majlis,
        can_manage_flag=majlis_svc.can_manage(majlis, current_user, can_manage_all),
    )


# ---------------------------------------------------------------------------
# Update / cancel / delete
# ---------------------------------------------------------------------------

async def _load_for_write(
    db: AsyncSession, majlis_id: uuid.UUID, current_user: User
) -> Majlis:
    can_view_all, can_manage_all = await _scope(current_user, db)
    majlis = await majlis_svc.load_visible(db, majlis_id, current_user, True)
    if majlis is None:
        raise HTTPException(status_code=404, detail="Majlis topilmadi")
    if not majlis_svc.can_manage(majlis, current_user, can_manage_all):
        raise HTTPException(
            status_code=403, detail="Bu majlisni o'zgartirishga ruxsat yo'q"
        )
    return majlis


@router.patch("/{majlis_id}", response_model=MajlisOut)
async def update_majlis(
    majlis_id: uuid.UUID,
    payload: MajlisUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.MAJLIS_CREATE)),
) -> MajlisOut:
    majlis = await _load_for_write(db, majlis_id, current_user)
    if majlis.status == MajlisStatus.CANCELLED:
        raise HTTPException(
            status_code=400, detail="Bekor qilingan majlisni tahrirlab bo'lmaydi"
        )

    old_starts_at = majlis.starts_at

    if payload.title is not None:
        majlis.title = payload.title
    if payload.description is not None:
        majlis.description = payload.description
    if payload.location is not None:
        majlis.location = payload.location
    if payload.duration_minutes is not None:
        majlis.duration_minutes = payload.duration_minutes

    new_starts_at = payload.starts_at_utc()
    if new_starts_at is not None:
        if new_starts_at <= majlis_svc.now_utc():
            raise HTTPException(
                status_code=400, detail="O'tgan vaqtga majlis belgilab bo'lmaydi"
            )
        majlis.starts_at = new_starts_at

    added_ids: list[uuid.UUID] = []
    if payload.participant_ids is not None:
        await _validate_participants(db, payload.participant_ids)
        await majlis_svc.assert_can_include(db, current_user, payload.participant_ids)

        existing = {p.user_id: p for p in (majlis.participants or [])}
        wanted = set(payload.participant_ids)

        for uid, row in existing.items():
            if uid not in wanted:
                await db.delete(row)
        for uid in payload.participant_ids:
            if uid not in existing:
                db.add(MajlisParticipant(majlis_id=majlis.id, user_id=uid))
                added_ids.append(uid)

    if payload.file_ids_to_remove:
        for f in list(majlis.files or []):
            if f.id in payload.file_ids_to_remove:
                await db.delete(f)

    await majlis_svc.rearm_reminder_if_needed(db, majlis, old_starts_at)
    await db.commit()
    await db.refresh(majlis)

    # A person added after creation gets the creation notice on being added.
    if added_ids:
        await majlis_svc.send_creation_notices(
            db, majlis, current_user.full_name, only_user_ids=added_ids
        )
        await db.commit()
        await db.refresh(majlis)

    await majlis_svc.notify_watchers(db, majlis, majlis_svc.WS_UPDATED)
    return majlis_svc.to_detail(majlis, can_manage_flag=True)


@router.post("/{majlis_id}/files", response_model=MajlisOut)
async def add_files(
    majlis_id: uuid.UUID,
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.MAJLIS_CREATE)),
) -> MajlisOut:
    majlis = await _load_for_write(db, majlis_id, current_user)
    existing = len(majlis.files or [])
    uploads = await _read_uploads(files)
    if existing + len(uploads) > MAX_FILES_PER_MAJLIS:
        raise HTTPException(
            status_code=400,
            detail=f"Ko'pi bilan {MAX_FILES_PER_MAJLIS} ta fayl biriktirish mumkin",
        )
    _store_uploads(db, majlis.id, uploads)
    await db.commit()
    await db.refresh(majlis)
    return majlis_svc.to_detail(majlis, can_manage_flag=True)


@router.post("/{majlis_id}/cancel", response_model=MajlisOut)
async def cancel_majlis(
    majlis_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.MAJLIS_CREATE)),
) -> MajlisOut:
    """Cancel without deleting — the row and its history stay, reminders stop."""
    majlis = await _load_for_write(db, majlis_id, current_user)
    if majlis.status != MajlisStatus.CANCELLED:
        majlis.status = MajlisStatus.CANCELLED
        majlis.cancelled_at = majlis_svc.now_utc()
        await db.commit()
        await db.refresh(majlis)
    await majlis_svc.notify_watchers(db, majlis, majlis_svc.WS_CANCELLED)
    return majlis_svc.to_detail(majlis, can_manage_flag=True)


@router.delete("/{majlis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_majlis(
    majlis_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.MAJLIS_MANAGE)),
):
    # Soft delete. `majlis:manage` only.
    # No `-> None` return annotation: FastAPI reads it as a response model and
    # a 204 must not have a body (same reason the departments delete omits it).
    majlis = (
        await db.execute(
            select(Majlis).where(Majlis.id == majlis_id, Majlis.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if majlis is None:
        raise HTTPException(status_code=404, detail="Majlis topilmadi")

    await majlis_svc.notify_watchers(db, majlis, majlis_svc.WS_CANCELLED)
    majlis.deleted_at = majlis_svc.now_utc()
    await db.commit()


# ---------------------------------------------------------------------------
# Attachments — permission-checked stream, never a presigned or public URL
# ---------------------------------------------------------------------------

@router.get("/{majlis_id}/files/{file_id}", response_class=None)
async def stream_majlis_file(
    majlis_id: uuid.UUID,
    file_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user_media),
):
    from fastapi.responses import StreamingResponse

    can_view_all, _ = await _scope(current_user, db)
    majlis = await majlis_svc.load_visible(db, majlis_id, current_user, can_view_all)
    if majlis is None:
        raise HTTPException(status_code=404, detail="Majlis topilmadi")

    row = (
        await db.execute(
            select(MajlisFile).where(
                MajlisFile.id == file_id, MajlisFile.majlis_id == majlis_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Fayl topilmadi")

    try:
        info = stat_object(row.storage_key)
        size = int(info.size or 0)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Fayl topilmadi")

    def _iter():
        resp = get_object_stream(row.storage_key)
        try:
            for chunk in resp.stream(64 * 1024):
                yield chunk
        finally:
            resp.close()
            resp.release_conn()

    filename = row.filename or "fayl"
    return StreamingResponse(
        _iter(),
        media_type=row.content_type or "application/octet-stream",
        headers={
            "Content-Length": str(size),
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, max-age=600",
        },
    )
