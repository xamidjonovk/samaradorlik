"""Startups domain — FastAPI router.

Prefix: /v1/startups  Tag: startups

Startups are a flat global list — no department scoping, no user FK columns.
Auth (get_current_user) is still required on write endpoints for RBAC.

Permission rules:
  write: super_admin / rahbar / bolim_boshlighi
  read:  any authenticated user

Endpoints:
  POST   /                  create
  GET    /                  list (paginated, filterable by status/q)
  GET    /{id}              detail
  PATCH  /{id}              update title/idea
  DELETE /{id}              soft delete

  POST   /{id}/status       advance status (state machine)
  GET    /{id}/status       timeline (status_changes ordered asc)

  POST   /{id}/links        add link
  DELETE /{id}/links/{lid}  remove link

  POST   /{id}/files        upload file (multipart, MIME whitelist)
  GET    /{id}/files/{fid}  presigned download URL
  DELETE /{id}/files/{fid}  delete file from MinIO + DB

  POST   /{id}/members      add member (free-text name)
  PATCH  /{id}/members/{mid} update member role/bio
  DELETE /{id}/members/{mid} remove member
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from redis import asyncio as aioredis
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.auth.deps import get_current_user
from app.domains.permissions import service as perm_service
from app.domains.startups.models import (
    Startup,
    StartupFile,
    StartupLink,
    StartupMember,
    StartupStatus,
    StartupStatusChange,
)
from app.domains.startups.schemas import (
    MemberNamePreview,
    StartupCreate,
    StartupFileOut,
    StartupLinkCreate,
    StartupLinkOut,
    StartupListItem,
    StartupListResponse,
    StartupMemberCreate,
    StartupMemberOut,
    StartupMemberUpdate,
    StartupOut,
    StartupStatusChangeOut,
    StartupStatusUpdate,
    StartupUpdate,
)
from app.domains.startups import service
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.db.session import get_db
from app.shared.storage import (
    MAX_UPLOAD_BYTES,
    delete_object,
    get_object_stream,
    put_object,
)

router = APIRouter(prefix="/startups", tags=["startups"])


def _get_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


async def _require_perm(user: User, perm: str, db: AsyncSession) -> None:
    redis = _get_redis()
    try:
        if not await perm_service.has_permission(user, perm, db=db, redis=redis):
            raise HTTPException(status_code=403, detail=f"Permission denied: {perm}")
    finally:
        await redis.aclose()

# MIME types allowed for startup file uploads
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
ALLOWED_MIME_PREFIX = "image/"


def _check_mime(content_type: str | None) -> None:
    if content_type is None:
        raise HTTPException(status_code=415, detail="Content-Type header required")
    if content_type in ALLOWED_MIME_TYPES:
        return
    if content_type.startswith(ALLOWED_MIME_PREFIX):
        return
    raise HTTPException(
        status_code=415,
        detail=f"File type '{content_type}' not allowed. Allowed: pdf, doc/docx, ppt/pptx, image/*",
    )


# ---------------------------------------------------------------------------
# Load startup with all relationships
# ---------------------------------------------------------------------------

async def _get_startup_or_404(
    startup_id: UUID,
    db: AsyncSession,
    *,
    include_deleted: bool = False,
) -> Startup:
    q = (
        select(Startup)
        .where(Startup.id == startup_id)
        .options(
            selectinload(Startup.links),
            selectinload(Startup.files),
            selectinload(Startup.members),
            selectinload(Startup.status_changes),
        )
    )
    if not include_deleted:
        q = q.where(Startup.deleted_at.is_(None))
    result = await db.execute(q)
    startup = result.scalar_one_or_none()
    if not startup:
        raise HTTPException(status_code=404, detail="Startup not found")
    return startup


def _district_name(startup: Startup) -> str | None:
    if startup.district is not None:
        return startup.district.name_uz
    return None


def _to_out(startup: Startup) -> StartupOut:
    out = StartupOut.model_validate(startup)
    out.district_name = _district_name(startup)
    return out


def _to_list_item(startup: Startup) -> StartupListItem:
    members = startup.members or []
    member_previews = [
        MemberNamePreview(name=m.name, role_label=m.role_label)
        for m in members[:4]
    ]
    return StartupListItem(
        id=startup.id,
        title=startup.title,
        idea_preview=(startup.idea or "")[:200],
        status=startup.status,
        created_at=startup.created_at,
        updated_at=startup.updated_at,
        link_count=len(startup.links or []),
        file_count=len(startup.files or []),
        member_count=len(members),
        member_previews=member_previews,
        district_id=startup.district_id,
        district_name=_district_name(startup),
    )


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.post("/", response_model=StartupOut, status_code=status.HTTP_201_CREATED)
async def create_startup(
    body: StartupCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupOut:
    await _require_perm(current_user, "startup:create", db)
    startup = Startup(
        id=uuid.uuid4(),
        title=body.title,
        idea=body.idea,
        status=body.status,
        district_id=body.district_id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(startup)

    # Inline links
    for link_spec in body.initial_links:
        link = StartupLink(
            id=uuid.uuid4(),
            startup_id=startup.id,
            url=str(link_spec.url),
            label=link_spec.label,
            created_at=datetime.now(timezone.utc),
        )
        db.add(link)

    await db.flush()  # populate startup.id before member upsert

    await service.upsert_members(db, startup, body.initial_members)

    # Record initial status in timeline
    initial_change = StartupStatusChange(
        id=uuid.uuid4(),
        startup_id=startup.id,
        from_status=None,
        to_status=body.status,
        note="Startup created",
        created_at=datetime.now(timezone.utc),
    )
    db.add(initial_change)

    await db.commit()
    await db.refresh(startup)
    return _to_out(await _get_startup_or_404(startup.id, db))


@router.get("/", response_model=StartupListResponse)
async def list_startups(
    status_filter: Optional[StartupStatus] = Query(None, alias="status"),
    q: Optional[str] = Query(None, description="ILIKE search on title and idea"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupListResponse:
    base_where = [Startup.deleted_at.is_(None)]
    if status_filter is not None:
        base_where.append(Startup.status == status_filter)
    if q:
        pattern = f"%{q}%"
        base_where.append(
            or_(
                Startup.title.ilike(pattern),
                Startup.idea.ilike(pattern),
            )
        )

    count_stmt = select(func.count()).select_from(Startup).where(*base_where)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(Startup)
        .where(*base_where)
        .options(
            selectinload(Startup.links),
            selectinload(Startup.files),
            selectinload(Startup.members),
        )
        .order_by(Startup.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    startups = result.scalars().all()
    return StartupListResponse(
        items=[_to_list_item(s) for s in startups],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{startup_id}", response_model=StartupOut)
async def get_startup(
    startup_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupOut:
    startup = await _get_startup_or_404(startup_id, db)
    return _to_out(startup)


@router.patch("/{startup_id}", response_model=StartupOut)
async def update_startup(
    startup_id: UUID,
    body: StartupUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupOut:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:update", db)
    if body.title is not None:
        startup.title = body.title
    if body.idea is not None:
        startup.idea = body.idea
    if body.district_id is not None:
        startup.district_id = body.district_id
    startup.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(startup)
    return _to_out(await _get_startup_or_404(startup_id, db))


@router.delete("/{startup_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_startup(
    startup_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:delete", db)
    startup.deleted_at = datetime.now(timezone.utc)
    startup.updated_at = datetime.now(timezone.utc)
    await db.commit()


# ---------------------------------------------------------------------------
# Status transition
# ---------------------------------------------------------------------------

@router.post("/{startup_id}/status", response_model=StartupStatusChangeOut)
async def advance_status(
    startup_id: UUID,
    body: StartupStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupStatusChangeOut:
    from app.shared.core.rbac import Role
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:transition", db)
    is_super_admin = current_user.role == Role.SUPER_ADMIN
    if not service.validate_transition(startup.status, body.to_status, is_super_admin):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot transition from {startup.status.value} to {body.to_status.value}",
        )
    change = await service.record_status_change(db, startup, body.to_status, current_user, body.note)
    await db.commit()
    await db.refresh(change)
    return StartupStatusChangeOut.model_validate(change)


@router.get("/{startup_id}/status", response_model=list[StartupStatusChangeOut])
async def get_status_timeline(
    startup_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[StartupStatusChangeOut]:
    await _get_startup_or_404(startup_id, db)  # ensure exists and not deleted
    result = await db.execute(
        select(StartupStatusChange)
        .where(StartupStatusChange.startup_id == startup_id)
        .order_by(StartupStatusChange.created_at.asc())
    )
    return [StartupStatusChangeOut.model_validate(c) for c in result.scalars().all()]


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

@router.post("/{startup_id}/links", response_model=StartupLinkOut, status_code=status.HTTP_201_CREATED)
async def add_link(
    startup_id: UUID,
    body: StartupLinkCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupLinkOut:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:update", db)
    link = StartupLink(
        id=uuid.uuid4(),
        startup_id=startup_id,
        url=str(body.url),
        label=body.label,
        created_at=datetime.now(timezone.utc),
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return StartupLinkOut.model_validate(link)


@router.delete("/{startup_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_link(
    startup_id: UUID,
    link_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:update", db)
    result = await db.execute(
        select(StartupLink).where(
            StartupLink.id == link_id, StartupLink.startup_id == startup_id
        )
    )
    link = result.scalar_one_or_none()
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    await db.delete(link)
    await db.commit()


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

@router.post("/{startup_id}/files", response_model=StartupFileOut, status_code=status.HTTP_201_CREATED)
async def upload_file(
    startup_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupFileOut:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:manage_files", db)
    _check_mime(file.content_type)
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit",
        )
    file_id = uuid.uuid4()
    minio_key = f"startups/{startup_id}/{file_id}/{file.filename}"
    put_object(
        key=minio_key,
        data=data,
        content_type=file.content_type or "application/octet-stream",
    )
    startup_file = StartupFile(
        id=file_id,
        startup_id=startup_id,
        minio_key=minio_key,
        filename=file.filename or "file",
        size_bytes=len(data),
        content_type=file.content_type or "application/octet-stream",
        created_at=datetime.now(timezone.utc),
    )
    db.add(startup_file)
    await db.commit()
    await db.refresh(startup_file)
    return StartupFileOut.model_validate(startup_file)


@router.get("/{startup_id}/files/{file_id}")
async def download_file(
    startup_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
    db: AsyncSession = Depends(get_db),
):
    """Stream the file through the API. Internal `minio:9000` is unreachable
    from browsers/mobile, and routing via the API keeps the download behind
    the Bearer-token auth.
    """
    await _get_startup_or_404(startup_id, db)
    result = await db.execute(
        select(StartupFile).where(
            StartupFile.id == file_id, StartupFile.startup_id == startup_id
        )
    )
    sf = result.scalar_one_or_none()
    if not sf:
        raise HTTPException(status_code=404, detail="File not found")

    try:
        upstream = get_object_stream(sf.minio_key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="File missing in storage") from exc

    def _iter_and_release():
        try:
            for chunk in upstream.stream(64 * 1024):
                yield chunk
        finally:
            upstream.close()
            upstream.release_conn()

    quoted = quote(sf.filename, safe="")
    headers = {
        "Content-Disposition": f"inline; filename*=UTF-8''{quoted}",
    }
    if sf.size_bytes:
        headers["Content-Length"] = str(sf.size_bytes)
    return StreamingResponse(
        _iter_and_release(),
        media_type=sf.content_type or "application/octet-stream",
        headers=headers,
    )


@router.delete("/{startup_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    startup_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:manage_files", db)
    result = await db.execute(
        select(StartupFile).where(
            StartupFile.id == file_id, StartupFile.startup_id == startup_id
        )
    )
    sf = result.scalar_one_or_none()
    if not sf:
        raise HTTPException(status_code=404, detail="File not found")
    delete_object(key=sf.minio_key)
    await db.delete(sf)
    await db.commit()


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.post("/{startup_id}/members", response_model=StartupMemberOut, status_code=status.HTTP_201_CREATED)
async def add_member(
    startup_id: UUID,
    body: StartupMemberCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupMemberOut:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:manage_members", db)
    added = await service.upsert_members(db, startup, [body])
    await db.commit()
    if not added:
        raise HTTPException(status_code=500, detail="Member could not be added")
    await db.refresh(added[0])
    return StartupMemberOut.model_validate(added[0])


@router.patch("/{startup_id}/members/{member_id}", response_model=StartupMemberOut)
async def update_member(
    startup_id: UUID,
    member_id: UUID,
    body: StartupMemberUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StartupMemberOut:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:manage_members", db)
    result = await db.execute(
        select(StartupMember).where(
            StartupMember.id == member_id, StartupMember.startup_id == startup_id
        )
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if body.role_label is not None:
        member.role_label = body.role_label
    if body.bio is not None:
        member.bio = body.bio
    await db.commit()
    await db.refresh(member)
    return StartupMemberOut.model_validate(member)


@router.delete("/{startup_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    startup_id: UUID,
    member_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    startup = await _get_startup_or_404(startup_id, db)
    await _require_perm(current_user, "startup:manage_members", db)
    result = await db.execute(
        select(StartupMember).where(
            StartupMember.id == member_id, StartupMember.startup_id == startup_id
        )
    )
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    await db.delete(member)
    await db.commit()
