"""FastAPI router for the audio pipeline domain.

Endpoints
---------
POST   /audio/sessions              — start a new recording session
POST   /audio/sessions/{id}/chunks  — ingest one audio chunk (validate checksum, store to MinIO, produce to Kafka, return ACK)
PATCH  /audio/sessions/{id}/end     — finalise session and trigger AI analysis

Zero-data-loss guarantee: the ACK is sent ONLY after the Kafka produce
(send_and_wait) returns successfully.  If Kafka is unavailable the endpoint
returns 503 and the browser must retry.
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audio.models import (
    AiTaskCandidate,
    AiTaskCandidateStatus,
    AudioChunk,
    AudioChunkStatus,
    AudioSession,
    AudioSessionStatus,
)
from app.domains.audio.schemas import (
    AiTaskCandidateApprove,
    AiTaskCandidateListOut,
    AiTaskCandidateOut,
    AiTaskCandidateReject,
    AudioSessionCreate,
    AudioSessionEndOut,
    AudioSessionOut,
    ChunkACK,
)
from app.domains.audio import storage as audio_storage
from app.domains.auth.deps import get_current_user
from app.domains.users.models import User
from app.shared.db.session import get_db
from app.shared.kafka.producer import get_producer, Topics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/audio", tags=["audio"])


# ---------------------------------------------------------------------------
# POST /audio/sessions
# ---------------------------------------------------------------------------

@router.post(
    "/sessions",
    response_model=AudioSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new audio recording session",
)
async def start_session(
    body: AudioSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionOut:
    """Create an AudioSession record and return its id.

    The browser uses this session id to route subsequent chunk uploads.
    """
    session = AudioSession(
        user_id=current_user.id,
        title=body.title,
        status=AudioSessionStatus.RECORDING,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    logger.info("Audio session started id=%s user=%s", session.id, current_user.id)
    return AudioSessionOut.model_validate(session)


# ---------------------------------------------------------------------------
# POST /audio/sessions/{session_id}/chunks
# ---------------------------------------------------------------------------

@router.post(
    "/sessions/{session_id}/chunks",
    response_model=ChunkACK,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a single audio chunk",
)
async def ingest_chunk(
    session_id: uuid.UUID,
    sequence: int = Form(..., description="Zero-based sequence number of this chunk"),
    checksum: str | None = Form(None, description="SHA-256 hex digest of the raw chunk bytes"),
    chunk: UploadFile = File(..., description="Raw audio bytes (Opus/WebM)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChunkACK:
    """Receive one audio chunk, persist to MinIO, produce a Kafka message, and return ACK.

    ACK is returned ONLY after Kafka send_and_wait() succeeds, enforcing the
    zero-data-loss guarantee.  On Kafka failure the endpoint returns 503 so the
    browser can retry with exponential back-off.

    Checksum validation (SHA-256) is performed when the caller supplies the
    `checksum` field. A mismatch results in 400.
    """
    # --- 1. Verify session exists and belongs to this user ---
    result = await db.execute(
        select(AudioSession).where(
            AudioSession.id == session_id,
            AudioSession.user_id == current_user.id,
        )
    )
    audio_session = result.scalar_one_or_none()
    if audio_session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if audio_session.status != AudioSessionStatus.RECORDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session is {audio_session.status.value}, not accepting new chunks",
        )

    # --- 2. Read upload bytes ---
    data = await chunk.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty chunk body")

    # --- 3. Validate checksum if provided ---
    if checksum:
        computed = hashlib.sha256(data).hexdigest()
        if computed != checksum.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Checksum mismatch: expected {checksum}, got {computed}",
            )

    # --- 4. Create DB record (PENDING) ---
    chunk_id = uuid.uuid4()
    audio_chunk = AudioChunk(
        id=chunk_id,
        session_id=session_id,
        sequence=sequence,
        checksum=checksum,
        size_bytes=len(data),
        status=AudioChunkStatus.PENDING,
    )
    db.add(audio_chunk)
    await db.flush()  # get id without committing

    # --- 5. Store to MinIO ---
    try:
        minio_key = audio_storage.store_chunk(
            session_id=str(session_id),
            chunk_id=str(chunk_id),
            sequence=sequence,
            data=data,
            content_type=chunk.content_type or "audio/ogg; codecs=opus",
        )
    except Exception as exc:
        logger.error("MinIO store failed session=%s chunk=%s: %s", session_id, chunk_id, exc)
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audio storage unavailable — please retry",
        ) from exc

    # --- 6. Update chunk record with minio_key ---
    audio_chunk.minio_key = minio_key
    audio_chunk.status = AudioChunkStatus.STORED

    # --- 7. Produce to Kafka — ACK ONLY after this succeeds ---
    kafka_payload = {
        "session_id": str(session_id),
        "chunk_id": str(chunk_id),
        "sequence": sequence,
        "minio_key": minio_key,
        "user_id": str(current_user.id),
        "size_bytes": len(data),
        "checksum": checksum,
    }
    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_RAW_CHUNKS,
            value=kafka_payload,
            key=str(session_id),
        )
    except Exception as exc:
        logger.error("Kafka produce failed session=%s chunk=%s: %s", session_id, chunk_id, exc)
        # Roll back the DB record so the browser can safely retry
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Event bus unavailable — chunk not accepted, please retry",
        ) from exc

    # --- 8. Persist QUEUED status and commit ---
    audio_chunk.status = AudioChunkStatus.QUEUED
    await db.commit()

    logger.info(
        "Chunk ACKed session=%s chunk=%s seq=%d size=%d minio_key=%s",
        session_id, chunk_id, sequence, len(data), minio_key,
    )
    return ChunkACK(
        chunk_id=chunk_id,
        session_id=session_id,
        sequence=sequence,
        minio_key=minio_key,
        status=AudioChunkStatus.QUEUED,
    )


# ---------------------------------------------------------------------------
# PATCH /audio/sessions/{session_id}/end
# ---------------------------------------------------------------------------

@router.patch(
    "/sessions/{session_id}/end",
    response_model=AudioSessionEndOut,
    summary="Finalise a recording session and trigger AI analysis",
)
async def end_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionEndOut:
    """Mark the session as PROCESSING and emit an AI analysis request to Kafka.

    The AI worker picks up the ai.analysis.requests event, fetches all chunks
    via presigned URLs from MinIO, runs transcription and summarisation, then
    writes back to audio_transcripts and may create task commands.
    """
    result = await db.execute(
        select(AudioSession).where(
            AudioSession.id == session_id,
            AudioSession.user_id == current_user.id,
        )
    )
    audio_session = result.scalar_one_or_none()
    if audio_session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if audio_session.status != AudioSessionStatus.RECORDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session already in state {audio_session.status.value}",
        )

    ended_at = datetime.now(tz=timezone.utc)
    audio_session.status = AudioSessionStatus.PROCESSING
    audio_session.ended_at = ended_at
    await db.flush()

    # Produce AI analysis request — non-fatal if Kafka is down (session still ends)
    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AI_ANALYSIS_REQUESTS,
            value={
                "session_id": str(session_id),
                "user_id": str(current_user.id),
                "ended_at": ended_at.isoformat(),
            },
            key=str(session_id),
        )
    except Exception as exc:
        logger.error("Kafka AI analysis publish failed session=%s: %s", session_id, exc)
        # Do not 503 here — session is ended; worker can be retriggered separately

    await db.commit()

    logger.info("Audio session ended id=%s user=%s", session_id, current_user.id)
    return AudioSessionEndOut.model_validate(audio_session)


# ---------------------------------------------------------------------------
# AI task candidate review endpoints (projects-bhvq)
# ---------------------------------------------------------------------------

@router.get(
    "/candidates",
    response_model=AiTaskCandidateListOut,
    summary="List AI task candidates pending review for the current user",
)
async def list_candidates(
    session_id: uuid.UUID | None = None,
    status: AiTaskCandidateStatus | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateListOut:
    """Return all AI-extracted task candidates created by the current user.

    Filter by session_id or status via query params.  Default: pending_review only.
    """
    from sqlalchemy import func, select

    effective_status = status if status is not None else AiTaskCandidateStatus.PENDING_REVIEW

    conditions = [
        AiTaskCandidate.created_by == current_user.id,
        AiTaskCandidate.status == effective_status,
    ]
    if session_id is not None:
        conditions.append(AiTaskCandidate.session_id == session_id)

    count_q = await db.execute(
        select(func.count()).select_from(AiTaskCandidate).where(*conditions)
    )
    total = count_q.scalar_one()

    rows_q = await db.execute(
        select(AiTaskCandidate).where(*conditions).order_by(AiTaskCandidate.created_at.asc())
    )
    rows = rows_q.scalars().all()

    return AiTaskCandidateListOut(
        total=total,
        data=[AiTaskCandidateOut.model_validate(r) for r in rows],
    )


@router.post(
    "/candidates/{candidate_id}/approve",
    response_model=AiTaskCandidateOut,
    summary="Approve an AI task candidate — creates a real Task row",
)
async def approve_candidate(
    candidate_id: uuid.UUID,
    body: AiTaskCandidateApprove,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateOut:
    """Approve a pending candidate.  Optional body fields override AI values before commit.

    On success a real Task row is created via the same path as ai_task_agent_worker,
    the candidate status flips to APPROVED, and task_id is populated.
    """
    from datetime import timedelta, timezone
    from sqlalchemy import select
    from app.celery.tasks.ai_task_agent_worker import _parse_deadline, _resolve_assignees
    from app.domains.tasks.models import (
        Task, TaskAssignee, TaskStatus, TaskType, TaskPriority,
    )
    from app.domains.audit.models import AuditLog
    from app.shared.core.config import settings

    candidate = (
        await db.execute(
            select(AiTaskCandidate).where(
                AiTaskCandidate.id == candidate_id,
                AiTaskCandidate.created_by == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    if candidate.status != AiTaskCandidateStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Candidate is already {candidate.status.value}",
        )

    # Apply reviewer overrides (keep AI value when not supplied)
    title = (body.title or candidate.title).strip()
    description = body.description if body.description is not None else candidate.description
    assignee_role = body.assignee_role if body.assignee_role is not None else candidate.assignee_role
    deadline_raw = body.deadline_raw if body.deadline_raw is not None else candidate.deadline_raw
    priority_raw = (body.priority or candidate.priority or "medium").lower()

    try:
        priority = TaskPriority(priority_raw)
    except ValueError:
        priority = TaskPriority.MEDIUM

    deadline = _parse_deadline(deadline_raw)
    if deadline is None:
        deadline = datetime.now(timezone.utc) + timedelta(days=settings.DEFAULT_DEADLINE_DAYS)

    assignee_ids = await _resolve_assignees(db, assignee_role, current_user.id)

    task = Task(
        title=title,
        description=description,
        type=TaskType.SIMPLE,
        priority=priority,
        creator_id=current_user.id,
        deadline=deadline,
        status=TaskStatus.CREATED,
        tags=["ai_generated", "review_approved"],
    )
    db.add(task)
    await db.flush()

    for uid in assignee_ids:
        db.add(TaskAssignee(
            task_id=task.id,
            user_id=uid,
            is_responsible=True,
            status=TaskStatus.ASSIGNED,
        ))
    task.status = TaskStatus.ASSIGNED

    db.add(AuditLog(
        entity_type="task",
        entity_id=str(task.id),
        action="ai_candidate_approved",
        new_data={
            "title": title,
            "assignees": [str(i) for i in assignee_ids],
            "candidate_id": str(candidate_id),
            "session_id": str(candidate.session_id) if candidate.session_id else None,
        },
        user_id=current_user.id,
        user_email=current_user.email,
    ))

    # Update candidate
    candidate.status = AiTaskCandidateStatus.APPROVED
    candidate.reviewed_by = current_user.id
    candidate.reviewed_at = datetime.now(timezone.utc)
    candidate.task_id = task.id

    await db.commit()
    await db.refresh(candidate)

    logger.info(
        "Candidate approved id=%s → task id=%s reviewer=%s",
        candidate_id, task.id, current_user.id,
    )
    return AiTaskCandidateOut.model_validate(candidate)


@router.post(
    "/candidates/{candidate_id}/reject",
    response_model=AiTaskCandidateOut,
    summary="Reject an AI task candidate — discards it with a reason",
)
async def reject_candidate(
    candidate_id: uuid.UUID,
    body: AiTaskCandidateReject,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateOut:
    """Reject a pending candidate.  The candidate is kept for audit; no Task is created."""
    from datetime import timezone
    from sqlalchemy import select

    candidate = (
        await db.execute(
            select(AiTaskCandidate).where(
                AiTaskCandidate.id == candidate_id,
                AiTaskCandidate.created_by == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    if candidate.status != AiTaskCandidateStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Candidate is already {candidate.status.value}",
        )

    candidate.status = AiTaskCandidateStatus.REJECTED
    candidate.reviewed_by = current_user.id
    candidate.reviewed_at = datetime.now(timezone.utc)
    candidate.rejection_reason = body.reason

    await db.commit()
    await db.refresh(candidate)

    logger.info(
        "Candidate rejected id=%s reviewer=%s reason=%r",
        candidate_id, current_user.id, body.reason[:80],
    )
    return AiTaskCandidateOut.model_validate(candidate)
