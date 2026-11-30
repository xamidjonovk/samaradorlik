"""Initiative domain — FastAPI router.

Prefix: /v1/initiative  Tag: initiative

Endpoints:
  POST   /                     create draft          gate: initiative:create
  GET    /                     list mine+shared       gate: initiative:view
  GET    /{id}                 detail                 visibility check
  PATCH  /{id}                 edit own draft         gate: initiative:create + owner
  DELETE /{id}                 soft-delete own draft  owner
  POST   /{id}/submit          draft→new              creator only
  POST   /{id}/decide          new→approved|rejected  dept-head / gate: initiative:approve
  POST   /{id}/share           share read-only        gate: initiative:share
  POST   /{id}/files           upload (per-MIME limit) gate: initiative:manage_files
  GET    /{id}/files/{fid}     presigned download     visibility check
  DELETE /{id}/files/{fid}     delete file            owner + draft
  GET    /kpi/{user_id}        KPI block              gate: initiative:view
"""
import re
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from redis import asyncio as aioredis
from sqlalchemy import or_, select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.auth.deps import get_current_user
from app.domains.initiative.models import (
    Initiative,
    InitiativeFile,
    InitiativeShare,
    InitiativeStatus,
    InitiativeStatusChange,
    INITIATIVE_FILE_LIMITS,
)
from app.domains.initiative.schemas import (
    InitiativeCreate,
    InitiativeDecide,
    InitiativeFileOut,
    InitiativeKPIOut,
    InitiativeListItem,
    InitiativeListResponse,
    InitiativeOut,
    InitiativeShareOut,
    InitiativeShareRequest,
    InitiativeStatusChangeOut,
    InitiativeUpdate,
)
from app.domains.initiative import service
from app.domains.permissions import service as perm_service
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.db.session import get_db
from app.shared.identity import find_active_rahbar_ids
from app.shared.storage import (
    delete_object,
    get_object_stream,
    put_object,
)

router = APIRouter(prefix="/initiative", tags=["initiative"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_redis() -> aioredis.Redis:
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


async def _require_perm(user: User, perm: str, db: AsyncSession) -> None:
    redis = _get_redis()
    try:
        if not await perm_service.has_permission(user, perm, db=db, redis=redis):
            raise HTTPException(status_code=403, detail=f"Permission denied: {perm}")
    finally:
        await redis.aclose()


# Allowed MIME types and their category for size-limit lookup
_MIME_CATEGORY = {
    "application/pdf": "pdf",
}
_MIME_PREFIX_CATEGORY = {
    "image/": "image",
    "video/": "video",
}


def _mime_category(content_type: str | None) -> str:
    """Return the INITIATIVE_FILE_LIMITS key for this MIME, or raise 415."""
    if content_type is None:
        raise HTTPException(status_code=415, detail="Content-Type header required")
    if content_type in _MIME_CATEGORY:
        return _MIME_CATEGORY[content_type]
    for prefix, cat in _MIME_PREFIX_CATEGORY.items():
        if content_type.startswith(prefix):
            return cat
    raise HTTPException(
        status_code=415,
        detail=(
            f"File type '{content_type}' is not allowed. "
            "Allowed: application/pdf, image/*, video/*"
        ),
    )


def _check_size_header(size: int | None, category: str, content_type: str) -> None:
    """Enforce per-MIME limits using the Content-Length reported by the client.

    When ``size`` is ``None`` (chunked transfer with no declared length) we
    skip the pre-check; MinIO will still receive the bytes and the DB row will
    record the true size after the upload.  For the common case the client
    always sends Content-Length so we catch oversized files before any data is
    piped to storage.
    """
    if size is None:
        return
    limit = INITIATIVE_FILE_LIMITS[category]
    if size > limit:
        mb = limit // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {mb} MB limit for {content_type}",
        )


async def _get_initiative_or_404(
    initiative_id: UUID,
    db: AsyncSession,
    *,
    include_deleted: bool = False,
) -> Initiative:
    q = (
        select(Initiative)
        .where(Initiative.id == initiative_id)
        .options(
            selectinload(Initiative.files),
            selectinload(Initiative.shares),
            selectinload(Initiative.status_changes),
        )
    )
    if not include_deleted:
        q = q.where(Initiative.deleted_at.is_(None))
    result = await db.execute(q)
    ini = result.scalar_one_or_none()
    if not ini:
        raise HTTPException(status_code=404, detail="Initiative not found")
    return ini


def _assert_owner(user: User, initiative: Initiative) -> None:
    if user.id != initiative.creator_user_id and user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="You are not the creator of this initiative")


def _assert_draft(initiative: Initiative) -> None:
    if initiative.status != InitiativeStatus.DRAFT:
        raise HTTPException(
            status_code=409,
            detail=f"Initiative must be in DRAFT status (current: {initiative.status.value})",
        )


def _to_list_item(ini: Initiative, *, is_shared: bool = False) -> InitiativeListItem:
    return InitiativeListItem(
        id=ini.id,
        title=ini.title,
        body_preview=(ini.body or "")[:200],
        status=ini.status,
        creator_user_id=ini.creator_user_id,
        department_id=ini.department_id,
        file_count=len(ini.files or []),
        created_at=ini.created_at,
        updated_at=ini.updated_at,
        is_shared=is_shared,
    )


def _to_out(ini: Initiative) -> InitiativeOut:
    return InitiativeOut.model_validate(ini)


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

@router.post("/", response_model=InitiativeOut, status_code=status.HTTP_201_CREATED)
async def create_initiative(
    body: InitiativeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeOut:
    # RAHBAR is an approve-only role — creation is explicitly blocked
    if current_user.role == Role.RAHBAR:
        raise HTTPException(
            status_code=403,
            detail="Rahbar may not create initiatives; approval-only role",
        )
    await _require_perm(current_user, "initiative:create", db)
    now = datetime.now(timezone.utc)
    ini = Initiative(
        id=uuid.uuid4(),
        title=body.title,
        body=body.body,
        status=InitiativeStatus.DRAFT,
        creator_user_id=current_user.id,
        department_id=current_user.department_id,
        created_at=now,
        updated_at=now,
    )
    db.add(ini)

    # Record initial status in timeline
    change = InitiativeStatusChange(
        id=uuid.uuid4(),
        initiative_id=ini.id,
        from_status=None,
        to_status=InitiativeStatus.DRAFT,
        actor_user_id=current_user.id,
        reason="Initiative created",
        created_at=now,
    )
    db.add(change)

    await db.commit()
    return _to_out(await _get_initiative_or_404(ini.id, db))


@router.get("/", response_model=InitiativeListResponse)
async def list_initiatives(
    status_filter: Optional[InitiativeStatus] = Query(None, alias="status"),
    scope: str = Query("all", pattern="^(all|mine|shared)$"),
    q: Optional[str] = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeListResponse:
    await _require_perm(current_user, "initiative:view", db)

    # "Shared with me" = InitiativeShare row where target_user_id == me OR
    # target_department_id == my dept.
    shared_sub = (
        select(InitiativeShare.initiative_id)
        .where(
            or_(
                InitiativeShare.target_user_id == current_user.id,
                InitiativeShare.target_department_id == current_user.department_id,
            )
        )
    )

    # Visibility predicate the user is allowed to see at all.
    if current_user.role == Role.SUPER_ADMIN:
        visible = None  # everything
    elif current_user.role == Role.BOLIM_BOSHLIGHI:
        visible = or_(
            Initiative.creator_user_id == current_user.id,
            Initiative.id.in_(shared_sub),
            Initiative.department_id == current_user.department_id,
        )
    else:
        visible = or_(
            Initiative.creator_user_id == current_user.id,
            Initiative.id.in_(shared_sub),
        )

    base_where = [Initiative.deleted_at.is_(None)]
    if visible is not None:
        base_where.append(visible)

    # Scope narrows the visible set into the requested tab. Server-side so
    # pagination counts match what the tab actually renders.
    #   mine   → authored by me
    #   shared → surfaced via a share / dept, but NOT authored by me
    #   all    → both (visibility predicate above)
    if scope == "mine":
        base_where.append(Initiative.creator_user_id == current_user.id)
    elif scope == "shared":
        base_where.append(Initiative.creator_user_id != current_user.id)

    if status_filter is not None:
        base_where.append(Initiative.status == status_filter)

    if q:
        pattern = f"%{q.strip()}%"
        base_where.append(
            or_(Initiative.title.ilike(pattern), Initiative.body.ilike(pattern))
        )

    count_stmt = select(func.count()).select_from(Initiative).where(*base_where)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(Initiative)
        .where(*base_where)
        .options(
            selectinload(Initiative.files),
            selectinload(Initiative.shares),
        )
        .order_by(Initiative.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    initiatives = result.scalars().all()

    return InitiativeListResponse(
        items=[
            _to_list_item(i, is_shared=i.creator_user_id != current_user.id)
            for i in initiatives
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/kpi/{user_id}", response_model=InitiativeKPIOut)
async def get_kpi(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeKPIOut:
    await _require_perm(current_user, "initiative:view", db)
    data = await service.user_kpi(user_id, db)
    return InitiativeKPIOut(**data)


@router.get("/{initiative_id}", response_model=InitiativeOut)
async def get_initiative(
    initiative_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeOut:
    ini = await _get_initiative_or_404(initiative_id, db)
    if not await service.can_view(current_user, ini, db):
        raise HTTPException(status_code=403, detail="Access denied")
    return _to_out(ini)


@router.patch("/{initiative_id}", response_model=InitiativeOut)
async def update_initiative(
    initiative_id: UUID,
    body: InitiativeUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeOut:
    ini = await _get_initiative_or_404(initiative_id, db)
    _assert_owner(current_user, ini)
    _assert_draft(ini)
    await _require_perm(current_user, "initiative:create", db)
    if body.title is not None:
        ini.title = body.title
    if body.body is not None:
        ini.body = body.body
    ini.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return _to_out(await _get_initiative_or_404(initiative_id, db))


@router.delete("/{initiative_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_initiative(
    initiative_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    ini = await _get_initiative_or_404(initiative_id, db)
    _assert_owner(current_user, ini)
    _assert_draft(ini)
    now = datetime.now(timezone.utc)
    ini.deleted_at = now
    ini.updated_at = now
    await db.commit()


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------

@router.post("/{initiative_id}/submit", response_model=InitiativeStatusChangeOut)
async def submit_initiative(
    initiative_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeStatusChangeOut:
    """draft → new. Creator only."""
    ini = await _get_initiative_or_404(initiative_id, db)
    allowed, reason = service.validate_transition(
        ini.status,
        InitiativeStatus.NEW,
        user=current_user,
        initiative=ini,
    )
    if not allowed:
        raise HTTPException(status_code=409, detail=reason)
    change = await service.record_status_change(db, ini, InitiativeStatus.NEW, current_user)
    await db.commit()
    await db.refresh(change)
    return InitiativeStatusChangeOut.model_validate(change)


@router.post("/{initiative_id}/decide", response_model=InitiativeStatusChangeOut)
async def decide_initiative(
    initiative_id: UUID,
    body: InitiativeDecide,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeStatusChangeOut:
    """new → approved | rejected. Dept-head or initiative:approve perm or super_admin."""
    ini = await _get_initiative_or_404(initiative_id, db)

    if body.decision not in (InitiativeStatus.APPROVED, InitiativeStatus.REJECTED):
        raise HTTPException(
            status_code=422,
            detail="decision must be 'approved' or 'rejected'",
        )

    # Check actor: org-tree resolved approver, approve perm, or super_admin
    is_super = current_user.role == Role.SUPER_ADMIN
    has_perm = await service._has_approve_perm(current_user, db)

    is_resolved_approver = False
    if not is_super and not has_perm:
        approver_id, is_rahbar_fallback = await service.resolve_approver_dept(db, ini)
        if is_rahbar_fallback:
            # Any active RAHBAR may approve when root has no head
            rahbar_ids = await find_active_rahbar_ids(db)
            is_resolved_approver = current_user.id in rahbar_ids
        elif approver_id is not None:
            is_resolved_approver = current_user.id == approver_id

    if not (is_super or is_resolved_approver or has_perm):
        raise HTTPException(
            status_code=403,
            detail="Only the resolved approver (org-tree), an approver, or super_admin may decide",
        )

    allowed, reason = service.validate_transition(
        ini.status,
        body.decision,
        user=current_user,
        initiative=ini,
    )
    if not allowed:
        raise HTTPException(status_code=409, detail=reason)

    change = await service.record_status_change(db, ini, body.decision, current_user, body.reason)
    await db.commit()
    await db.refresh(change)
    return InitiativeStatusChangeOut.model_validate(change)


# ---------------------------------------------------------------------------
# Share
# ---------------------------------------------------------------------------

@router.post("/{initiative_id}/share", response_model=list[InitiativeShareOut], status_code=status.HTTP_201_CREATED)
async def share_initiative(
    initiative_id: UUID,
    body: InitiativeShareRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InitiativeShareOut]:
    """Share an approved initiative read-only with departments / users."""
    await _require_perm(current_user, "initiative:share", db)
    ini = await _get_initiative_or_404(initiative_id, db)

    if ini.status != InitiativeStatus.APPROVED:
        raise HTTPException(
            status_code=409,
            detail="Can only share approved initiatives",
        )

    now = datetime.now(timezone.utc)
    created: list[InitiativeShare] = []

    for dept_id in body.department_ids:
        share = InitiativeShare(
            id=uuid.uuid4(),
            initiative_id=initiative_id,
            target_department_id=dept_id,
            target_user_id=None,
            shared_by=current_user.id,
            shared_at=now,
        )
        db.add(share)
        created.append(share)

    for uid in body.user_ids:
        share = InitiativeShare(
            id=uuid.uuid4(),
            initiative_id=initiative_id,
            target_department_id=None,
            target_user_id=uid,
            shared_by=current_user.id,
            shared_at=now,
        )
        db.add(share)
        created.append(share)

    await db.commit()
    for s in created:
        await db.refresh(s)
    return [InitiativeShareOut.model_validate(s) for s in created]


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

@router.post(
    "/{initiative_id}/files",
    response_model=InitiativeFileOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    initiative_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InitiativeFileOut:
    ini = await _get_initiative_or_404(initiative_id, db)
    await _require_perm(current_user, "initiative:manage_files", db)

    # Per-MIME validation — use declared size from multipart headers; no full
    # read into memory.
    category = _mime_category(file.content_type)
    _check_size_header(file.size, category, file.content_type or "unknown")

    file_id = uuid.uuid4()
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename or "file")
    minio_key = f"initiatives/{initiative_id}/{file_id}-{safe_name}"

    # Stream SpooledTemporaryFile directly into MinIO — no full read into RAM.
    # UploadFile.size is set by Starlette from the multipart Content-Length
    # header; pass it as length so minio-py uses a single PUT (no multipart).
    # When size is None (unknown length) we pass -1 and let minio-py do
    # chunked multipart with 10 MiB parts.
    put_object(
        key=minio_key,
        data=file.file,
        content_type=file.content_type or "application/octet-stream",
        length=file.size,
    )

    # Record the authoritative size: prefer the declared value already
    # validated above; fall back to 0 if the client omitted Content-Length
    # (very rare in practice for multipart uploads).
    stored_size = file.size if file.size is not None else 0

    ini_file = InitiativeFile(
        id=file_id,
        initiative_id=initiative_id,
        filename=file.filename or "file",
        minio_key=minio_key,
        size_bytes=stored_size,
        content_type=file.content_type or "application/octet-stream",
        uploaded_by=current_user.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(ini_file)
    await db.commit()
    await db.refresh(ini_file)
    return InitiativeFileOut.model_validate(ini_file)


@router.get("/{initiative_id}/files/{file_id}")
async def download_file(
    initiative_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream file through API (minio:9000 is internal-only).
    Visibility check: creator, dept-head, or shared recipient.
    """
    ini = await _get_initiative_or_404(initiative_id, db)
    if not await service.can_view(current_user, ini, db):
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(
        select(InitiativeFile).where(
            InitiativeFile.id == file_id,
            InitiativeFile.initiative_id == initiative_id,
        )
    )
    ini_file = result.scalar_one_or_none()
    if not ini_file:
        raise HTTPException(status_code=404, detail="File not found")

    try:
        upstream = get_object_stream(ini_file.minio_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="File missing in storage") from exc

    def _iter_and_release():
        try:
            for chunk in upstream.stream(64 * 1024):
                yield chunk
        finally:
            upstream.close()
            upstream.release_conn()

    quoted = quote(ini_file.filename, safe="")
    headers = {
        "Content-Disposition": f"inline; filename*=UTF-8''{quoted}",
    }
    if ini_file.size_bytes:
        headers["Content-Length"] = str(ini_file.size_bytes)
    return StreamingResponse(
        _iter_and_release(),
        media_type=ini_file.content_type or "application/octet-stream",
        headers=headers,
    )


@router.delete("/{initiative_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    initiative_id: UUID,
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    ini = await _get_initiative_or_404(initiative_id, db)
    _assert_owner(current_user, ini)
    _assert_draft(ini)

    result = await db.execute(
        select(InitiativeFile).where(
            InitiativeFile.id == file_id,
            InitiativeFile.initiative_id == initiative_id,
        )
    )
    ini_file = result.scalar_one_or_none()
    if not ini_file:
        raise HTTPException(status_code=404, detail="File not found")

    delete_object(key=ini_file.minio_key)
    await db.delete(ini_file)
    await db.commit()
