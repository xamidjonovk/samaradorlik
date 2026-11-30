# -*- coding: utf-8 -*-
"""/v1/assistant/* — hokim submissions, AI drafts, routing, history.

Permissions map onto the roles that already exist (no new permission system):

* submitting            → `virtual_office:manage`  (the same right that lets a
                          user hand work to the AI agent today)
* reviewing / routing   → `candidate:read` / `candidate:approve`
                          (REVIEWER already carries these plus `task:create`)

Nothing here modifies an existing endpoint, table or prompt.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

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

from app.domains.assistant import events as assistant_events
from app.domains.assistant import service as assistant_svc
from app.domains.assistant.models import (
    AssistantDraft,
    AssistantDraftEvent,
    AssistantDraftTask,
    AssistantSubmission,
    AssistantSubmissionFile,
    DraftState,
    DraftTaskState,
    SubmissionModality,
    SubmissionStatus,
)
from app.domains.assistant.schemas import (
    DayCountOut,
    DraftEventOut,
    DraftFailIn,
    DraftGroupListOut,
    DraftGroupOut,
    DraftListOut,
    DraftOut,
    DraftRouteAllIn,
    DraftRouteAllResult,
    DraftRouteIn,
    DraftTaskCreate,
    DraftTaskOut,
    DraftTaskRouteIn,
    DraftTaskUpdate,
    DraftUpdate,
    PendingCountOut,
    SubmissionListOut,
    SubmissionOut,
)
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import (
    get_current_user,
    get_current_user_media,
    require_permission,
)
from app.domains.users.models import User
from app.shared.core.rbac import Permission, Role
from app.shared.db.session import get_db
from app.shared.storage import (
    MAX_UPLOAD_BYTES,
    get_object_stream,
    presigned_get_url,  # noqa: F401 — kept exported for server-side callers
    put_object,
    stat_object,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])

def _any_permission(*permissions: Permission):
    """Allow the request when the caller holds ANY of `permissions`.

    `auth.deps.require_permission` checks exactly one key, and the assistant
    needs "either of". Written here rather than in the shared auth module so
    nothing outside this domain changes behaviour.

    Resolution goes through the same `perm_service.has_permission` the rest of
    the app uses, so role permissions, per-user grants and per-user denials all
    still apply — and SUPER_ADMIN keeps its escape hatch.
    """
    from app.domains.permissions import service as perm_service
    from app.shared.core.config import settings as _settings

    async def _check(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        import redis.asyncio as aioredis

        redis = aioredis.from_url(_settings.REDIS_URL, decode_responses=True)
        for permission in permissions:
            if await perm_service.has_permission(
                current_user, permission, db=db, redis=redis
            ):
                return current_user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu bo'lim uchun ruxsatingiz yo'q",
        )

    return _check


_SUBMIT = require_permission(Permission.VIRTUAL_OFFICE_MANAGE)

# Who may work the assistant queue.
#
# `candidate:read` / `candidate:approve` alone left out the department heads:
# they can create tasks, which is exactly the job this screen does — turn a
# hokim's recording into assigned tasks — yet the tabs were invisible to them
# and the endpoints answered 403. `task:create` is therefore accepted as well.
#
# NOTE this widens who can read a submission: anyone able to create tasks can
# now open every hokim submission in the queue, including its audio and
# attachments. That is the requested behaviour, and it matches what the screen
# is for, but it is a real broadening — the drafts list is not scoped per user.
_REVIEW = _any_permission(Permission.CANDIDATE_READ, Permission.TASK_CREATE)
_ROUTE = _any_permission(Permission.CANDIDATE_APPROVE, Permission.TASK_CREATE)

# Attachment limits — enforced server-side, never trusted from the browser.
MAX_FILES_PER_SUBMISSION = 10
MAX_AUDIO_BYTES = 25 * 1024 * 1024
# The edge proxy accepts 30M on the generic /api/ route, so the whole
# multipart body has to stay under that or nginx rejects it before FastAPI
# ever sees it. Kept below the limit rather than widening the proxy config.
MAX_TOTAL_BYTES = 28 * 1024 * 1024
_AUDIO_PREFIX = "audio/"

# Media is served THROUGH the API, never as a presigned MinIO link.
#
# `presigned_get_url` signs the URL against `settings.MINIO_ENDPOINT`, which is
# the Docker-internal host `minio:9000`. A browser cannot resolve that name, so
# every audio player rendered a dead source and showed `0:00 / 0:00` even
# though the object was stored intact. Rewriting the host at the proxy is not
# an option either — the AWS V4 signature covers the Host header.
#
# Streaming through FastAPI is also what every other domain here already does
# (`audio`, `tasks`, `initiative`, `startups`), so this is the house pattern
# rather than a new one. `presigned_get_url` itself is left untouched for the
# callers that run server-side.
_MEDIA_BASE = "/api/v1/assistant"


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------
async def _user_names(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return {r[0]: r[1] for r in rows.all()}


async def _submission_out(
    db: AsyncSession,
    sub: AssistantSubmission,
    *,
    with_links: bool,
    draft_id: uuid.UUID | None = None,
) -> SubmissionOut:
    files = (
        await db.execute(
            select(AssistantSubmissionFile)
            .where(AssistantSubmissionFile.submission_id == sub.id)
            .order_by(AssistantSubmissionFile.created_at)
        )
    ).scalars().all()

    names = await _user_names(db, {sub.creator_id})
    out = SubmissionOut.model_validate(sub)
    out.creator_name = names.get(sub.creator_id)
    out.draft_id = draft_id
    out.files = []
    for f in files:
        item = _file_out(sub.id, f, with_links)
        out.files.append(item)
    if with_links and sub.audio_key:
        out.audio_url = f"{_MEDIA_BASE}/submissions/{sub.id}/audio"
    return out


def _file_out(submission_id: uuid.UUID, f: AssistantSubmissionFile, with_links: bool):
    from app.domains.assistant.schemas import SubmissionFileOut

    item = SubmissionFileOut.model_validate(f)
    if with_links:
        item.url = f"{_MEDIA_BASE}/submissions/{submission_id}/files/{f.id}"
    return item


async def _draft_out(
    db: AsyncSession, draft: AssistantDraft, *, with_submission: bool
) -> DraftOut:
    out = DraftOut.model_validate(draft)
    ids = [uuid.UUID(str(i)) for i in (draft.suggested_assignee_ids or []) if i]
    out.suggested_assignee_ids = ids
    names = await _user_names(db, set(ids))
    out.suggested_assignees = [
        {"id": i, "full_name": names[i]} for i in ids if i in names
    ]
    if with_submission:
        sub = (
            await db.execute(
                select(AssistantSubmission).where(
                    AssistantSubmission.id == draft.submission_id
                )
            )
        ).scalar_one_or_none()
        if sub is not None:
            out.submission = await _submission_out(
                db, sub, with_links=True, draft_id=draft.id
            )
    return out


def _check_version(draft: AssistantDraft, version: int) -> None:
    """Optimistic lock — a stale editor gets 409, never a silent overwrite."""
    if draft.version != version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Boshqa xodim ushbu qoralamani o'zgartirgan. Sahifani yangilang.",
        )


# ---------------------------------------------------------------------------
# Submit (hokim)
# ---------------------------------------------------------------------------
@router.post(
    "/submissions", response_model=DraftOut, status_code=status.HTTP_201_CREATED
)
async def create_submission(
    text: Optional[str] = Form(None),
    transcript: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    files: List[UploadFile] = File(default_factory=list),
    source_id: Optional[uuid.UUID] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_SUBMIT),
):
    """Store the original first, then analyse it.

    Voice, typed text and attachments may arrive together — one submission,
    three ways to fill it. The row and its files are committed BEFORE the AI
    runs so nothing can be lost by a failed analysis.
    """
    text_value = (text or "").strip() or None
    transcript_value = (transcript or "").strip() or None

    if source_id is not None:
        from app.domains.task_sources import service as source_svc
        if await source_svc.get_source(db, source_id) is None:
            raise HTTPException(status_code=400, detail="Noma'lum topshiriq manbasi")

    audio_bytes: bytes | None = None
    audio_mime: str | None = None
    if audio is not None:
        audio_bytes = await audio.read()
        audio_mime = audio.content_type or "audio/webm"
        if not audio_bytes:
            audio_bytes = None
        elif not audio_mime.startswith(_AUDIO_PREFIX):
            raise HTTPException(status_code=415, detail="Ovoz fayli formati noto'g'ri")
        elif len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Ovoz yozuvi hajmi juda katta")

    uploads: list[tuple[UploadFile, bytes]] = []
    if files:
        if len(files) > MAX_FILES_PER_SUBMISSION:
            raise HTTPException(
                status_code=400,
                detail=f"Ko'pi bilan {MAX_FILES_PER_SUBMISSION} ta fayl biriktirish mumkin",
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

    if not (text_value or transcript_value or audio_bytes or uploads):
        raise HTTPException(status_code=400, detail="Yuborish uchun mazmun yo'q")

    total = (len(audio_bytes) if audio_bytes else 0) + sum(len(d) for _, d in uploads)
    if total > MAX_TOTAL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Yuborish hajmi {MAX_TOTAL_BYTES // (1024 * 1024)} MB dan oshmasligi kerak",
        )

    modality = _modality(text_value, transcript_value or audio_bytes, uploads)

    sub = AssistantSubmission(
        creator_id=current_user.id,
        source_id=source_id,
        modality=modality,
        text_input=text_value,
        transcript=transcript_value,
        audio_mime=audio_mime if audio_bytes else None,
        audio_bytes=len(audio_bytes) if audio_bytes else None,
        status=SubmissionStatus.NEW.value,
    )
    db.add(sub)
    await db.flush()

    if audio_bytes:
        key = f"assistant/{sub.id}/audio.webm"
        put_object(key, audio_bytes, content_type=audio_mime or "audio/webm")
        sub.audio_key = key

    for f, data in uploads:
        key = f"assistant/{sub.id}/files/{uuid.uuid4()}-{f.filename or 'fayl'}"
        put_object(key, data, content_type=f.content_type or "application/octet-stream")
        db.add(
            AssistantSubmissionFile(
                submission_id=sub.id,
                storage_key=key,
                filename=f.filename or "fayl",
                content_type=f.content_type or "application/octet-stream",
                size_bytes=len(data),
            )
        )

    draft = AssistantDraft(submission_id=sub.id, state=DraftState.NEW.value, version=1)
    db.add(draft)
    await db.flush()
    assistant_svc.record_event(
        db, draft, to_state=DraftState.NEW.value, actor_id=current_user.id,
        note="Yuborildi",
    )
    sub.status = SubmissionStatus.ANALYZING.value
    draft.state = DraftState.ANALYZING.value
    assistant_svc.record_event(
        db,
        draft,
        to_state=DraftState.ANALYZING.value,
        from_state=DraftState.NEW.value,
        actor_id=None,
        note="Background tahlil navbatiga qo'yildi",
    )
    db.add(
        AuditLog(
            entity_type="assistant_submission",
            entity_id=str(sub.id),
            action="created",
            new_data={"modality": modality, "files": len(uploads)},
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    # History exists on disk from here on — analysis can fail freely.
    await db.commit()

    # STT + PDF extraction + AI endi request ichida emas. Audio/fayllar va
    # qoralama yuqorida commit bo'ldi; UI 201 ni darhol oladi, worker esa shu
    # durable id lar orqali ishni davom ettiradi.
    from app.celery.tasks.assistant_submission import (
        process_assistant_submission,
    )

    job_args = (str(sub.id), str(current_user.id))
    try:
        process_assistant_submission.delay(*job_args)
    except Exception:
        logger.exception("assistant: celery enqueue failed")
        sub.status = SubmissionStatus.FAILED.value
        sub.error_message = "Background tahlil navbatiga yuborib bo'lmadi"
        draft.state = DraftState.FAILED.value
        draft.error_message = sub.error_message
        assistant_svc.record_event(
            db,
            draft,
            to_state=DraftState.FAILED.value,
            from_state=DraftState.NEW.value,
            actor_id=None,
            note=sub.error_message,
        )
        await db.commit()
    return await _draft_out(db, draft, with_submission=True)


def _modality(text_value, voice_value, uploads) -> str:
    present = [bool(text_value), bool(voice_value), bool(uploads)]
    if sum(present) > 1:
        return SubmissionModality.MIXED.value
    if voice_value:
        return SubmissionModality.VOICE.value
    if uploads:
        return SubmissionModality.FILE.value
    return SubmissionModality.TEXT.value


# ---------------------------------------------------------------------------
# Drafts (reviewing staff)
# ---------------------------------------------------------------------------
@router.get("/drafts", response_model=DraftListOut)
async def list_drafts(
    state: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    q = select(AssistantDraft).order_by(AssistantDraft.created_at.desc())
    if state:
        q = q.where(AssistantDraft.state == state)
    rows = (await db.execute(q.limit(200))).scalars().all()
    total = (
        await db.execute(select(func.count(AssistantDraft.id)))
    ).scalar_one()
    items = [await _draft_out(db, d, with_submission=False) for d in rows]
    return DraftListOut(total=total, items=items)


@router.get("/drafts/{draft_id}", response_model=DraftOut)
async def get_draft(
    draft_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    draft = await _load_draft(db, draft_id)
    return await _draft_out(db, draft, with_submission=True)


@router.get("/drafts/{draft_id}/events", response_model=List[DraftEventOut])
async def list_draft_events(
    draft_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    await _load_draft(db, draft_id)
    rows = (
        await db.execute(
            select(AssistantDraftEvent)
            .where(AssistantDraftEvent.draft_id == draft_id)
            .order_by(AssistantDraftEvent.created_at)
        )
    ).scalars().all()
    names = await _user_names(db, {r.actor_id for r in rows if r.actor_id})
    out: list[DraftEventOut] = []
    for r in rows:
        item = DraftEventOut.model_validate(r)
        item.actor_name = names.get(r.actor_id) if r.actor_id else None
        out.append(item)
    return out


@router.patch("/drafts/{draft_id}", response_model=DraftOut)
async def update_draft(
    draft_id: uuid.UUID,
    body: DraftUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Save the reviewer's corrections. `ai_fields` is never overwritten, so
    the UI can keep showing what the AI originally inferred."""
    draft = await _load_draft(db, draft_id)
    _check_version(draft, body.version)

    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if "suggested_assignee_ids" in data and data["suggested_assignee_ids"] is not None:
        data["suggested_assignee_ids"] = [str(i) for i in data["suggested_assignee_ids"]]
    for field, value in data.items():
        setattr(draft, field, value)

    if draft.state in (DraftState.NEW.value, DraftState.ANALYZING.value):
        draft.state = DraftState.EDITING.value
    draft.reviewed_by = current_user.id
    draft.version += 1
    assistant_svc.record_event(
        db, draft, to_state=draft.state, actor_id=current_user.id, note="Tahrirlandi"
    )
    await db.commit()
    await db.refresh(draft)
    return await _draft_out(db, draft, with_submission=True)


@router.post("/drafts/{draft_id}/route", response_model=DraftOut)
async def route_draft(
    draft_id: uuid.UUID,
    body: DraftRouteIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_ROUTE),
):
    """Turn the corrected draft into a real Task for the chosen executors.

    Uses the same task-flow validation as every other assignment path.
    """
    from app.domains.taskflow import service as flow_service
    from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus, TaskType

    draft = await _load_draft(db, draft_id)
    _check_version(draft, body.version)
    if draft.state == DraftState.ROUTED.value:
        raise HTTPException(status_code=400, detail="Bu qoralama allaqachon yo'naltirilgan")

    title = (body.title or draft.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Sarlavha bo'sh bo'lishi mumkin emas")

    try:
        await flow_service.validate_assignment(db, current_user, list(body.assignee_ids))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    priority = (body.priority or draft.priority or "medium").lower()
    task = Task(
        title=title[:500],
        description=body.description if body.description is not None else draft.description,
        type=TaskType.SIMPLE,
        priority=TaskPriority(priority),
        creator_id=current_user.id,
        department_id=body.department_id,
        source_id=await _draft_source_id(db, draft),
        deadline=body.deadline or draft.deadline,
        status=TaskStatus.CREATED,
    )
    db.add(task)
    await db.flush()

    for idx, uid in enumerate(body.assignee_ids):
        db.add(
            TaskAssignee(
                task_id=task.id,
                user_id=uid,
                is_responsible=(idx == 0),
                status=TaskStatus.ASSIGNED,
            )
        )
    task.status = TaskStatus.ASSIGNED

    prev = draft.state
    draft.state = DraftState.ROUTED.value
    draft.routed_task_id = task.id
    draft.reviewed_by = current_user.id
    draft.version += 1
    # This endpoint predates the child table and routes the whole draft at
    # once. Its task rows have to follow, or the sidebar badge would keep
    # counting work that has already gone out.
    for _row in (
        await db.execute(
            select(AssistantDraftTask).where(
                AssistantDraftTask.draft_id == draft.id,
                AssistantDraftTask.state == DraftTaskState.EDITING.value,
            )
        )
    ).scalars().all():
        _row.state = DraftTaskState.ROUTED.value
        _row.routed_task_id = task.id
        _row.reviewed_by = current_user.id
        _row.version += 1
    assistant_svc.record_event(
        db, draft, to_state=DraftState.ROUTED.value, from_state=prev,
        actor_id=current_user.id, note=f"Topshiriq yaratildi: {title[:200]}",
    )
    db.add(
        AuditLog(
            entity_type="assistant_draft",
            entity_id=str(draft.id),
            action="routed",
            new_data={"task_id": str(task.id), "assignees": [str(i) for i in body.assignee_ids]},
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()
    await db.refresh(draft)
    # Keep the badge honest for anyone still using this original endpoint.
    await assistant_events.notify_reviewers(
        db, assistant_events.DRAFT_ROUTED, {"draft_id": str(draft.id)}
    )
    return await _draft_out(db, draft, with_submission=True)


@router.post("/drafts/{draft_id}/fail", response_model=DraftOut)
async def fail_draft(
    draft_id: uuid.UUID,
    body: DraftFailIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Xatolikka yuborish — flag a draft the reviewer cannot act on."""
    draft = await _load_draft(db, draft_id)
    _check_version(draft, body.version)
    prev = draft.state
    draft.state = DraftState.FAILED.value
    draft.error_message = body.note
    draft.reviewed_by = current_user.id
    draft.version += 1
    assistant_svc.record_event(
        db, draft, to_state=DraftState.FAILED.value, from_state=prev,
        actor_id=current_user.id, note=body.note,
    )
    await db.commit()
    await db.refresh(draft)
    return await _draft_out(db, draft, with_submission=True)


@router.post("/drafts/{draft_id}/retry", response_model=DraftOut)
async def retry_draft(
    draft_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Re-run the AI over the untouched original."""
    draft = await _load_draft(db, draft_id)
    sub = (
        await db.execute(
            select(AssistantSubmission).where(AssistantSubmission.id == draft.submission_id)
        )
    ).scalar_one()

    draft.state = DraftState.NEW.value
    draft.error_message = None
    sub.status = SubmissionStatus.NEW.value
    sub.error_message = None
    assistant_svc.record_event(
        db, draft, to_state=DraftState.NEW.value, actor_id=current_user.id,
        note="Qayta tahlil so'raldi",
    )
    await db.commit()

    await assistant_svc.analyze_submission(db, sub.id, sub.creator_id)
    await db.refresh(draft)
    return await _draft_out(db, draft, with_submission=True)


# ---------------------------------------------------------------------------
# History — read-only, append-only. No PUT, no DELETE, deliberately.
# ---------------------------------------------------------------------------
@router.get("/submissions", response_model=SubmissionListOut)
async def list_submissions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    rows = (
        await db.execute(
            select(AssistantSubmission)
            .where(AssistantSubmission.creator_id == current_user.id)
            .order_by(AssistantSubmission.created_at.desc())
            .limit(200)
        )
    ).scalars().all()
    total = (await db.execute(
        select(func.count(AssistantSubmission.id)).where(
            AssistantSubmission.creator_id == current_user.id
        )
    )).scalar_one()

    draft_rows = (
        await db.execute(
            select(AssistantDraft.submission_id, AssistantDraft.id).where(
                AssistantDraft.submission_id.in_([r.id for r in rows] or [uuid.uuid4()])
            )
        )
    ).all()
    draft_by_sub = {r[0]: r[1] for r in draft_rows}

    items = [
        await _submission_out(db, s, with_links=False, draft_id=draft_by_sub.get(s.id))
        for s in rows
    ]
    return SubmissionListOut(total=total, items=items)


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
async def get_submission(
    submission_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    sub = (
        await db.execute(
            select(AssistantSubmission).where(
                AssistantSubmission.id == submission_id,
                AssistantSubmission.creator_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=404, detail="Yozuv topilmadi")
    draft = (
        await db.execute(
            select(AssistantDraft.id).where(AssistantDraft.submission_id == sub.id)
        )
    ).scalar_one_or_none()
    return await _submission_out(db, sub, with_links=True, draft_id=draft)


async def _load_draft(db: AsyncSession, draft_id: uuid.UUID) -> AssistantDraft:
    draft = (
        await db.execute(select(AssistantDraft).where(AssistantDraft.id == draft_id))
    ).scalar_one_or_none()
    if draft is None:
        raise HTTPException(status_code=404, detail="Qoralama topilmadi")
    return draft


# ===========================================================================
# One submission → several tasks
#
# Everything below is additive. The endpoints above keep their exact paths,
# bodies and responses; `/drafts` still returns the one-task-per-submission
# shape for any consumer already built against it.
#
# The new collection paths are deliberately NOT nested under `/drafts/...`:
# `GET /drafts/{draft_id}` is declared earlier in this file and would swallow
# `/drafts/by-day` as a malformed UUID. Reordering existing routes is exactly
# the kind of change that breaks a running system, so the new routes simply
# live at their own names.
# ===========================================================================

# One page of a day. Beyond this the response says so out loud rather than
# quietly dropping rows.
MAX_GROUPS_PER_PAGE = 100


async def _task_out(
    db: AsyncSession, row: AssistantDraftTask, *, names: dict | None = None
) -> DraftTaskOut:
    out = DraftTaskOut.model_validate(row)
    ids: list[uuid.UUID] = []
    for raw in row.assignee_ids or []:
        try:
            ids.append(uuid.UUID(str(raw)))
        except (ValueError, AttributeError, TypeError):
            # An AI-invented member id must not break the whole card.
            continue
    out.assignee_ids = ids
    resolved = names if names is not None else await _user_names(db, set(ids))
    out.assignees = [{"id": i, "full_name": resolved[i]} for i in ids if i in resolved]
    if row.routed_by:
        out.routed_by_name = (resolved or {}).get(row.routed_by) or (
            await _user_names(db, {row.routed_by})
        ).get(row.routed_by)
    return out


async def _group_out(
    db: AsyncSession,
    draft: AssistantDraft,
    *,
    with_submission: bool,
    bucket: str = "all",
) -> DraftGroupOut:
    """Serialise a draft group, optionally showing only one bucket of rows.

    `bucket` splits by ROW, never by card. A submission holding three tasks
    where one has gone out appears in both tabs: the routed row under
    `Yo'naltirilgan`, the two remaining rows under `Topshiriq tahlili`. Moving
    the whole card because one row was routed would hide work the reviewer
    still owes.
    """
    rows = await assistant_svc.ensure_task_rows(db, draft)
    live = [r for r in rows if r.state != DraftTaskState.DELETED.value]
    pending = [r for r in live if r.state == DraftTaskState.EDITING.value]
    routed = [r for r in live if r.state == DraftTaskState.ROUTED.value]

    if bucket == "pending":
        shown = pending
    elif bucket == "routed":
        shown = routed
    else:
        shown = live

    all_ids: set[uuid.UUID] = set()
    for r in shown:
        for raw in r.assignee_ids or []:
            try:
                all_ids.add(uuid.UUID(str(raw)))
            except (ValueError, AttributeError, TypeError):
                continue
        if r.routed_by:
            all_ids.add(r.routed_by)
    names = await _user_names(db, all_ids)

    out = DraftGroupOut(
        draft_id=draft.id,
        submission_id=draft.submission_id,
        state=draft.state,
        error_message=draft.error_message,
        version=draft.version,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
        tasks=[await _task_out(db, r, names=names) for r in shown],
        # "Topshiriq aniqlanmadi" means the ANALYSIS produced nothing — never
        # that this bucket happens to be empty, and never that the reviewer
        # deleted the rows. Telling a reviewer who just deleted three tasks
        # that none was identified is a lie, and it offers them "re-run the
        # analysis" for a run that actually worked.
        #
        # `rows` includes soft-deleted ones on purpose: their existence proves
        # the analysis did extract something.
        no_tasks=not rows and draft.state == DraftState.EDITING.value,
        # Rows existed but the reviewer removed every one of them.
        all_deleted=bool(rows) and not live,
        pending_count=len(pending),
        routed_count=len(routed),
    )
    if with_submission:
        sub = (
            await db.execute(
                select(AssistantSubmission).where(
                    AssistantSubmission.id == draft.submission_id
                )
            )
        ).scalar_one_or_none()
        if sub is not None:
            out.submission = await _submission_out(
                db, sub, with_links=True, draft_id=draft.id
            )
    return out


async def _load_task(
    db: AsyncSession, draft_id: uuid.UUID, task_id: uuid.UUID
) -> AssistantDraftTask:
    row = (
        await db.execute(
            select(AssistantDraftTask).where(
                AssistantDraftTask.id == task_id,
                AssistantDraftTask.draft_id == draft_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Topshiriq topilmadi")
    if row.state == DraftTaskState.DELETED.value:
        raise HTTPException(status_code=410, detail="Bu topshiriq o'chirilgan")
    return row


def _check_task_version(row: AssistantDraftTask, version: int) -> None:
    if row.version != version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Boshqa xodim ushbu topshiriqni o'zgartirgan. Sahifani yangilang.",
        )


async def _mint_task(
    db: AsyncSession,
    *,
    actor: User,
    title: str,
    description: str | None,
    priority: str,
    deadline: datetime | None,
    assignee_ids: list[uuid.UUID],
    department_id: uuid.UUID | None,
    source_id: uuid.UUID | None = None,
):
    """Create a real Task — the same path `route_draft` has always used."""
    from app.domains.taskflow import service as flow_service
    from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus, TaskType

    try:
        await flow_service.validate_assignment(db, actor, list(assignee_ids))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    task = Task(
        title=title[:500],
        description=description,
        type=TaskType.SIMPLE,
        priority=TaskPriority((priority or "medium").lower()),
        creator_id=actor.id,
        department_id=department_id,
        source_id=source_id,
        deadline=deadline,
        status=TaskStatus.CREATED,
    )
    db.add(task)
    await db.flush()

    for idx, uid in enumerate(assignee_ids):
        db.add(
            TaskAssignee(
                task_id=task.id,
                user_id=uid,
                is_responsible=(idx == 0),
                status=TaskStatus.ASSIGNED,
            )
        )
    task.status = TaskStatus.ASSIGNED
    return task


async def _draft_source_id(db: AsyncSession, draft: AssistantDraft) -> uuid.UUID | None:
    """Return the submission's immutable source, including legacy nulls."""
    return await db.scalar(
        select(AssistantSubmission.source_id).where(AssistantSubmission.id == draft.submission_id)
    )


# ---------------------------------------------------------------------------
# Day-based review
# ---------------------------------------------------------------------------
@router.get("/draft-groups", response_model=DraftGroupListOut)
async def list_draft_groups(
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    # `all` stays the default so any existing caller keeps the old response.
    bucket: str = Query("all", pattern="^(all|pending|routed)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Joriy foydalanuvchining murojaatlari, eng yangisi avval.

    Sana oralig'i faqat ixtiyoriy tarixiy filtr; standart holatda barcha
    murojaatlar qaytadi. Boshqa foydalanuvchining ovozi yoki topshirig'i hech
    qachon review navbatiga tushmaydi.
    """
    if (date_from is None) != (date_to is None):
        raise HTTPException(status_code=400, detail="Sana oralig'i to'liq berilishi kerak")
    if date_from is not None and date_to is not None and date_to <= date_from:
        raise HTTPException(status_code=400, detail="Sana oralig'i noto'g'ri")

    conditions = [AssistantSubmission.creator_id == current_user.id]
    if date_from is not None and date_to is not None:
        conditions.extend([
            AssistantSubmission.created_at >= date_from,
            AssistantSubmission.created_at < date_to,
        ])
    q = (
        select(AssistantDraft)
        .join(AssistantSubmission, AssistantSubmission.id == AssistantDraft.submission_id)
        .where(*conditions)
        .order_by(AssistantSubmission.created_at.desc())
    )
    rows = (await db.execute(q.limit(MAX_GROUPS_PER_PAGE + 1))).scalars().all()
    truncated = len(rows) > MAX_GROUPS_PER_PAGE
    rows = rows[:MAX_GROUPS_PER_PAGE]

    items = [
        await _group_out(db, d, with_submission=True, bucket=bucket) for d in rows
    ]
    # A group with no rows in the requested bucket is not this tab's business —
    # except a genuinely empty analysis, which the pending tab must still show
    # so the reviewer can retry it or add a task by hand.
    if bucket == "pending":
        items = [
            g
            for g in items
            if g.tasks
            or g.no_tasks
            or g.all_deleted
            or g.state in {DraftState.ANALYZING.value, DraftState.FAILED.value}
        ]
    elif bucket == "routed":
        items = [g for g in items if g.tasks]
    return DraftGroupListOut(total=len(items), items=items, truncated=truncated)


@router.get("/draft-day-counts", response_model=List[DayCountOut])
async def draft_day_counts(
    date_from: datetime = Query(..., alias="from"),
    date_to: datetime = Query(..., alias="to"),
    offset_minutes: int = Query(0, ge=-840, le=840),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """How many submissions landed on each day of a range.

    `offset_minutes` is the caller's UTC offset, so the buckets line up with
    the days the reviewer actually sees. `pending` counts groups that still
    hold at least one un-routed task.
    """
    if date_to <= date_from:
        raise HTTPException(status_code=400, detail="Sana oralig'i noto'g'ri")

    shift = timedelta(minutes=offset_minutes)
    local_day = func.date(AssistantSubmission.created_at + shift)

    pending_expr = func.count(func.distinct(AssistantDraft.id)).filter(
        AssistantDraftTask.id.isnot(None)
    )

    rows = (
        await db.execute(
            select(
                local_day.label("day"),
                func.count(func.distinct(AssistantDraft.id)).label("total"),
                pending_expr.label("pending"),
            )
            .select_from(AssistantSubmission)
            .join(AssistantDraft, AssistantDraft.submission_id == AssistantSubmission.id)
            .join(
                AssistantDraftTask,
                (AssistantDraftTask.draft_id == AssistantDraft.id)
                & (AssistantDraftTask.state == DraftTaskState.EDITING.value),
                isouter=True,
            )
            .where(
                AssistantSubmission.created_at >= date_from,
                AssistantSubmission.created_at < date_to,
            )
            .group_by(local_day)
            .order_by(local_day)
        )
    ).all()

    return [
        DayCountOut(day=str(r.day), total=int(r.total or 0), pending=int(r.pending or 0))
        for r in rows
    ]


@router.get("/draft-pending-count", response_model=PendingCountOut)
async def draft_pending_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Tasks still waiting to be routed, across ALL days.

    Scoped to `editing` rows that are not soft-deleted. Routed, deleted and
    zero-task drafts do not count — none of them is work the reviewer still
    owes anybody. Restricting this to today would make yesterday's backlog
    invisible, which is the exact failure the badge exists to prevent.
    """
    count = (
        await db.execute(
            select(func.count(AssistantDraftTask.id)).where(
                AssistantDraftTask.state == DraftTaskState.EDITING.value,
                AssistantDraftTask.deleted_at.is_(None),
                AssistantDraftTask.draft_id.in_(
                    select(AssistantDraft.id)
                    .join(AssistantSubmission, AssistantSubmission.id == AssistantDraft.submission_id)
                    .where(AssistantSubmission.creator_id == current_user.id)
                ),
            )
        )
    ).scalar_one()
    return PendingCountOut(count=int(count or 0))


# ---------------------------------------------------------------------------
# Individual task rows
# ---------------------------------------------------------------------------
@router.get("/drafts/{draft_id}/tasks", response_model=List[DraftTaskOut])
async def list_draft_tasks(
    draft_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    draft = await _load_draft(db, draft_id)
    rows = await assistant_svc.ensure_task_rows(db, draft)
    await db.commit()
    return [
        await _task_out(db, r)
        for r in rows
        if r.state != DraftTaskState.DELETED.value
    ]


@router.post(
    "/drafts/{draft_id}/tasks",
    response_model=DraftTaskOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_draft_task(
    draft_id: uuid.UUID,
    body: DraftTaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Add a task by hand — the way out when the analysis extracted none."""
    draft = await _load_draft(db, draft_id)
    rows = await assistant_svc.ensure_task_rows(db, draft)
    position = max((r.position for r in rows), default=-1) + 1

    row = AssistantDraftTask(
        draft_id=draft.id,
        position=position,
        title=body.title.strip()[:500],
        description=body.description,
        assignee_ids=[str(i) for i in body.assignee_ids],
        deadline=body.deadline,
        priority=body.priority,
        state=DraftTaskState.EDITING.value,
        version=1,
        reviewed_by=current_user.id,
    )
    db.add(row)
    if draft.state in (DraftState.NEW.value, DraftState.ANALYZING.value):
        draft.state = DraftState.EDITING.value
    assistant_svc.record_event(
        db, draft, to_state=draft.state, actor_id=current_user.id,
        note="Topshiriq qo'lda qo'shildi",
    )
    await db.flush()
    assistant_svc.sync_draft_head(draft, rows + [row])
    await db.commit()
    await db.refresh(row)
    await assistant_events.notify_reviewers(
        db, assistant_events.DRAFT_CHANGED, {"draft_id": str(row.draft_id)}
    )
    return await _task_out(db, row)


@router.patch("/drafts/{draft_id}/tasks/{task_id}", response_model=DraftTaskOut)
async def update_draft_task(
    draft_id: uuid.UUID,
    task_id: uuid.UUID,
    body: DraftTaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Correct ONE task row. `ai_fields` stays as the AI wrote it."""
    draft = await _load_draft(db, draft_id)
    row = await _load_task(db, draft_id, task_id)
    _check_task_version(row, body.version)
    if row.state == DraftTaskState.ROUTED.value:
        raise HTTPException(
            status_code=400, detail="Yo'naltirilgan topshiriqni tahrirlab bo'lmaydi"
        )

    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if "assignee_ids" in data and data["assignee_ids"] is not None:
        new_ids = [str(i) for i in data["assignee_ids"]]
        # Once the reviewer touches the executor it is their choice, not the
        # AI's proposal — the chip must stop claiming otherwise.
        if new_ids != [str(i) for i in (row.assignee_ids or [])]:
            row.suggested_by_ai = False
        data["assignee_ids"] = new_ids
    for field, value in data.items():
        setattr(row, field, value)
    row.version += 1
    row.reviewed_by = current_user.id

    if draft.state in (DraftState.NEW.value, DraftState.ANALYZING.value):
        draft.state = DraftState.EDITING.value
    draft.reviewed_by = current_user.id
    assistant_svc.record_event(
        db, draft, to_state=draft.state, actor_id=current_user.id,
        note=f"Topshiriq tahrirlandi: {(row.title or '')[:120]}",
    )
    await db.flush()
    assistant_svc.sync_draft_head(
        draft, await assistant_svc.ensure_task_rows(db, draft)
    )
    await db.commit()
    await db.refresh(row)
    return await _task_out(db, row)


@router.delete("/drafts/{draft_id}/tasks/{task_id}", response_model=DraftGroupOut)
async def delete_draft_task(
    draft_id: uuid.UUID,
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_REVIEW),
):
    """Drop a task the hokim did not ask for, or the AI invented.

    Soft delete. The submission, its audio, its attachments and every other
    task in the group are untouched — this removes one extracted row from the
    reviewer's screen, nothing else.
    """
    draft = await _load_draft(db, draft_id)
    row = await _load_task(db, draft_id, task_id)
    if row.state == DraftTaskState.ROUTED.value:
        raise HTTPException(
            status_code=400,
            detail="Yo'naltirilgan topshiriqni o'chirib bo'lmaydi",
        )

    row.state = DraftTaskState.DELETED.value
    row.deleted_at = datetime.now(timezone.utc)
    row.reviewed_by = current_user.id
    row.version += 1
    assistant_svc.record_event(
        db, draft, to_state=draft.state, actor_id=current_user.id,
        note=f"Topshiriq o'chirildi: {(row.title or '')[:120]}",
    )
    db.add(
        AuditLog(
            entity_type="assistant_draft_task",
            entity_id=str(row.id),
            action="deleted",
            new_data={"draft_id": str(draft.id), "title": row.title},
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.flush()
    assistant_svc.sync_draft_head(
        draft, await assistant_svc.ensure_task_rows(db, draft)
    )
    await db.commit()
    # `expire_on_commit` bo'shatgan atributlar — asinxron sessiyada ularni
    # o'qish yashirin (sinxron) yuklashga urinadi va `MissingGreenlet` beradi.
    await db.refresh(draft)
    await assistant_events.notify_reviewers(
        db, assistant_events.DRAFT_CHANGED, {"draft_id": str(draft.id)}
    )
    return await _group_out(db, draft, with_submission=True)


@router.post("/drafts/{draft_id}/tasks/{task_id}/route", response_model=DraftGroupOut)
async def route_draft_task(
    draft_id: uuid.UUID,
    task_id: uuid.UUID,
    body: DraftTaskRouteIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_ROUTE),
):
    """Send ONE extracted task to its own executors."""
    draft = await _load_draft(db, draft_id)
    row = await _load_task(db, draft_id, task_id)
    _check_task_version(row, body.version)
    if row.state == DraftTaskState.ROUTED.value:
        raise HTTPException(status_code=400, detail="Bu topshiriq allaqachon yo'naltirilgan")

    title = (body.title or row.title or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Sarlavha bo'sh bo'lishi mumkin emas")
    # Enforced here as well as in the schema so the message is Uzbek. A task
    # without an executor has nowhere to go; letting it through would create a
    # Task nobody owns.
    if not body.assignee_ids:
        raise HTTPException(
            status_code=422,
            detail="Ijrochi tanlanmagan — topshiriqni yo'naltirib bo'lmaydi",
        )

    # SAVE-THEN-ROUTE, in that order. The row is updated FIRST and the Task is
    # then minted FROM THE ROW, so the executor can never receive a value the
    # draft no longer holds.
    #
    # `model_fields_set` — not `is not None` — because those two mean opposite
    # things here: an omitted field must keep the stored value, while an
    # explicit `null` must CLEAR it. Checking `is not None` collapsed both into
    # "keep", so a reviewer who deleted the AI's invented deadline still sent
    # that deadline to the executor.
    sent = body.model_fields_set
    row.title = title
    if "description" in sent:
        row.description = body.description
    if "deadline" in sent:
        row.deadline = body.deadline
    if body.priority:
        row.priority = body.priority
    row.assignee_ids = [str(i) for i in body.assignee_ids]

    task = await _mint_task(
        db,
        actor=current_user,
        title=title,
        description=row.description,
        priority=row.priority or "medium",
        deadline=row.deadline,
        assignee_ids=list(body.assignee_ids),
        department_id=body.department_id,
        source_id=await _draft_source_id(db, draft),
    )

    row.state = DraftTaskState.ROUTED.value
    row.routed_task_id = task.id
    row.reviewed_by = current_user.id
    # Separate from `reviewed_by`, which every edit overwrites — the routed tab
    # has to answer "who sent this out, and when".
    row.routed_by = current_user.id
    row.routed_at = datetime.now(timezone.utc)
    # The reviewer confirmed the executor by pressing route, so this is no
    # longer an unreviewed AI proposal.
    row.suggested_by_ai = False
    row.version += 1

    assistant_svc.record_event(
        db, draft, to_state=draft.state, actor_id=current_user.id,
        note=f"Topshiriq yaratildi: {title[:200]}",
    )
    db.add(
        AuditLog(
            entity_type="assistant_draft_task",
            entity_id=str(row.id),
            action="routed",
            new_data={
                "task_id": str(task.id),
                "assignees": [str(i) for i in body.assignee_ids],
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.flush()
    rows = await assistant_svc.ensure_task_rows(db, draft)
    assistant_svc.sync_draft_head(draft, rows)
    await db.commit()
    await db.refresh(draft)
    await assistant_events.notify_reviewers(
        db, assistant_events.DRAFT_ROUTED, {"draft_id": str(draft.id)}
    )
    return await _group_out(db, draft, with_submission=True)


@router.post("/drafts/{draft_id}/route-all", response_model=List[DraftRouteAllResult])
async def route_all_draft_tasks(
    draft_id: uuid.UUID,
    body: DraftRouteAllIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_ROUTE),
):
    """Route every pending row of the group in one go.

    Each row is committed on its own: one task failing validation must not
    roll back the ones that already went out. The per-row outcome comes back
    so the UI can say exactly which of them landed.
    """
    draft = await _load_draft(db, draft_id)
    results: list[DraftRouteAllResult] = []

    for item in body.items:
        try:
            row = await _load_task(db, draft_id, item.task_id)
            _check_task_version(row, item.version)
            if row.state == DraftTaskState.ROUTED.value:
                raise HTTPException(status_code=400, detail="Allaqachon yo'naltirilgan")

            # SAVE-THEN-ROUTE: apply the reviewer's pending edits to the row
            # first, then mint the Task from the row. Routing must never send
            # text the reviewer believes they corrected.
            # Omitted vs explicit-null, same rule as the single-row route
            # above: only a field the caller actually sent may overwrite, and
            # an explicit null clears.
            item_sent = item.model_fields_set
            if "title" in item_sent and item.title is not None:
                row.title = item.title.strip()[:500] or None
            if "description" in item_sent:
                row.description = item.description
            if "deadline" in item_sent:
                row.deadline = item.deadline
            if item.priority:
                row.priority = item.priority

            title = (row.title or "").strip()
            if not title:
                raise HTTPException(status_code=400, detail="Sarlavha bo'sh")
            if not item.assignee_ids:
                raise HTTPException(status_code=422, detail="Ijrochi tanlanmagan")

            task = await _mint_task(
                db,
                actor=current_user,
                title=title,
                description=row.description,
                priority=row.priority or "medium",
                deadline=row.deadline,
                assignee_ids=list(item.assignee_ids),
                department_id=body.department_id,
                source_id=await _draft_source_id(db, draft),
            )
            row.state = DraftTaskState.ROUTED.value
            row.routed_task_id = task.id
            row.reviewed_by = current_user.id
            row.routed_by = current_user.id
            row.routed_at = datetime.now(timezone.utc)
            row.assignee_ids = [str(i) for i in item.assignee_ids]
            row.suggested_by_ai = False
            row.version += 1
            assistant_svc.record_event(
                db, draft, to_state=draft.state, actor_id=current_user.id,
                note=f"Topshiriq yaratildi: {title[:200]}",
            )
            await db.commit()
            results.append(DraftRouteAllResult(task_id=item.task_id, ok=True))
        except HTTPException as exc:
            await db.rollback()
            results.append(
                DraftRouteAllResult(task_id=item.task_id, ok=False, error=str(exc.detail))
            )

    draft = await _load_draft(db, draft_id)
    assistant_svc.sync_draft_head(draft, await assistant_svc.ensure_task_rows(db, draft))
    await db.commit()
    await assistant_events.notify_reviewers(
        db, assistant_events.DRAFT_ROUTED, {"draft_id": str(draft_id)}
    )
    return results


# NOTE: har bir `db.commit()` dan keyin ORM obyektini yana o'qish kerak
# bo'lsa, oldin `db.refresh()` chaqiriladi — asinxron sessiyada bo'shatilgan
# atributni o'qish `MissingGreenlet` bilan tugaydi.


# ---------------------------------------------------------------------------
# Media — streamed through the API, see `_MEDIA_BASE`
# ---------------------------------------------------------------------------
async def _authorise_media(
    db: AsyncSession, sub: AssistantSubmission, user: User
) -> None:
    """The hokim who sent it, or a member of staff allowed to review it.

    Kept in step with `_REVIEW`: whoever may open the queue may also play its
    audio and open its attachments. Leaving this on `candidate:read` alone
    would have shown department heads a draft whose recording then 403'd.

    Resolved through `perm_service`, not the static role table, so a per-user
    grant or denial set in the admin panel is honoured here too.
    """
    if sub.creator_id == user.id:
        return

    from app.domains.permissions import service as perm_service
    from app.shared.core.config import settings as _settings
    import redis.asyncio as aioredis

    redis = aioredis.from_url(_settings.REDIS_URL, decode_responses=True)
    for permission in (Permission.CANDIDATE_READ, Permission.TASK_CREATE):
        if await perm_service.has_permission(user, permission, db=db, redis=redis):
            return
    raise HTTPException(status_code=403, detail="Bu yozuvni ko'rish huquqingiz yo'q")


# Types a browser renders properly on its own. Everything else downloads —
# serving a .docx or a .zip as `inline` dumps raw bytes onto the screen.
_INLINE_TYPES = ("image/", "audio/", "video/", "text/plain")
_INLINE_EXACT = ("application/pdf",)


def _disposition(media_type: str) -> str:
    m = (media_type or "").split(";")[0].strip().lower()
    if m in _INLINE_EXACT or m.startswith(_INLINE_TYPES):
        return "inline"
    return "attachment"


def _stream_object(key: str, media_type: str, filename: str, request: Request):
    """Serve a MinIO object, honouring a single Range request.

    Range matters for `<audio>`: without it the browser cannot seek, and some
    versions refuse to report a duration at all.
    """
    from fastapi.responses import Response, StreamingResponse

    try:
        info = stat_object(key)
        size = int(info.size or 0)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Fayl topilmadi")

    range_header = request.headers.get("range") or ""
    start, end = 0, size - 1
    partial = False
    if range_header.startswith("bytes=") and size > 0:
        spec = range_header[len("bytes="):].split(",")[0].strip()
        first, _, last = spec.partition("-")
        try:
            if first:
                start = int(first)
                end = int(last) if last else size - 1
            elif last:  # suffix range: bytes=-500
                start = max(0, size - int(last))
            partial = True
        except ValueError:
            start, end, partial = 0, size - 1, False
        start = max(0, min(start, size - 1))
        end = max(start, min(end, size - 1))

    length = end - start + 1
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Content-Disposition": f'{_disposition(media_type)}; filename="{filename}"',
        # Presigned links used to expire; a private, per-request stream can be
        # cached by the browser for the length of a review session.
        "Cache-Control": "private, max-age=600",
    }
    if partial:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"

    def _iter():
        resp = get_object_stream(key)
        try:
            remaining_skip = start
            remaining = length
            for chunk in resp.stream(64 * 1024):
                if remaining <= 0:
                    break
                if remaining_skip:
                    if len(chunk) <= remaining_skip:
                        remaining_skip -= len(chunk)
                        continue
                    chunk = chunk[remaining_skip:]
                    remaining_skip = 0
                if len(chunk) > remaining:
                    chunk = chunk[:remaining]
                remaining -= len(chunk)
                yield chunk
        finally:
            resp.close()
            resp.release_conn()

    return StreamingResponse(
        _iter(),
        status_code=206 if partial else 200,
        media_type=media_type,
        headers=headers,
    )


@router.get("/submissions/{submission_id}/audio", response_class=None)
async def stream_submission_audio(
    submission_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user_media),
):
    """The original recording. `get_current_user_media` because `<audio>`
    cannot set an Authorization header."""
    sub = (
        await db.execute(
            select(AssistantSubmission).where(AssistantSubmission.id == submission_id)
        )
    ).scalar_one_or_none()
    if sub is None or not sub.audio_key:
        raise HTTPException(status_code=404, detail="Ovoz yozuvi topilmadi")
    await _authorise_media(db, sub, current_user)
    return _stream_object(
        sub.audio_key,
        sub.audio_mime or "audio/webm",
        f"ovoz-{submission_id}.webm",
        request,
    )


@router.get("/submissions/{submission_id}/files/{file_id}", response_class=None)
async def stream_submission_file(
    submission_id: uuid.UUID,
    file_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user_media),
):
    """One attachment, exactly as it was uploaded."""
    sub = (
        await db.execute(
            select(AssistantSubmission).where(AssistantSubmission.id == submission_id)
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=404, detail="Yozuv topilmadi")
    await _authorise_media(db, sub, current_user)

    f = (
        await db.execute(
            select(AssistantSubmissionFile).where(
                AssistantSubmissionFile.id == file_id,
                AssistantSubmissionFile.submission_id == submission_id,
            )
        )
    ).scalar_one_or_none()
    if f is None:
        raise HTTPException(status_code=404, detail="Fayl topilmadi")
    return _stream_object(
        f.storage_key,
        f.content_type or "application/octet-stream",
        f.filename or "fayl",
        request,
    )
