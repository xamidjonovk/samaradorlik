"""Session finalisation orchestration — Gemini batch STT path.

Projects: projects-2per

Responsibilities
----------------
1. Download all chunks for a session from MinIO.
2. ffmpeg concat (copy) → session.webm
3. ffmpeg re-encode → session.opus (16kbps mono 16kHz)
4. gemini_client.transcribe_meeting(session.opus)
5. UPSERT audio_transcripts row with utterances JSONB, is_final=True
6. Set audio_sessions.status = DONE (or ERROR on _PermanentSTTError)
7. Publish to Topics.AUDIO_TRANSCRIPTS_FINAL

Idempotency: if is_final row already exists for this session, skip
ffmpeg + Gemini and re-publish to Kafka — handles Kafka redeliveries.

Raises:
    _TransientSTTError — caller (Kafka consumer) must NOT commit offset.
    _PermanentSTTError — permanent failure; mark session ERROR, commit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import pathlib
import subprocess
import tempfile
import uuid as uuid_mod

logger = logging.getLogger(__name__)

# Re-export sentinels so callers import from one place
from app.domains.audio.gemini_client import (  # noqa: E402
    _TransientSTTError,
    _PermanentSTTError,
    MeetingTranscription,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _merge_and_encode_opus(parts: list[pathlib.Path], out_path: pathlib.Path) -> None:
    """Byte-concat MediaRecorder WebM chunks, then re-encode to Opus.

    Browser ``MediaRecorder`` emits the EBML/Matroska header in chunk 0 only;
    subsequent chunks are raw continuation segments and are NOT standalone
    WebM files. The ffmpeg ``-f concat`` demuxer fails silently on them, and
    the ``concat`` audio filter (multi-input) fails loudly with
    ``EBML header parsing failed`` on chunk 1+.

    The correct flow is: append the chunk bytes in order into a single
    ``.webm`` blob (the first chunk's header now applies to the whole
    stream), then let ffmpeg decode + re-encode to Opus 16kbps mono 16kHz
    in one pass. The stream is non-seekable but decode-only does not need
    seeking.
    """
    if not parts:
        raise _PermanentSTTError("no chunks to merge")

    concat_webm = out_path.with_suffix(".concat.webm")
    with open(concat_webm, "wb") as out_fh:
        for p in parts:
            with open(p, "rb") as in_fh:
                while True:
                    buf = in_fh.read(1 << 20)
                    if not buf:
                        break
                    out_fh.write(buf)

    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(concat_webm),
        "-c:a", "libopus", "-b:a", "16k", "-ac", "1", "-ar", "16000",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=900)
    except FileNotFoundError as exc:
        raise _PermanentSTTError("ffmpeg not installed in worker image") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or b"").decode("utf-8", errors="ignore")
        raise _PermanentSTTError(f"ffmpeg merge+encode failed: {stderr[:400]}") from exc


# ---------------------------------------------------------------------------
# Async publish helper
# ---------------------------------------------------------------------------

async def publish_finalize_signal(session_id: str, trigger: str = "heartbeat_grace") -> None:
    """Publish to audio.session.finalize — used by WS heartbeat grace expiry."""
    from app.shared.kafka.producer import get_producer, Topics
    from datetime import datetime, timezone

    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_SESSION_FINALIZE,
            value={
                "session_id": session_id,
                "trigger": trigger,
                "ended_at": datetime.now(timezone.utc).isoformat(),
            },
            key=session_id,
        )
        logger.info("Finalize signal published session=%s trigger=%s", session_id, trigger)
    except Exception as exc:
        logger.error("Failed to publish finalize signal session=%s: %s", session_id, exc)


# ---------------------------------------------------------------------------
# Core orchestration (sync — call via asyncio.to_thread from consumer)
# ---------------------------------------------------------------------------

def _run_finalize_sync(session_id: str, template_context: dict | None = None) -> dict:
    """Synchronous finalize: download → concat → re-encode → Gemini → return data.

    Returns dict with keys: utterances, model_name, gemini_file_uri, text, chunk_count.

    template_context (optional): dict with keys name, meeting_type,
    expected_participants, agenda_structure, typical_task_types — enriches
    the Gemini transcription prompt for recurring meetings (projects-asi3).

    Raises _PermanentSTTError or _TransientSTTError.
    """
    from app.domains.audio import storage as audio_storage

    with tempfile.TemporaryDirectory(prefix=f"finalize-{session_id}-") as workdir:
        wd = pathlib.Path(workdir)

        # 1. Download chunks
        parts = audio_storage.download_session_chunks(session_id, wd / "parts")
        if not parts:
            raise _PermanentSTTError(f"no chunks in MinIO for session={session_id}")

        # 2. Concat + re-encode in one pass (concat audio filter handles
        #    non-seekable MediaRecorder WebM chunks correctly).
        session_opus = wd / "session.opus"
        _merge_and_encode_opus(parts, session_opus)

        size = session_opus.stat().st_size
        logger.info(
            "Finalize merged+re-encoded session=%s chunks=%d opus_bytes=%d",
            session_id, len(parts), size,
        )

        # Min-size guard: < 10 000 bytes ≈ < 5 s at 16kbps.
        # Gemini returns empty utterances for such clips — skip the API call,
        # mark the session as failed immediately to save cost.
        _MIN_OPUS_BYTES = 10_000
        if size < _MIN_OPUS_BYTES:
            raise _PermanentSTTError(
                f"audio_too_short: opus_bytes={size} < {_MIN_OPUS_BYTES} "
                f"(session={session_id})"
            )

        # 4. Gemini batch transcription
        from app.domains.audio.gemini_client import transcribe_meeting
        transcription: MeetingTranscription = transcribe_meeting(
            session_opus,
            languages=["uz", "ru"],
            mime_type="audio/ogg",
            template_context=template_context,
        )

        # Empty-utterances guard: Gemini returned valid JSON but no speech.
        # Do NOT persist as status=done — treat as a failed transcription.
        plain_text = " ".join(u.text.strip() for u in transcription.utterances).strip()
        if not transcription.utterances and not plain_text:
            raise _PermanentSTTError(
                f"gemini_empty_response: Gemini returned 0 utterances and empty "
                f"text for session={session_id} model={transcription.model_name}"
            )

        return {
            "utterances": [u.model_dump() for u in transcription.utterances],
            "model_name": transcription.model_name,
            "gemini_file_uri": transcription.gemini_file_uri,
            "text": plain_text,
            "chunk_count": len(parts),
        }


# ---------------------------------------------------------------------------
# Main async entry point
# ---------------------------------------------------------------------------

async def finalize_session(session_id: str, user_id: str = "") -> None:
    """Orchestrate finalization for one session.

    Called by the finalize-worker Kafka consumer for each audio.session.finalize
    message.  Also called by the WS heartbeat grace timer.

    Idempotency: if a final transcript already exists, skip ffmpeg + Gemini and
    re-publish to Kafka (handles Kafka redeliveries).
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import get_producer, Topics
    from app.domains.audio.models import (
        AudioTranscript, AudioSession, AudioSessionStatus,
    )
    from sqlalchemy import select
    import json as _json

    session_uuid = uuid_mod.UUID(session_id)

    async with AsyncSessionLocal() as db:
        # Check for existing final transcript (idempotency guard)
        existing_result = await db.execute(
            select(AudioTranscript).where(
                AudioTranscript.session_id == session_uuid,
                AudioTranscript.is_final == True,  # noqa: E712
            )
        )
        existing = existing_result.scalar_one_or_none()

    if existing is not None:
        # If the existing transcript has no utterances and empty text, it is a
        # corrupted result from a prior empty-Gemini-response bug.  Do NOT treat
        # it as a successful idempotent hit — fall through so the caller
        # (normally a Kafka re-delivery or manual replay) can try again.
        # The _PermanentSTTError path in the caller already committed the offset
        # for the original failure, so this branch is only reached on replay.
        if not existing.utterances and not (existing.text or "").strip():
            logger.warning(
                "Finalize idempotent skip session=%s transcript=%s — "
                "existing transcript is empty (prior Gemini bug), NOT re-publishing",
                session_id, existing.id,
            )
        else:
            logger.info(
                "Finalize idempotent skip session=%s transcript=%s — re-publishing",
                session_id, existing.id,
            )
            # Re-publish so downstream consumers (task-extractor) don't miss it
            await _publish_final(
                session_id=session_id,
                transcript_id=str(existing.id),
                user_id=user_id,
                utterances=existing.utterances or [],
                text=existing.text or "",
            )
        return

    # Load template context if session is tagged with a recurring template
    template_context: dict | None = None
    async with AsyncSessionLocal() as db:
        from app.domains.audio.models import AudioSession as _AudioSession, MeetingTemplate as _MeetingTemplate
        sess = (await db.execute(
            select(_AudioSession).where(_AudioSession.id == session_uuid)
        )).scalar_one_or_none()
        if sess and sess.template_id:
            tmpl = (await db.execute(
                select(_MeetingTemplate).where(_MeetingTemplate.id == sess.template_id)
            )).scalar_one_or_none()
            if tmpl:
                template_context = {
                    "name": tmpl.name,
                    "meeting_type": tmpl.meeting_type,
                    "expected_participants": tmpl.expected_participants,
                    "agenda_structure": tmpl.agenda_structure,
                    "typical_task_types": tmpl.typical_task_types,
                }
                logger.info(
                    "Finalize using template=%s (%r) for session=%s",
                    tmpl.id, tmpl.name, session_id,
                )

    # Run the heavy work in a thread (ffmpeg + Gemini are sync/blocking)
    try:
        data = await asyncio.to_thread(_run_finalize_sync, session_id, template_context)
    except _PermanentSTTError as exc:
        # Extract a short reason code from the start of the error message
        # (convention: messages begin with "<reason_code>: ...")
        raw = str(exc)
        reason_code = raw.split(":")[0].strip()[:255]
        logger.error(
            "Permanent finalize failure session=%s reason=%s: %s — marking ERROR",
            session_id, reason_code, raw,
        )
        await _mark_session_status(session_id, AudioSessionStatus.ERROR, error_reason=reason_code)
        raise
    # _TransientSTTError bubbles to consumer → no commit → Kafka redelivers.

    # Persist transcript
    async with AsyncSessionLocal() as db:
        transcript = AudioTranscript(
            session_id=session_uuid,
            text=data["text"],
            is_final=True,
            utterances=data["utterances"],
            model_name=data["model_name"],
            gemini_file_uri=data["gemini_file_uri"],
        )
        db.add(transcript)

        # Audit trail: record AI transcript creation (projects-f8gr)
        from app.domains.audit.models import AuditLog as _AuditLog
        db.add(_AuditLog(
            entity_type="ai_transcript",
            entity_id=session_id,
            action="created",
            new_data={
                "model_name": data.get("model_name"),
                "utterance_count": len(data.get("utterances") or []),
                "chunk_count": data.get("chunk_count"),
                "text_length": len(data.get("text") or ""),
                "gemini_file_uri": data.get("gemini_file_uri"),
            },
        ))

        # Update session status
        sess_result = await db.execute(
            select(AudioSession).where(AudioSession.id == session_uuid)
        )
        session = sess_result.scalar_one_or_none()
        if session:
            session.status = AudioSessionStatus.DONE

        await db.commit()
        await db.refresh(transcript)
        transcript_id = str(transcript.id)

    logger.info(
        "Finalize complete session=%s transcript=%s utterances=%d chunks=%d",
        session_id, transcript_id,
        len(data["utterances"]), data["chunk_count"],
    )

    # Publish final transcript event
    await _publish_final(
        session_id=session_id,
        transcript_id=transcript_id,
        user_id=user_id,
        utterances=data["utterances"],
        text=data["text"],
    )


async def _mark_session_status(
    session_id: str, status, *, error_reason: str | None = None
) -> None:
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.audio.models import AudioSession
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AudioSession).where(AudioSession.id == uuid_mod.UUID(session_id))
        )
        session = result.scalar_one_or_none()
        if session:
            session.status = status
            if error_reason is not None:
                session.error_reason = error_reason
            await db.commit()


async def _publish_final(
    session_id: str,
    transcript_id: str,
    user_id: str,
    utterances: list,
    text: str,
) -> None:
    from app.shared.kafka.producer import get_producer, Topics

    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AUDIO_TRANSCRIPTS_FINAL,
            value={
                "session_id": session_id,
                "transcript_id": transcript_id,
                "user_id": user_id,
                "utterances": utterances,
                "text": text,
            },
            key=session_id,
        )
        logger.info(
            "Published audio.transcripts.final session=%s transcript=%s",
            session_id, transcript_id,
        )
    except Exception as exc:
        logger.error(
            "Kafka final publish failed session=%s transcript=%s: %s",
            session_id, transcript_id, exc,
        )
