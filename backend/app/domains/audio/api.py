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

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form, status
from fastapi.responses import Response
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
    AiTaskCandidateApproveV2,
    AiTaskCandidateListOut,
    AiTaskCandidateOut,
    AiTaskCandidateOutV2,
    AiTaskCandidateReject,
    AudioSessionCreate,
    AudioSessionEndOut,
    AudioSessionListItem,
    AudioSessionListOut,
    AudioSessionOut,
    ChunkACK,
    MeetingTemplateCreate,
    MeetingTemplateListOut,
    MeetingTemplateOut,
    SentimentFlagOut,
    SessionTagTemplateBody,
    SpeakerMappingBody,
    SpeakerMappingOut,
    SessionTranscriptOut,
    SessionUtterancesOut,
    TranscriptSegmentOut,
    UtteranceOut,
)
from app.domains.audio import storage as audio_storage
from app.domains.auth.deps import get_current_user, get_current_user_media
from app.domains.users.models import User
from app.shared.db.session import get_db
from app.shared.kafka.producer import get_producer, Topics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/audio", tags=["audio"])

_MEETING_DOCUMENT_MAX_BYTES = 20 * 1024 * 1024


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


@router.post(
    "/sessions/document",
    response_model=AudioSessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload meeting minutes or another text document for AI analysis",
)
async def upload_meeting_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionOut:
    """Hujjat matnini transkripsiya sifatida saqlab, vazifa ajratishni boshlaydi."""
    from app.domains.audio.document_text import DocumentTextError, extract_document_text
    from app.domains.audio.models import AudioTranscript

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Hujjat bo'sh")
    if len(data) > _MEETING_DOCUMENT_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Hujjat 20 MB limitdan oshdi",
        )

    filename = (file.filename or "yigilish-hujjati").strip()
    try:
        text = extract_document_text(data, filename)
    except DocumentTextError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    now = datetime.now(tz=timezone.utc)
    session = AudioSession(
        user_id=current_user.id,
        title=filename[:255],
        status=AudioSessionStatus.DONE,
        ended_at=now,
    )
    db.add(session)
    await db.flush()

    transcript = AudioTranscript(
        session_id=session.id,
        text=text,
        is_final=True,
        utterances=[
            {
                "idx": 0,
                "speaker_id": "Hujjat",
                "speaker_name": None,
                "start_ms": 0,
                "end_ms": 0,
                "text": text,
                "language": "uz",
            }
        ],
        model_name="document-text",
    )
    db.add(transcript)
    await db.commit()
    await db.refresh(session)
    await db.refresh(transcript)

    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_TRANSCRIPTS_FINAL,
            value={
                "session_id": str(session.id),
                "transcript_id": str(transcript.id),
                "text": text,
                "user_id": str(current_user.id),
            },
            key=str(session.id),
        )
    except Exception as exc:
        logger.error("Meeting document analysis publish failed session=%s: %s", session.id, exc)

    logger.info("Meeting document uploaded session=%s file=%s", session.id, filename)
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

    # --- 2. Idempotent retry short-circuit ---
    # If a row with this (session_id, sequence) already exists in QUEUED state,
    # the previous attempt fully succeeded (Kafka ACKed) but the client may
    # have missed our 201 (network drop after server commit, or a 503 from a
    # later step that triggered SW retry). Return the existing ACK without
    # re-running MinIO put + Kafka produce, so the client doesn't double-emit
    # the chunk into the pipeline.
    existing = await db.execute(
        select(AudioChunk).where(
            AudioChunk.session_id == session_id,
            AudioChunk.sequence == sequence,
        )
    )
    existing_chunk = existing.scalar_one_or_none()
    if existing_chunk is not None and existing_chunk.status == AudioChunkStatus.QUEUED:
        logger.info(
            "Chunk replay (idempotent) session=%s seq=%d chunk=%s — returning prior ACK",
            session_id, sequence, existing_chunk.id,
        )
        return ChunkACK(
            chunk_id=existing_chunk.id,
            session_id=session_id,
            sequence=sequence,
            minio_key=existing_chunk.minio_key,
            status=AudioChunkStatus.QUEUED,
        )
    # If a row exists in PENDING/STORED/ERROR state, the previous attempt
    # crashed mid-way. We delete it and recreate below — the unique constraint
    # would otherwise reject the new insert.
    if existing_chunk is not None:
        logger.warning(
            "Chunk replay over incomplete prior attempt session=%s seq=%d status=%s — replacing",
            session_id, sequence, existing_chunk.status.value,
        )
        await db.delete(existing_chunk)
        await db.flush()

    # --- 3. Read upload bytes ---
    data = await chunk.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty chunk body")

    # --- 4. Validate checksum if provided ---
    if checksum:
        computed = hashlib.sha256(data).hexdigest()
        if computed != checksum.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Checksum mismatch: expected {checksum}, got {computed}",
            )

    # --- 5. Create DB record (PENDING) ---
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

    # --- 6. Store to MinIO ---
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

    # --- 7. Update chunk record with minio_key ---
    audio_chunk.minio_key = minio_key
    audio_chunk.status = AudioChunkStatus.STORED

    # --- 8. Produce to Kafka — ACK ONLY after this succeeds ---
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

    # --- 9. Persist QUEUED status and commit ---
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

    # Produce finalize signal — non-fatal if Kafka is down (session still ends)
    from app.shared.core.config import settings as _settings
    try:
        producer = await get_producer()
        if _settings.BATCH_STT_ENABLED:
            # New path: dedicated finalize topic → finalize-worker (projects-lvbo)
            await producer.send_and_wait(
                Topics.AUDIO_SESSION_FINALIZE,
                value={
                    "session_id": str(session_id),
                    "user_id": str(current_user.id),
                    "trigger": "manual_stop",
                    "ended_at": ended_at.isoformat(),
                },
                key=str(session_id),
            )
        else:
            # Legacy path: ai.analysis.requests → stt-worker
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
        logger.error("Kafka finalize publish failed session=%s: %s", session_id, exc)
        # Do not 503 here — session is ended; worker can be retriggered separately

    await db.commit()

    logger.info("Audio session ended id=%s user=%s", session_id, current_user.id)
    return AudioSessionEndOut.model_validate(audio_session)


# ---------------------------------------------------------------------------
# Session list + playback endpoints (projects-asmk)
# ---------------------------------------------------------------------------

@router.get(
    "/sessions",
    response_model=AudioSessionListOut,
    summary="List past recording sessions for the current user",
)
async def list_sessions(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionListOut:
    """Return paginated list of sessions (ENDED / PROCESSING / DONE / ERROR).

    The `has_transcript` flag is True when at least one final transcript row
    exists for the session — used by the UI to show a transcript-available badge.
    """
    from sqlalchemy import func, exists, literal
    from app.domains.audio.models import AudioTranscript

    offset = (page - 1) * page_size

    # Subquery: does this session have any is_final transcript?
    has_transcript_sq = (
        select(literal(True))
        .where(
            AudioTranscript.session_id == AudioSession.id,
            AudioTranscript.is_final == True,  # noqa: E712
        )
        .correlate(AudioSession)
        .exists()
    )

    count_result = await db.execute(
        select(func.count())
        .select_from(AudioSession)
        .where(AudioSession.user_id == current_user.id)
    )
    total = count_result.scalar_one()

    rows_result = await db.execute(
        select(
            AudioSession,
            has_transcript_sq.label("has_transcript"),
        )
        .where(AudioSession.user_id == current_user.id)
        .order_by(AudioSession.started_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = rows_result.all()

    items = []
    for session, has_transcript in rows:
        items.append(
            AudioSessionListItem(
                id=session.id,
                user_id=session.user_id,
                status=session.status,
                title=session.title,
                started_at=session.started_at,
                ended_at=session.ended_at,
                created_at=session.created_at,
                has_transcript=bool(has_transcript),
            )
        )

    return AudioSessionListOut(total=total, data=items)


@router.get(
    "/sessions/{session_id}/audio",
    summary="Stream the merged audio for a session",
    response_class=None,
)
async def stream_session_audio(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user_media),
    db: AsyncSession = Depends(get_db),
):
    """Stream all audio chunks for a session concatenated as a raw audio stream.

    Chunks are Opus/WebM blobs — the browser's <audio> element handles them
    as a sequential byte stream.  Content-Type matches what the recorder emits.

    Returns 404 when session not found / not owned by the caller.
    Returns 204 when no chunks are stored yet.
    """
    from fastapi.responses import StreamingResponse
    from app.domains.audio import storage as audio_storage

    result = await db.execute(
        select(AudioSession).where(
            AudioSession.id == session_id,
            AudioSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    keys = audio_storage.list_session_chunk_keys(str(session_id))
    if not keys:
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT)

    def _generate():
        for chunk_bytes in audio_storage.stream_session_chunks(str(session_id)):
            yield chunk_bytes

    return StreamingResponse(
        _generate(),
        media_type="audio/webm; codecs=opus",
        headers={
            "Content-Disposition": f'inline; filename="session-{session_id}.webm"',
            "X-Chunk-Count": str(len(keys)),
        },
    )


@router.get(
    "/sessions/{session_id}/audio-stream",
    summary="Stream session audio with HTTP Range support (for seek)",
    response_class=None,
)
async def stream_session_audio_ranged(
    session_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user_media),
    db: AsyncSession = Depends(get_db),
):
    """Range-aware audio stream for the review player seek. (projects-vvw4)

    Collects all chunk bytes, then serves them with proper Content-Range headers
    so the browser <audio> element's currentTime seeking works.

    Access: session owner OR reviewer/rahbar/super_admin.
    """
    from fastapi.responses import Response, StreamingResponse
    from app.domains.audio import storage as audio_storage
    from app.shared.core.rbac import Role

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    sess_result = await db.execute(select(AudioSession).where(AudioSession.id == session_id))
    session = sess_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    is_owner = session.user_id == current_user.id
    is_reviewer = current_user.role in REVIEWER_ROLES
    if not is_owner and not is_reviewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    keys = audio_storage.list_session_chunk_keys(str(session_id))
    if not keys:
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT)

    # Materialize all bytes to support Range requests
    all_bytes = b"".join(audio_storage.stream_session_chunks(str(session_id)))
    total = len(all_bytes)

    range_header = request.headers.get("range")
    if range_header and range_header.startswith("bytes="):
        try:
            parts = range_header[6:].split("-")
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else total - 1
        except (ValueError, IndexError):
            start, end = 0, total - 1

        start = max(0, min(start, total - 1))
        end = max(start, min(end, total - 1))
        chunk_size = end - start + 1

        return Response(
            content=all_bytes[start : end + 1],
            status_code=206,
            media_type="audio/webm; codecs=opus",
            headers={
                "Content-Range": f"bytes {start}-{end}/{total}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
                "Content-Disposition": f'inline; filename="session-{session_id}.webm"',
            },
        )

    return Response(
        content=all_bytes,
        status_code=200,
        media_type="audio/webm; codecs=opus",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(total),
            "Content-Disposition": f'inline; filename="session-{session_id}.webm"',
        },
    )


@router.get(
    "/sessions/{session_id}/audio/download",
    summary="Download merged session audio as MP3 attachment",
    response_class=None,
)
async def download_session_audio(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user_media),
    db: AsyncSession = Depends(get_db),
):
    """Download merged session audio transcoded to MP3.

    Chunks are stored as WebM/Opus segments in MinIO. We pull every chunk
    to a temp dir, concatenate via ffmpeg's concat demuxer, and re-encode
    to MP3 (libmp3lame, 128 kbps). The temp dir is wiped via a background
    task after the response body finishes streaming.

    Access: session owner OR reviewer/rahbar/super_admin.
    """
    import asyncio
    import re
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    from app.domains.audio import storage as audio_storage
    from app.shared.core.rbac import Role

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    sess_result = await db.execute(select(AudioSession).where(AudioSession.id == session_id))
    session = sess_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    is_owner = session.user_id == current_user.id
    is_reviewer = current_user.role in REVIEWER_ROLES
    if not is_owner and not is_reviewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    keys = audio_storage.list_session_chunk_keys(str(session_id))
    if not keys:
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT)

    raw_title = (session.title or "").strip()
    safe_stem = re.sub(r"[^\w\-. ]+", "_", raw_title).strip("._ ") if raw_title else ""
    filename = f"{safe_stem or f'session-{session_id}'}.mp3"

    tmpdir = Path(tempfile.mkdtemp(prefix=f"audio-dl-{session_id}-"))

    def _build_mp3() -> Path:
        parts = audio_storage.download_session_chunks(str(session_id), tmpdir)
        if not parts:
            raise HTTPException(status_code=status.HTTP_204_NO_CONTENT)

        listing = tmpdir / "concat.txt"
        with open(listing, "w") as fh:
            for p in parts:
                fh.write(f"file '{p.as_posix()}'\n")

        mp3_path = tmpdir / "out.mp3"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(listing),
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", "128k",
            str(mp3_path),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=600)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=500, detail="ffmpeg not installed") from exc
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode("utf-8", errors="ignore") if exc.stderr else ""
            logger.warning("ffmpeg mp3 transcode failed: %s", stderr[:400])
            raise HTTPException(status_code=500, detail="Transcode failed")
        return mp3_path

    try:
        mp3_path = await asyncio.to_thread(_build_mp3)
    except Exception:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise

    return FileResponse(
        path=str(mp3_path),
        media_type="audio/mpeg",
        filename=filename,
        background=BackgroundTask(shutil.rmtree, str(tmpdir), True),
    )


@router.get(
    "/sessions/{session_id}/transcript",
    response_model=SessionTranscriptOut,
    summary="Fetch plain-text transcript rows for a session (legacy endpoint)",
    deprecated=True,
)
async def get_session_transcript(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionTranscriptOut:
    """Return transcript rows for the session ordered by creation time.

    Deprecated: prefer GET /sessions/{id}/utterances which returns the
    structured Gemini diarized output.  This endpoint now returns only
    text + created_at (legacy columns word_timestamps, chunk_sequence,
    start_time, end_time dropped in projects-ma43).
    """
    from app.domains.audio.models import AudioTranscript

    # Verify session ownership
    sess_result = await db.execute(
        select(AudioSession).where(
            AudioSession.id == session_id,
            AudioSession.user_id == current_user.id,
        )
    )
    session = sess_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    result = await db.execute(
        select(AudioTranscript)
        .where(AudioTranscript.session_id == session_id)
        .order_by(AudioTranscript.created_at.asc())
    )
    segments = result.scalars().all()

    return SessionTranscriptOut(
        session_id=session_id,
        segments=[TranscriptSegmentOut.model_validate(s) for s in segments],
    )


# ---------------------------------------------------------------------------
# GET /audio/sessions/{id}/utterances — structured transcript (projects-cynn)
# ---------------------------------------------------------------------------

@router.get(
    "/sessions/{session_id}/utterances",
    response_model=SessionUtterancesOut,
    summary="Fetch diarized utterances for a completed session (reviewer)",
)
async def get_session_utterances(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionUtterancesOut:
    """Return the diarized utterance list from the Gemini batch transcript.

    Access rules:
    - Session owner always allowed.
    - Users with role REVIEWER, RAHBAR, or SUPER_ADMIN may access any session.

    Returns 404 when session not found.
    Returns 425 (Too Early) when the session is still PROCESSING.
    Returns 403 when the caller has no access.
    """
    from app.domains.audio.models import AudioTranscript, AudioSessionStatus
    from app.shared.core.rbac import Role

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    sess_result = await db.execute(
        select(AudioSession).where(AudioSession.id == session_id)
    )
    session = sess_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    # Authz
    is_owner = session.user_id == current_user.id
    is_reviewer = current_user.role in REVIEWER_ROLES
    if not is_owner and not is_reviewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # 425 when still in flight
    if session.status in (AudioSessionStatus.RECORDING, AudioSessionStatus.PROCESSING):
        raise HTTPException(
            status_code=425,
            detail=f"Transcript not yet available — session is {session.status.value}",
        )

    # 422 when transcription failed permanently
    if session.status == AudioSessionStatus.ERROR:
        reason = session.error_reason or "unknown"
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Transcription failed: {reason}",
        )

    # Fetch final transcript
    transcript_result = await db.execute(
        select(AudioTranscript).where(
            AudioTranscript.session_id == session_id,
            AudioTranscript.is_final == True,  # noqa: E712
        )
    )
    transcript = transcript_result.scalar_one_or_none()

    if transcript is None or not transcript.utterances:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No utterances available for this session",
        )

    utterances = [
        UtteranceOut(
            idx=i,
            speaker_id=u.get("speaker_id", "Speaker ?"),
            speaker_name=u.get("speaker_name"),
            start_ms=u.get("start_ms", 0),
            end_ms=u.get("end_ms", 0),
            text=u.get("text", ""),
            language=u.get("language"),
        )
        for i, u in enumerate(transcript.utterances)
    ]

    # Build sentiment flag objects (projects-q8ro)
    flags_out: list[SentimentFlagOut] | None = None
    if transcript.flags:
        flags_out = [
            SentimentFlagOut(
                type=f.get("type", "urgent"),
                summary=f.get("summary", ""),
                segment_start_ms=f.get("segment_start_ms"),
                segment_end_ms=f.get("segment_end_ms"),
            )
            for f in transcript.flags
            if isinstance(f, dict)
        ]

    return SessionUtterancesOut(
        session_id=session_id,
        model_name=transcript.model_name,
        language_hint="uz,ru",
        utterances=utterances,
        flags=flags_out,
        action_density=transcript.action_density,
    )


# ---------------------------------------------------------------------------
# AI task candidate review endpoints (projects-bhvq)
# ---------------------------------------------------------------------------

@router.get(
    "/candidates",
    response_model=AiTaskCandidateListOut,
    summary="List AI task candidates pending review",
)
async def list_candidates(
    session_id: uuid.UUID | None = None,
    status: AiTaskCandidateStatus | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateListOut:
    """Return AI-extracted task candidates.

    Access:
    - REVIEWER, RAHBAR, SUPER_ADMIN: see ALL candidates.
    - Other roles: see only their own (created_by=me).

    Filter by session_id or status via query params.  Default: pending_review only.
    """
    from sqlalchemy import func, select
    from app.shared.core.rbac import Role

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}
    effective_status = status if status is not None else AiTaskCandidateStatus.PENDING_REVIEW

    conditions = [AiTaskCandidate.status == effective_status]
    if current_user.role not in REVIEWER_ROLES:
        conditions.append(AiTaskCandidate.created_by == current_user.id)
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
    response_model=AiTaskCandidateOutV2,
    summary="Approve an AI task candidate — creates a real Task row",
)
async def approve_candidate(
    candidate_id: uuid.UUID,
    body: AiTaskCandidateApproveV2,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateOutV2:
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

    # Assignee resolution — explicit assignee_user_id overrides role resolution
    if body.assignee_user_id is not None:
        assignee_ids = [body.assignee_user_id]
    elif candidate.suggested_assignee_id is not None and assignee_role is None:
        # Use the pre-computed suggested assignee when no role override provided
        assignee_ids = [candidate.suggested_assignee_id]
    else:
        assignee_ids = await _resolve_assignees(db, assignee_role, current_user.id)

    # task-flow gate: the reviewer's approved assignees must respect the reviewer's
    # flow policy. Keep the allowed subset, defer the rest to a review flag.
    from app.domains.taskflow import service as flow_service

    assignee_ids, _rejected_assignee_ids = await flow_service.split_assignees(
        db, current_user, assignee_ids
    )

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
    if assignee_ids:
        task.status = TaskStatus.ASSIGNED
    if _rejected_assignee_ids:
        await flow_service.flag_task_for_review(
            db, task, creator=current_user,
            rejected_ids=_rejected_assignee_ids, context="ai_candidate",
        )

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
    return AiTaskCandidateOutV2.model_validate(candidate)


@router.post(
    "/candidates/{candidate_id}/reject",
    response_model=AiTaskCandidateOutV2,
    summary="Reject an AI task candidate — discards it with a reason",
)
async def reject_candidate(
    candidate_id: uuid.UUID,
    body: AiTaskCandidateReject,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiTaskCandidateOutV2:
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

    from app.domains.audit.models import AuditLog as _AuditLog

    candidate.status = AiTaskCandidateStatus.REJECTED
    candidate.reviewed_by = current_user.id
    candidate.reviewed_at = datetime.now(timezone.utc)
    candidate.rejection_reason = body.reason

    db.add(_AuditLog(
        entity_type="ai_candidate",
        entity_id=str(candidate_id),
        action="rejected",
        new_data={
            "reason": body.reason,
            "session_id": str(candidate.session_id) if candidate.session_id else None,
            "title": candidate.title,
        },
        user_id=current_user.id,
        user_email=current_user.email,
    ))

    await db.commit()
    await db.refresh(candidate)

    logger.info(
        "Candidate rejected id=%s reviewer=%s reason=%r",
        candidate_id, current_user.id, body.reason[:80],
    )
    return AiTaskCandidateOutV2.model_validate(candidate)


# ---------------------------------------------------------------------------
# Retry finalize (projects-mtar)
# ---------------------------------------------------------------------------

@router.post(
    "/sessions/{session_id}/retry-finalize",
    response_model=AudioSessionOut,
    summary="Retry finalization for an ERROR session",
)
async def retry_finalize(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionOut:
    """Reset a permanently failed session back to PROCESSING and re-publish
    the finalize signal so the worker picks it up again.

    Access: session owner OR reviewer/rahbar/super_admin (candidate:approve).
    Only allowed when current status is ERROR.
    """
    from app.shared.core.rbac import Role
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings as _settings
    from app.domains.audio.pipeline_run import reset_retry_budget

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    result = await db.execute(select(AudioSession).where(AudioSession.id == session_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    is_owner = session.user_id == current_user.id
    is_reviewer = current_user.role in REVIEWER_ROLES
    if not is_owner and not is_reviewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    if session.status != AudioSessionStatus.ERROR:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session is {session.status.value} — retry only allowed for ERROR sessions",
        )

    previous_error_reason = session.error_reason
    session.status = AudioSessionStatus.PROCESSING
    session.error_reason = None
    await reset_retry_budget(db, session_id)
    await db.commit()
    await db.refresh(session)

    try:
        producer = await get_producer()
        if _settings.BATCH_STT_ENABLED:
            await producer.send_and_wait(
                Topics.AUDIO_SESSION_FINALIZE,
                value={
                    "session_id": str(session_id),
                    "user_id": str(session.user_id),
                    "trigger": "retry",
                },
                key=str(session_id),
            )
        else:
            await producer.send_and_wait(
                Topics.AI_ANALYSIS_REQUESTS,
                value={
                    "session_id": str(session_id),
                    "user_id": str(session.user_id),
                },
                key=str(session_id),
            )
    except Exception as exc:
        logger.error("Kafka retry-finalize publish failed session=%s: %s", session_id, exc)
        # Revert status so user knows to try again
        session.status = AudioSessionStatus.ERROR
        session.error_reason = previous_error_reason
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Event bus unavailable — retry publish failed",
        ) from exc

    logger.info("Retry-finalize triggered session=%s by=%s", session_id, current_user.id)
    return AudioSessionOut.model_validate(session)


# ---------------------------------------------------------------------------
# Meeting analytics (projects-dcea)
# ---------------------------------------------------------------------------

@router.get(
    "/analytics",
    summary="Per-session and aggregate meeting analytics",
)
async def get_meeting_analytics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return analytics stats for the current user's sessions.

    Per-session: duration, candidates extracted, approved tasks, approval rate.
    Aggregate: total sessions, total candidates, total approved, average approval rate.
    """
    from sqlalchemy import func, case
    from app.domains.audio.models import AudioTranscript, AiTaskCandidate, AiTaskCandidateStatus
    from app.domains.tasks.models import Task, TaskStatus

    # Fetch DONE sessions for this user
    sessions_result = await db.execute(
        select(AudioSession)
        .where(
            AudioSession.user_id == current_user.id,
            AudioSession.status == AudioSessionStatus.DONE,
        )
        .order_by(AudioSession.started_at.desc())
        .limit(50)
    )
    sessions = sessions_result.scalars().all()

    if not sessions:
        return {
            "sessions": [],
            "aggregate": {
                "total_sessions": 0,
                "total_candidates": 0,
                "total_approved": 0,
                "avg_approval_rate": 0.0,
            },
        }

    session_ids = [s.id for s in sessions]

    # Count candidates per session
    candidates_q = await db.execute(
        select(
            AiTaskCandidate.session_id,
            func.count().label("total"),
            func.sum(
                case(
                    (AiTaskCandidate.status == AiTaskCandidateStatus.APPROVED, 1),
                    else_=0,
                )
            ).label("approved"),
        )
        .where(AiTaskCandidate.session_id.in_(session_ids))
        .group_by(AiTaskCandidate.session_id)
    )
    candidate_counts = {r.session_id: {"total": r.total, "approved": r.approved or 0}
                        for r in candidates_q}

    session_rows = []
    for s in sessions:
        dur_s = None
        if s.started_at and s.ended_at:
            dur_s = int((s.ended_at - s.started_at).total_seconds())

        cands = candidate_counts.get(s.id, {"total": 0, "approved": 0})
        total_c = cands["total"]
        approved_c = cands["approved"]
        rate = round(approved_c / total_c * 100, 1) if total_c > 0 else 0.0

        session_rows.append({
            "id": str(s.id),
            "title": s.title,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "duration_seconds": dur_s,
            "candidates_extracted": total_c,
            "tasks_approved": approved_c,
            "approval_rate": rate,
        })

    total_c_all = sum(r["candidates_extracted"] for r in session_rows)
    total_a_all = sum(r["tasks_approved"] for r in session_rows)
    avg_rate = round(total_a_all / total_c_all * 100, 1) if total_c_all > 0 else 0.0

    return {
        "sessions": session_rows,
        "aggregate": {
            "total_sessions": len(session_rows),
            "total_candidates": total_c_all,
            "total_approved": total_a_all,
            "avg_approval_rate": avg_rate,
        },
    }


# ---------------------------------------------------------------------------
# Admin org-wide active recording monitor (projects-qw31)
# ---------------------------------------------------------------------------

@router.get(
    "/sessions/admin/active",
    summary="Admin: list all active recording sessions org-wide",
)
async def admin_active_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return all sessions currently in RECORDING status across the organisation.

    Role-gated: RAHBAR and SUPER_ADMIN only.

    Per row: session info, owner (user + department), live duration,
    pending candidate count, and the text of the latest utterance
    (partial transcript feed).
    """
    from datetime import timezone as _tz
    from sqlalchemy import func
    from app.shared.core.rbac import Role
    from app.domains.audio.models import AudioTranscript, AiTaskCandidate
    from app.domains.users.models import User as UserModel
    from app.domains.departments.models import Department
    from app.domains.audio.schemas import (
        ActiveSessionListOut,
        ActiveSessionRow,
        ActiveSessionUserInfo,
    )

    if current_user.role not in (Role.RAHBAR, Role.SUPER_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required (rahbar / super_admin)",
        )

    # Fetch all currently RECORDING sessions with their owner info
    rows_result = await db.execute(
        select(AudioSession, UserModel, Department)
        .join(UserModel, UserModel.id == AudioSession.user_id)
        .outerjoin(Department, Department.id == UserModel.department_id)
        .where(AudioSession.status == AudioSessionStatus.RECORDING)
        .order_by(AudioSession.started_at.asc())
    )
    rows = rows_result.all()

    if not rows:
        return ActiveSessionListOut(total=0, data=[])

    session_ids = [r[0].id for r in rows]

    # Candidate count per session
    cand_q = await db.execute(
        select(AiTaskCandidate.session_id, func.count().label("cnt"))
        .where(AiTaskCandidate.session_id.in_(session_ids))
        .group_by(AiTaskCandidate.session_id)
    )
    cand_counts: dict = {r.session_id: r.cnt for r in cand_q}

    # Latest utterance text per session (from final transcripts)
    latest_utt: dict = {}
    tr_result = await db.execute(
        select(AudioTranscript)
        .where(
            AudioTranscript.session_id.in_(session_ids),
            AudioTranscript.is_final == True,  # noqa: E712
        )
        .order_by(AudioTranscript.created_at.desc())
    )
    for tr in tr_result.scalars():
        if tr.session_id not in latest_utt and tr.utterances:
            last = tr.utterances[-1]
            latest_utt[tr.session_id] = last.get("text") if isinstance(last, dict) else None

    now = datetime.now(tz=_tz.utc)
    data = []
    for session, user, dept in rows:
        started = session.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=_tz.utc)
        duration_s = int((now - started).total_seconds())

        data.append(
            ActiveSessionRow(
                session_id=session.id,
                title=session.title,
                started_at=session.started_at,
                duration_seconds=max(0, duration_s),
                last_heartbeat_at=session.last_heartbeat_at,
                user=ActiveSessionUserInfo(
                    id=user.id,
                    full_name=user.full_name,
                    username=user.username,
                    department_id=user.department_id,
                    department_name=dept.name if dept else None,
                ),
                candidate_count=cand_counts.get(session.id, 0),
                latest_utterance=latest_utt.get(session.id),
            )
        )

    return ActiveSessionListOut(total=len(data), data=data)


# ---------------------------------------------------------------------------
# Pipeline status endpoint (projects-n01j)
# ---------------------------------------------------------------------------

@router.get(
    "/sessions/{session_id}/pipeline-status",
    summary="Get durable pipeline run state for a session (admin/owner)",
)
async def get_pipeline_status(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the PipelineRun record for a session.

    Shows which workflow steps have completed, the current step, retry count,
    and any error reason.  Useful for diagnosing stuck or failed AI pipelines
    without reading Kafka offsets.

    Access: session owner OR REVIEWER/RAHBAR/SUPER_ADMIN.

    Response fields
    ---------------
    run_id          — UUID of the PipelineRun row
    status          — pending | running | completed | failed | retrying
    current_step    — last step attempted (download_chunks | transcribe | ...)
    step_completions — map of completed step → {completed_at, result}
    retry_count     — how many times Kafka has redelivered this session
    error_reason    — last error message (when status=failed|retrying)
    started_at      — when the run was first created
    completed_at    — when the run reached COMPLETED (null until then)
    """
    from app.shared.core.rbac import Role
    from app.domains.audio.models import PipelineRun

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    sess_result = await db.execute(
        select(AudioSession).where(AudioSession.id == session_id)
    )
    session = sess_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    is_owner = session.user_id == current_user.id
    is_reviewer = current_user.role in REVIEWER_ROLES
    if not is_owner and not is_reviewer:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    run_result = await db.execute(
        select(PipelineRun).where(PipelineRun.session_id == session_id)
    )
    run = run_result.scalar_one_or_none()
    if run is None:
        return {
            "session_id": str(session_id),
            "run_id": None,
            "status": "not_started",
            "current_step": None,
            "step_completions": {},
            "retry_count": 0,
            "error_reason": None,
            "started_at": None,
            "completed_at": None,
        }

    return {
        "session_id": str(session_id),
        "run_id": str(run.id),
        "status": run.status.value,
        "current_step": run.current_step,
        "step_completions": run.step_completions or {},
        "retry_count": run.retry_count,
        "error_reason": run.error_reason,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "updated_at": run.updated_at.isoformat() if run.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Meeting template CRUD (projects-asi3)
# ---------------------------------------------------------------------------

@router.get(
    "/templates",
    response_model=MeetingTemplateListOut,
    summary="List recurring meeting templates for the current user",
)
async def list_templates(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingTemplateListOut:
    """Return all meeting templates created by the current user."""
    from app.domains.audio.models import MeetingTemplate

    result = await db.execute(
        select(MeetingTemplate)
        .where(MeetingTemplate.user_id == current_user.id)
        .order_by(MeetingTemplate.created_at.desc())
    )
    templates = result.scalars().all()
    return MeetingTemplateListOut(
        total=len(templates),
        data=[MeetingTemplateOut.model_validate(t) for t in templates],
    )


@router.post(
    "/templates",
    response_model=MeetingTemplateOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a recurring meeting template",
)
async def create_template(
    body: MeetingTemplateCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingTemplateOut:
    """Create a meeting template for context-aware AI extraction.

    Templates store expected participants, agenda structure, and typical task
    types so the AI analysis prompt can be enriched for recurring meetings.
    """
    from app.domains.audio.models import MeetingTemplate

    template = MeetingTemplate(
        user_id=current_user.id,
        name=body.name,
        meeting_type=body.meeting_type,
        expected_participants=body.expected_participants,
        agenda_structure=body.agenda_structure,
        typical_task_types=body.typical_task_types,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)

    logger.info("Meeting template created id=%s user=%s name=%r", template.id, current_user.id, template.name)
    return MeetingTemplateOut.model_validate(template)


@router.delete(
    "/templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a meeting template",
)
async def delete_template(
    template_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a template. Sessions that referenced it will have template_id set to NULL."""
    from app.domains.audio.models import MeetingTemplate

    result = await db.execute(
        select(MeetingTemplate).where(
            MeetingTemplate.id == template_id,
            MeetingTemplate.user_id == current_user.id,
        )
    )
    template = result.scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    await db.delete(template)
    await db.commit()
    logger.info("Meeting template deleted id=%s user=%s", template_id, current_user.id)


@router.patch(
    "/sessions/{session_id}/template",
    response_model=AudioSessionOut,
    summary="Tag or untag a session with a recurring meeting template",
)
async def tag_session_template(
    session_id: uuid.UUID,
    body: SessionTagTemplateBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AudioSessionOut:
    """Set or clear the template_id on an audio session.

    Pass template_id=null to remove the template association.
    Can only be applied while the session is RECORDING or after it ends (any state).
    """
    from app.domains.audio.models import MeetingTemplate

    result = await db.execute(
        select(AudioSession).where(
            AudioSession.id == session_id,
            AudioSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    if body.template_id is not None:
        # Verify template belongs to this user
        tmpl_result = await db.execute(
            select(MeetingTemplate).where(
                MeetingTemplate.id == body.template_id,
                MeetingTemplate.user_id == current_user.id,
            )
        )
        if tmpl_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    session.template_id = body.template_id
    await db.commit()
    await db.refresh(session)

    logger.info(
        "Session template tagged session=%s template=%s user=%s",
        session_id, body.template_id, current_user.id,
    )
    return AudioSessionOut.model_validate(session)


@router.patch(
    "/sessions/{session_id}/speakers",
    response_model=SpeakerMappingOut,
    summary="Map diarized speaker IDs to system users or custom names",
)
async def map_speakers(
    session_id: uuid.UUID,
    body: SpeakerMappingBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakerMappingOut:
    """Write speaker_name into each matching utterance in audio_transcripts.utterances JSONB.

    For each mapping: if user_id provided, fetch User.full_name and use that;
    else fall back to custom_name. Unmapped speaker_ids are left untouched.

    Access (mirrors the candidate-review endpoints):
    - Session OWNER may map their own session.
    - REVIEWER, RAHBAR, SUPER_ADMIN may map ANY session (post-meeting audit role).
    """
    from app.domains.users.models import User as UserModel
    from app.shared.core.rbac import Role

    REVIEWER_ROLES = {Role.REVIEWER, Role.RAHBAR, Role.SUPER_ADMIN}

    # Verify access: owner, or a cross-session reviewer role
    session_conditions = [AudioSession.id == session_id]
    if current_user.role not in REVIEWER_ROLES:
        session_conditions.append(AudioSession.user_id == current_user.id)
    session_result = await db.execute(select(AudioSession).where(*session_conditions))
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    # Fetch final transcript
    tr_result = await db.execute(
        select(AudioTranscript).where(
            AudioTranscript.session_id == session_id,
            AudioTranscript.is_final == True,  # noqa: E712
        )
    )
    transcript = tr_result.scalar_one_or_none()
    if transcript is None or not transcript.utterances:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No transcript found")

    # Build speaker_id → resolved name map
    name_map: dict[str, str | None] = {}
    for item in body.mappings:
        if item.user_id is not None:
            user_result = await db.execute(
                select(UserModel).where(UserModel.id == item.user_id, UserModel.is_active == True)  # noqa: E712
            )
            user = user_result.scalar_one_or_none()
            name_map[item.speaker_id] = user.full_name if user else item.custom_name
        else:
            name_map[item.speaker_id] = item.custom_name or None

    # Patch utterances list in-place
    updated = 0
    new_utterances = []
    for utt in transcript.utterances:
        sid = utt.get("speaker_id")
        if sid in name_map:
            utt = dict(utt)
            utt["speaker_name"] = name_map[sid]
            updated += 1
        new_utterances.append(utt)

    transcript.utterances = new_utterances
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(transcript, "utterances")
    await db.commit()

    logger.info(
        "Speaker mapping applied session=%s updated_utterances=%d user=%s",
        session_id, updated, current_user.id,
    )
    return SpeakerMappingOut(session_id=session_id, updated_utterances=updated)
