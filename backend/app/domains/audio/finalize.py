"""Session finalisation orchestration — OpenAI diarization path.

Projects: projects-2per, projects-n01j

Responsibilities
----------------
1. Download all chunks for a session from MinIO.
2. ffmpeg concat (copy) → session.webm
3. ffmpeg re-encode → session.webm (16kbps mono 16kHz Opus)
4. compatibility client transcribes and diarizes with OpenAI
5. UPSERT audio_transcripts row with utterances JSONB, is_final=True
6. Set audio_sessions.status = DONE (or ERROR on _PermanentSTTError)
7. Publish to Topics.AUDIO_TRANSCRIPTS_FINAL

Idempotency: if is_final row already exists for this session, skip
ffmpeg + OpenAI and re-publish to Kafka — handles Kafka redeliveries.

Raises:
    _TransientSTTError — caller (Kafka consumer) must NOT commit offset.
    _PermanentSTTError — permanent failure; mark session ERROR, commit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import pathlib
import random
import re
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

# NOTE: PipelineRun is imported lazily inside finalize_session() to preserve
# test isolation — the audio e2e test loads this module with a stub models
# package that does not include PipelineRun.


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


# Matches ffmpeg silencedetect stderr lines, e.g.:
#   [silencedetect @ 0x...] silence_start: 1.234
#   [silencedetect @ 0x...] silence_end: 5.678 | silence_duration: 4.444
_SILENCE_DURATION_RE = re.compile(r"silence_duration:\s*([0-9.]+)")
_STREAM_DURATION_RE = re.compile(
    r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)"
)


def _probe_silence_ratio(path: pathlib.Path) -> float:
    """Return the fraction of ``path``'s audio that ffmpeg's silencedetect
    filter classifies as silence (0.0 = no silence, 1.0 = fully silent).

    Runs ffmpeg with ``-af silencedetect`` and ``-f null -`` (no output file,
    matching the decode-only pattern used elsewhere in this module) and parses
    ``silence_duration:`` occurrences plus the total stream duration from
    stderr. Mirrors the subprocess invocation style of
    ``_merge_and_encode_opus`` (module, args, timeout, error handling).

    Fails open (returns 0.0 — "not silent") if ffmpeg is missing, times out,
    or its output can't be parsed, so a probe glitch never blocks a real
    transcription from reaching OpenAI.
    """
    from app.shared.core.config import settings

    noise_db = getattr(settings, "AUDIO_SILENCE_NOISE_DB", "-30dB")
    min_dur = getattr(settings, "AUDIO_SILENCE_MIN_DURATION", 0.5)

    cmd = [
        "ffmpeg", "-hide_banner", "-nostats",
        "-i", str(path),
        "-af", f"silencedetect=noise={noise_db}:d={min_dur}",
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=120)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        logger.warning("Silence probe failed to run (%s) — skipping pre-flight check", exc)
        return 0.0

    stderr = (result.stderr or b"").decode("utf-8", errors="ignore")

    dur_match = _STREAM_DURATION_RE.search(stderr)
    if not dur_match:
        logger.warning("Silence probe: could not parse stream duration — skipping pre-flight check")
        return 0.0
    hours, minutes, seconds = dur_match.groups()
    total_duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if total_duration <= 0:
        return 0.0

    silence_total = sum(float(m) for m in _SILENCE_DURATION_RE.findall(stderr))
    ratio = min(silence_total / total_duration, 1.0)
    logger.info(
        "Silence probe path=%s silence_s=%.2f total_s=%.2f ratio=%.3f",
        path, silence_total, total_duration, ratio,
    )
    return ratio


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
    """Synchronous finalize: download, encode, diarize, and return data.

    Returns dict with keys: utterances, model_name, gemini_file_uri, text, chunk_count.

    template_context (optional): dict with keys name, meeting_type,
    expected_participants, agenda_structure, typical_task_types — enriches
    context for recurring meetings (projects-asi3).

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
        session_webm = wd / "session.webm"
        _merge_and_encode_opus(parts, session_webm)

        size = session_webm.stat().st_size
        logger.info(
            "Finalize merged+re-encoded session=%s chunks=%d opus_bytes=%d",
            session_id, len(parts), size,
        )

        # Min-size guard: < 10 000 bytes ≈ < 5 s at 16kbps.
        # Skip the API call for clips too short to contain useful speech.
        # mark the session as failed immediately to save cost.
        _MIN_OPUS_BYTES = 10_000
        if size < _MIN_OPUS_BYTES:
            raise _PermanentSTTError(
                f"audio_too_short: opus_bytes={size} < {_MIN_OPUS_BYTES} "
                f"(session={session_id})"
            )

        # 3. Pre-flight silence check: avoid submitting near-silent audio.
        # Detect this BEFORE spending any API calls and short-circuit straight
        # to ERROR/audio_silent, mirroring the audio_too_short guard above.
        from app.shared.core.config import settings as _settings

        silence_ratio_threshold = getattr(_settings, "AUDIO_SILENCE_RATIO_THRESHOLD", 0.8)
        silence_ratio = _probe_silence_ratio(session_webm)
        if silence_ratio >= silence_ratio_threshold:
            raise _PermanentSTTError(
                f"audio_silent: silence_ratio={silence_ratio:.3f} >= "
                f"{silence_ratio_threshold} (session={session_id})"
            )

        # 4. OpenAI diarized transcription
        from app.domains.audio.gemini_client import transcribe_meeting
        transcription: MeetingTranscription = transcribe_meeting(
            session_webm,
            languages=[_settings.STT_LANGUAGE or "uz"],
            mime_type="audio/webm",
            template_context=template_context,
        )

        # Empty-utterances guard: the provider returned no speech.
        # Do NOT persist as status=done — treat as a failed transcription.
        plain_text = " ".join(u.text.strip() for u in transcription.utterances).strip()
        if not transcription.utterances and not plain_text:
            raise _PermanentSTTError(
                f"openai_empty_response: OpenAI returned 0 utterances and empty "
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

    Crash-safe resume (projects-n01j): a PipelineRun row tracks which steps
    have already completed.  On Kafka redeliver after a crash the worker calls
    this function again and previously-completed steps are skipped — execution
    resumes exactly where it stopped.

    Step 0: idempotency guard — if a final transcript already exists, skip
            ffmpeg + Gemini and re-publish.  Handles Kafka redeliveries where
            the whole pipeline already ran.
    Step 1: DOWNLOAD_CHUNKS — MinIO fetch + ffmpeg concat + re-encode opus.
    Step 2: TRANSCRIBE — Gemini batch STT → utterances JSONB.
    Step 3: ANALYZE — (downstream, via ai.task.commands Kafka topic).
    Step 4: CREATE_TASKS — (downstream, handled by ai_task_agent_worker).

    Steps 3 and 4 execute in separate Celery workers that already have their own
    Kafka consumer loops with manual-commit offset policy; the durable state for
    those steps is covered by the Kafka offset not being committed until they
    complete.  Steps 1–2 are the only ones that do not have that guarantee
    (they are triggered by a single Kafka message without per-step commits),
    hence the checkpoint model here.
    """
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.audio.models import (
        AudioTranscript, AudioSession, AudioSessionStatus,
        PipelineRun,  # lazy — avoids import at module load (test isolation)
    )
    from app.domains.audio.pipeline_run import (
        get_or_create_run,
        step_needed,
        mark_step_done,
        mark_run_completed,
        mark_run_failed,
        mark_run_started,
        get_step_result,
        MAX_AUTO_RETRIES,
        PipelineStep,
    )
    from sqlalchemy import select

    session_uuid = uuid_mod.UUID(session_id)

    # ------------------------------------------------------------------
    # Step 0: idempotency guard — whole pipeline already completed?
    # ------------------------------------------------------------------
    async with AsyncSessionLocal() as db:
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
            await _publish_final(
                session_id=session_id,
                transcript_id=str(existing.id),
                user_id=user_id,
                utterances=existing.utterances or [],
                text=existing.text or "",
            )
        return

    # ------------------------------------------------------------------
    # Acquire / resume PipelineRun (projects-n01j durable workflow state)
    # ------------------------------------------------------------------
    async with AsyncSessionLocal() as db:
        run = await get_or_create_run(db, session_id)
        await mark_run_started(db, run)
        run_id = run.id
        await db.commit()

    # ------------------------------------------------------------------
    # Step 1: DOWNLOAD_CHUNKS — MinIO fetch + ffmpeg concat + re-encode
    # ------------------------------------------------------------------
    template_context: dict | None = None
    data: dict = {}

    async with AsyncSessionLocal() as db:
        run = (await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )).scalar_one()

        if not await step_needed(run, PipelineStep.DOWNLOAD_CHUNKS):
            # Resume: reuse prior result — skip ffmpeg + Gemini re-run
            data = get_step_result(run, PipelineStep.DOWNLOAD_CHUNKS)
            logger.info(
                "Finalize resuming after DOWNLOAD_CHUNKS session=%s run=%s",
                session_id, run_id,
            )
        else:
            # Load template context (only needed when running fresh)
            from app.domains.audio.models import (
                AudioSession as _AudioSession,
                MeetingTemplate as _MeetingTemplate,
            )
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

            try:
                data = await asyncio.to_thread(
                    _run_finalize_sync, session_id, template_context
                )
            except _PermanentSTTError as exc:
                raw = str(exc)
                reason_code = raw.split(":")[0].strip()[:255]
                logger.error(
                    "Permanent finalize failure session=%s reason=%s: %s — marking ERROR",
                    session_id, reason_code, raw,
                )
                await mark_run_failed(db, run, error_reason=reason_code, retrying=False)
                await db.commit()
                await _mark_session_status(
                    session_id, AudioSessionStatus.ERROR, error_reason=reason_code
                )
                raise
            except _TransientSTTError as exc:
                attempt_number = (run.retry_count or 0) + 1
                if attempt_number >= MAX_AUTO_RETRIES:
                    reason = "stt_retry_exhausted"
                    await mark_run_failed(
                        db, run, error_reason=reason, retrying=False
                    )
                    await db.commit()
                    await _mark_session_status(
                        session_id,
                        AudioSessionStatus.ERROR,
                        error_reason=reason,
                    )
                    raise _PermanentSTTError(
                        f"{reason}: {attempt_number} attempts failed: {exc}"
                    ) from exc

                await mark_run_failed(
                    db, run, error_reason=str(exc)[:512], retrying=True
                )
                await db.commit()
                # Persistent retry_count drives exponential backoff across
                # worker restarts; jitter prevents synchronized retry storms.
                exc.retry_after_seconds = min(2 ** attempt_number, 30) + random.uniform(0, 1)
                raise

            # Checkpoint: strip large utterances list from stored result to keep
            # step_completions compact.  The transcript is written in step 2 and
            # re-read from DB by downstream consumers — no need to store twice.
            checkpoint_data = {
                "chunk_count": data.get("chunk_count"),
                "opus_bytes": data.get("opus_bytes"),
                "model_name": data.get("model_name"),
                "gemini_file_uri": data.get("gemini_file_uri"),
                "text_length": len(data.get("text") or ""),
                "utterance_count": len(data.get("utterances") or []),
            }
            await mark_step_done(db, run, PipelineStep.DOWNLOAD_CHUNKS, result=checkpoint_data)
            await db.commit()

    # ------------------------------------------------------------------
    # Step 2: TRANSCRIBE — persist AudioTranscript row
    # ------------------------------------------------------------------
    async with AsyncSessionLocal() as db:
        run = (await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )).scalar_one()

        if not await step_needed(run, PipelineStep.TRANSCRIBE):
            # Resume: find the already-written transcript row
            existing_result = await db.execute(
                select(AudioTranscript).where(
                    AudioTranscript.session_id == session_uuid,
                    AudioTranscript.is_final == True,  # noqa: E712
                )
            )
            transcript_row = existing_result.scalar_one_or_none()
            transcript_id = str(transcript_row.id) if transcript_row else ""
            utterances = transcript_row.utterances or [] if transcript_row else []
            text = transcript_row.text or "" if transcript_row else ""
            logger.info(
                "Finalize resuming after TRANSCRIBE session=%s run=%s transcript=%s",
                session_id, run_id, transcript_id,
            )
        else:
            transcript = AudioTranscript(
                session_id=session_uuid,
                text=data.get("text", ""),
                is_final=True,
                utterances=data.get("utterances", []),
                model_name=data.get("model_name"),
                gemini_file_uri=data.get("gemini_file_uri"),
            )
            db.add(transcript)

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
                    "pipeline_run_id": str(run_id),
                },
            ))

            sess_result = await db.execute(
                select(AudioSession).where(AudioSession.id == session_uuid)
            )
            session_obj = sess_result.scalar_one_or_none()
            if session_obj:
                session_obj.status = AudioSessionStatus.DONE

            await db.flush()
            await db.refresh(transcript)
            transcript_id = str(transcript.id)
            utterances = data.get("utterances", [])
            text = data.get("text", "")

            await mark_step_done(
                db, run, PipelineStep.TRANSCRIBE,
                result={"transcript_id": transcript_id},
            )
            await db.commit()

    logger.info(
        "Finalize complete session=%s transcript=%s utterances=%d run=%s",
        session_id, transcript_id,
        len(utterances), run_id,
    )

    # ------------------------------------------------------------------
    # Mark pipeline run completed (steps 3+4 are async via Kafka)
    # ------------------------------------------------------------------
    async with AsyncSessionLocal() as db:
        run = (await db.execute(
            select(PipelineRun).where(PipelineRun.id == run_id)
        )).scalar_one()
        await mark_run_completed(db, run)
        await db.commit()

    # Publish final transcript event — triggers ai_analysis_worker (step 3)
    # and subsequently ai_task_agent_worker (step 4) via Kafka chain.
    await _publish_final(
        session_id=session_id,
        transcript_id=transcript_id,
        user_id=user_id,
        utterances=utterances,
        text=text,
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
