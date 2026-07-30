"""AI task agent worker — bridges ai.task.commands to the live task system.

Consumption model
-----------------
One long-running consumer loop:

  ai_task_agent_consumer()
    Consumes ai.task.commands (output of ai_analysis_worker)
    For each message:
      1. For each extracted task:
         - Resolve assignee_role → active users by role or department name
         - Create task via DB (same as POST /tasks, no HTTP round-trip)
         - Fall back to creator if no matching role users found
      2. For each extracted report:
         - Store as AiMeetingReport in the DB for audit / future display

Input message schema (published by ai_analysis_worker)
-------------------------------------------------------
{
  "session_id": str,
  "transcript_id": str,
  "user_id": str,         # the user who triggered the recording
  "tasks": [
    {
      "title": str,
      "assignee_role": str | null,   # role name or department name
      "deadline": str | null,         # ISO date or relative like "3 days"
      "priority": "low" | "medium" | "high",
      "description": str | null
    }
  ],
  "reports": [
    {
      "type": str,
      "department": str | null,
      "summary": str
    }
  ],
  "raw_json": str
}

Design notes
------------
- All DB writes use a fresh AsyncSession per message to avoid transaction
  pollution between messages.
- assignee_role resolution: first tries exact Role enum match (e.g. "xodim"),
  then falls back to case-insensitive department name match, then falls back
  to the message creator (user_id).
- deadline parsing: ISO 8601 date string → datetime at midnight UTC;
  relative "N days" strings → now + N days. Unparseable → use system default.
- AiMeetingReport is stored in the audio bounded context (same session FK)
  because it belongs to the meeting pipeline, not the KPI reports domain.
- Consumer runs as a standalone async script (scripts/run_ai_task_agent_worker.py).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from celery import shared_task

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Deadline parsing
# ---------------------------------------------------------------------------

_RELATIVE_RE = re.compile(r"^(\d+)\s*days?$", re.IGNORECASE)


def _parse_deadline(raw: str | None) -> datetime | None:
    """Parse ISO date or relative 'N days' string to a UTC-aware datetime.

    Returns None on failure so the caller can fall back to system default.
    """
    if not raw:
        return None
    raw = raw.strip()
    m = _RELATIVE_RE.match(raw)
    if m:
        n = int(m.group(1))
        return datetime.now(timezone.utc) + timedelta(days=n)
    # Try ISO 8601 date (YYYY-MM-DD) or full datetime
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    logger.warning("Cannot parse deadline %r — using system default", raw)
    return None


# ---------------------------------------------------------------------------
# Role / assignee resolution
# ---------------------------------------------------------------------------

_SIMILARITY_THRESHOLD = 0.45
_AMBIGUITY_DELTA = 0.05


async def _resolve_assignees(
    db: Any,
    assignee_role: str | None,
    creator_id: uuid.UUID,
    assignee_name: str | None = None,
    allow_creator_fallback: bool = True,
) -> list[uuid.UUID] | None:
    """Return a list of active user UUIDs for the requested role/department/name.

    Resolution order:
    0. If assignee_name provided → pg_trgm similarity() match on User.full_name.
       Uses same threshold/ambiguity logic as the candidate path. A clear winner
       (score > 0.45, delta > 0.05 from next) is returned immediately.
    1. If assignee_role matches a Role enum value → first active user with
       that role (lowest level = most senior) in any department.
    2. If assignee_role matches a Department.name (case-insensitive) →
       department head, or first active member.
    3. If assignee_role matches neither → pg_trgm word_similarity() match
       against User.role_description / role_description_self (admin- and
       user-authored free text). word_similarity() scores the best-matching
       WINDOW inside the (long) description against the (short) needle, so
       unlike similarity() it isn't penalized by description length. Same
       threshold/ambiguity logic as step 0.
    4. Fall back to creator_id — unless allow_creator_fallback=False, in which
       case return None so the caller can distinguish "nothing resolved" from
       "resolved to the creator". Used by the review-suggestion path, which
       must not silently manufacture a confident-looking suggestion out of a
       pure fallback.
    """
    from sqlalchemy import func, select
    from app.domains.users.models import User
    from app.domains.departments.models import Department
    from app.shared.core.rbac import Role

    # 0. Try speaker name → user fuzzy match (pg_trgm similarity)
    if assignee_name and assignee_name.strip():
        sim_expr = func.similarity(User.full_name, assignee_name.strip())
        rows = (
            await db.execute(
                select(User, sim_expr.label("score"))
                .where(
                    sim_expr > _SIMILARITY_THRESHOLD,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(sim_expr.desc())
                .limit(2)
            )
        ).all()

        if len(rows) == 1:
            logger.info(
                "Name-based assignee resolved: %r → user=%s (score=%.3f)",
                assignee_name, rows[0][0].id, float(rows[0][1]),
            )
            return [rows[0][0].id]
        elif len(rows) >= 2:
            top_score = float(rows[0][1])
            second_score = float(rows[1][1])
            if top_score - second_score > _AMBIGUITY_DELTA:
                logger.info(
                    "Name-based assignee resolved: %r → user=%s (score=%.3f, delta=%.3f)",
                    assignee_name, rows[0][0].id, top_score, top_score - second_score,
                )
                return [rows[0][0].id]
            else:
                logger.info(
                    "Ambiguous trgm match for assignee_name=%r scores=[%.3f, %.3f] "
                    "— falling through to role resolution",
                    assignee_name, top_score, second_score,
                )

    if not assignee_role:
        return [creator_id] if allow_creator_fallback else None

    # 1. Try Role enum match
    normalized = assignee_role.strip().lower()
    role_map = {r.value.lower(): r for r in Role}
    # Also try partial match: "IT" → bolim_boshlighi won't match, but common
    # role aliases used by Claude are mapped explicitly.
    _ROLE_ALIASES: dict[str, str] = {
        "hr": "bolim_boshlighi",
        "it": "bolim_boshlighi",
        "finance": "bolim_boshlighi",
        "moliya": "bolim_boshlighi",
        "rahbar": "rahbar",
        "xodim": "xodim",
        "executor": "xodim",
        "employee": "xodim",
        "head": "bolim_boshlighi",
        "department head": "bolim_boshlighi",
        "bo'lim boshlighi": "bolim_boshlighi",
        "bolim_boshlighi": "bolim_boshlighi",
    }
    role_str = _ROLE_ALIASES.get(normalized) or role_map.get(normalized)
    if role_str:
        try:
            role_enum = Role(role_str)
        except ValueError:
            role_enum = None
        if role_enum:
            row = (
                await db.execute(
                    select(User)
                    .where(User.role == role_enum, User.is_active.is_(True), User.deleted_at.is_(None))
                    .order_by(User.level.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if row:
                return [row.id]

    # 2. Try department name match → prefer head_id, else first active member
    dept_row = (
        await db.execute(
            select(Department).where(
                func.lower(Department.name) == assignee_role.strip().lower()
            )
        )
    ).scalar_one_or_none()
    if dept_row:
        # Department head first
        if dept_row.head_id:
            head = (
                await db.execute(
                    select(User).where(User.id == dept_row.head_id, User.is_active.is_(True), User.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if head:
                return [head.id]
        # Else first active member
        member = (
            await db.execute(
                select(User)
                .where(User.department_id == dept_row.id, User.is_active.is_(True), User.deleted_at.is_(None))
                .order_by(User.level.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if member:
            return [member.id]

    # 3. assignee_role → fuzzy match against the role descriptions. Gemini
    #    emits free text ("moliya bo'limi boshlig'i"), which is often neither a
    #    literal Role enum value nor a Department.name — before this step those
    #    landed on the creator. Same threshold/ambiguity logic as step 0.
    #
    #    Uses word_similarity(), NOT similarity(): similarity() is a whole-
    #    string trigram ratio, so a short spoken role compared against a long
    #    free-text description is penalized in proportion to the description's
    #    length — the richer the description, the worse it scores, making this
    #    step dead code in practice. word_similarity() instead scores the
    #    best-matching WINDOW inside the description, which is length-
    #    insensitive. word_similarity() is ASYMMETRIC — the short needle is the
    #    FIRST argument, the long description is the SECOND
    #    (word_similarity(needle, description)); reversing the order silently
    #    degrades matching back toward similarity()'s behavior.
    if assignee_role and assignee_role.strip():
        needle = assignee_role.strip()
        desc_expr = func.greatest(
            func.word_similarity(needle, func.coalesce(User.role_description, "")),
            func.word_similarity(needle, func.coalesce(User.role_description_self, "")),
        )
        rows = (
            await db.execute(
                select(User, desc_expr.label("score"))
                .where(
                    desc_expr > _SIMILARITY_THRESHOLD,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(desc_expr.desc())
                .limit(2)
            )
        ).all()

        if len(rows) == 1:
            logger.info(
                "Description-based assignee resolved: %r → user=%s (score=%.3f)",
                needle, rows[0][0].id, float(rows[0][1]),
            )
            return [rows[0][0].id]
        if len(rows) >= 2:
            top_score = float(rows[0][1])
            second_score = float(rows[1][1])
            if top_score - second_score > _AMBIGUITY_DELTA:
                logger.info(
                    "Description-based assignee resolved: %r → user=%s (score=%.3f, delta=%.3f)",
                    needle, rows[0][0].id, top_score, top_score - second_score,
                )
                return [rows[0][0].id]
            logger.info(
                "Description match ambiguous for %r (%.3f vs %.3f) — falling back",
                needle, top_score, second_score,
            )

    # 4. Fall back to creator
    if not allow_creator_fallback:
        logger.info(
            "Could not resolve assignee_role=%r — no creator fallback requested, "
            "returning None",
            assignee_role,
        )
        return None
    logger.warning(
        "Could not resolve assignee_role=%r — falling back to creator %s",
        assignee_role,
        creator_id,
    )
    return [creator_id]


# ---------------------------------------------------------------------------
# Core processing
# ---------------------------------------------------------------------------

async def _process_command(msg_value: dict[str, Any]) -> None:
    """Process one ai.task.commands message: create tasks + store reports.

    When settings.AI_TASK_REVIEW_MODE is True, tasks are written to
    ai_task_candidates (pending_review) instead of the live tasks table.
    Reports are always stored immediately — they are read-only audit rows.
    """
    from sqlalchemy import select
    from app.shared.db.session import AsyncSessionLocal
    from app.shared.core.config import settings
    from app.domains.tasks.models import (
        Task,
        TaskAssignee,
        TaskStatus,
        TaskType,
        TaskPriority,
    )
    from app.domains.audio.models import AiMeetingReport, AiTaskCandidate, AiTaskCandidateStatus
    from app.domains.users.models import User
    from app.domains.audit.models import AuditLog

    session_id: str = msg_value.get("session_id", "")
    transcript_id: str = msg_value.get("transcript_id", "")
    user_id_str: str = msg_value.get("user_id", "")
    tasks_data: list[dict] = msg_value.get("tasks", [])
    reports_data: list[dict] = msg_value.get("reports", [])
    flags_data: list[dict] = msg_value.get("flags", [])
    action_density: float | None = msg_value.get("action_density")

    if not user_id_str:
        logger.error("ai.task.commands message missing user_id — skipping")
        return

    try:
        creator_id = uuid.UUID(user_id_str)
    except ValueError:
        logger.error("ai.task.commands message has invalid user_id=%r — skipping", user_id_str)
        return

    if not tasks_data and not reports_data:
        logger.info(
            "ai.task.commands session=%s has no tasks or reports — nothing to do",
            session_id,
        )
        return

    async with AsyncSessionLocal() as db:
        # Verify creator exists in DB
        creator = (
            await db.execute(select(User).where(User.id == creator_id))
        ).scalar_one_or_none()
        if creator is None:
            logger.error(
                "Creator user_id=%s not found in DB session=%s — skipping",
                user_id_str, session_id,
            )
            return

        created_task_ids: list[str] = []

        # ---- Tasks -----------------------------------------------------------
        review_mode = settings.AI_TASK_REVIEW_MODE
        if review_mode:
            logger.info(
                "AI_TASK_REVIEW_MODE=true — writing %d tasks as candidates session=%s",
                len(tasks_data), session_id,
            )

        for idx, task_data in enumerate(tasks_data):
            title = (task_data.get("title") or "").strip()
            if not title:
                logger.warning(
                    "Task at index %d in session=%s has empty title — skipping",
                    idx, session_id,
                )
                continue

            assignee_role = task_data.get("assignee_role")
            deadline_raw = task_data.get("deadline")
            priority_raw = (task_data.get("priority") or "medium").lower()
            description = task_data.get("description")
            # Speaker name extracted by LLM from utterances (projects-fweh).
            # Used for name-based user resolution in both auto-create and review paths.
            assignee_name: str | None = task_data.get("assignee_name")

            if review_mode:
                # --- Review gate: write candidate row, do NOT create live task ---
                # Extract Gemini-batch segment anchors (projects-f21u)
                segment_start_ms: int | None = task_data.get("segment_start_ms")
                segment_end_ms: int | None = task_data.get("segment_end_ms")

                # Anchoring guard: if segment_ms missing, compute from source_utterance_indices
                source_indices: list[int] = task_data.get("source_utterance_indices") or []
                if (segment_start_ms is None or segment_end_ms is None) and source_indices:
                    from app.domains.audio.models import AudioTranscript
                    from sqlalchemy import select as _select
                    if transcript_id:
                        tr = (
                            await db.execute(
                                _select(AudioTranscript).where(
                                    AudioTranscript.id == uuid.UUID(transcript_id)
                                )
                            )
                        ).scalar_one_or_none()
                        if tr and tr.utterances:
                            valid = [
                                tr.utterances[i]
                                for i in source_indices
                                if 0 <= i < len(tr.utterances)
                            ]
                            if valid:
                                if segment_start_ms is None:
                                    segment_start_ms = min(u.get("start_ms", 0) for u in valid)
                                if segment_end_ms is None:
                                    segment_end_ms = max(u.get("end_ms", 0) for u in valid)

                # Fuzzy suggested_assignee_id: pg_trgm similarity() match (projects-rtzs)
                # Replaces ILIKE — picks top match when score > 0.45.
                # If two candidates share the top score within 0.05, leave NULL.
                suggested_assignee_id: uuid.UUID | None = None
                if assignee_name:
                    from app.domains.users.models import User as _User
                    from sqlalchemy import func as _func, text as _text, literal_column
                    _SIMILARITY_THRESHOLD = 0.45
                    _AMBIGUITY_DELTA = 0.05

                    # Use similarity() from pg_trgm; ORDER BY score DESC, LIMIT 2 for
                    # ambiguity check.
                    sim_expr = _func.similarity(_User.full_name, assignee_name.strip())
                    rows = (
                        await db.execute(
                            select(_User, sim_expr.label("score"))
                            .where(
                                sim_expr > _SIMILARITY_THRESHOLD,
                                _User.is_active.is_(True),
                                _User.deleted_at.is_(None),
                            )
                            .order_by(sim_expr.desc())
                            .limit(2)
                        )
                    ).all()

                    if len(rows) == 1:
                        suggested_assignee_id = rows[0][0].id
                    elif len(rows) >= 2:
                        top_score = float(rows[0][1])
                        second_score = float(rows[1][1])
                        if top_score - second_score > _AMBIGUITY_DELTA:
                            # Clear winner — use it
                            suggested_assignee_id = rows[0][0].id
                        else:
                            # Too close — reviewer disambiguates
                            logger.info(
                                "Ambiguous trgm assignee_name=%r scores=[%.3f, %.3f] — leaving null",
                                assignee_name, top_score, second_score,
                            )

                # No confident name-based winner (no assignee_name at all, no
                # match, or ambiguous) → fall back to the same role/department/
                # description resolution used by the auto-create path, so the
                # reviewer still gets a suggestion when assignee_name is absent
                # (exactly the case role_description exists to solve). Call the
                # existing helper rather than re-inlining its logic a third
                # time. allow_creator_fallback=False: a pure "nothing resolved"
                # must stay a NULL suggestion, not silently become the creator
                # — the creator is not a real candidate, just this function's
                # historical last resort for the auto-create path.
                if suggested_assignee_id is None and assignee_role:
                    resolved = await _resolve_assignees(
                        db,
                        assignee_role,
                        creator_id,
                        allow_creator_fallback=False,
                    )
                    if resolved:
                        suggested_assignee_id = resolved[0]

                candidate = AiTaskCandidate(
                    session_id=uuid.UUID(session_id) if session_id else None,
                    transcript_id=uuid.UUID(transcript_id) if transcript_id else None,
                    created_by=creator_id,
                    title=title,
                    description=description,
                    assignee_role=assignee_role,
                    deadline_raw=deadline_raw,
                    priority=priority_raw if priority_raw in ("low", "medium", "high") else "medium",
                    status=AiTaskCandidateStatus.PENDING_REVIEW,
                    segment_start_ms=segment_start_ms,
                    segment_end_ms=segment_end_ms,
                    assignee_name_hint=assignee_name,
                    suggested_assignee_id=suggested_assignee_id,
                )
                db.add(candidate)
                await db.flush()
                created_task_ids.append(f"candidate:{candidate.id}")
                logger.info(
                    "AI task candidate created id=%s title=%r session=%s seg=%s-%s assignee=%s",
                    candidate.id, title, session_id,
                    segment_start_ms, segment_end_ms, assignee_name,
                )
                # Audit trail: record AI task extraction (projects-f8gr)
                from app.domains.audit.models import AuditLog as _AuditLog
                db.add(_AuditLog(
                    entity_type="ai_candidate",
                    entity_id=str(candidate.id),
                    action="extracted",
                    new_data={
                        "session_id": session_id,
                        "transcript_id": transcript_id,
                        "title": title,
                        "assignee_name_hint": assignee_name,
                        "suggested_assignee_id": str(suggested_assignee_id) if suggested_assignee_id else None,
                        "segment_start_ms": segment_start_ms,
                        "segment_end_ms": segment_end_ms,
                        "priority": priority_raw,
                        "deadline_raw": deadline_raw,
                    },
                ))
            else:
                # --- Auto-create: write live Task (original behaviour) ---
                # Resolve priority
                try:
                    priority = TaskPriority(priority_raw)
                except ValueError:
                    priority = TaskPriority.MEDIUM

                # Resolve deadline
                deadline = _parse_deadline(deadline_raw)
                if deadline is None:
                    deadline = datetime.now(timezone.utc) + timedelta(days=settings.DEFAULT_DEADLINE_DAYS)

                # Resolve assignees — name takes priority over role (projects-fweh)
                assignee_ids = await _resolve_assignees(
                    db, assignee_role, creator_id, assignee_name=assignee_name
                )

                # task-flow gate: this background worker auto-assigns on the
                # originator's (creator) behalf. Enforce the creator's flow
                # policy — keep the allowed subset, flag the rest for review.
                from app.domains.taskflow import service as flow_service

                assignee_ids, rejected_ids = await flow_service.split_assignees(
                    db, creator, assignee_ids
                )

                task = Task(
                    title=title,
                    description=description,
                    type=TaskType.SIMPLE,
                    priority=priority,
                    creator_id=creator_id,
                    deadline=deadline,
                    status=TaskStatus.CREATED,
                    tags=["ai_generated"],
                )
                db.add(task)
                await db.flush()  # populate task.id

                for uid in assignee_ids:
                    db.add(TaskAssignee(
                        task_id=task.id,
                        user_id=uid,
                        is_responsible=True,
                        status=TaskStatus.ASSIGNED,
                    ))

                if assignee_ids:
                    task.status = TaskStatus.ASSIGNED
                if rejected_ids:
                    await flow_service.flag_task_for_review(
                        db, task, creator=creator,
                        rejected_ids=rejected_ids, context="ai_worker",
                    )

                db.add(AuditLog(
                    entity_type="task",
                    entity_id=str(task.id),
                    action="ai_created",
                    new_data={
                        "title": title,
                        "assignees": [str(i) for i in assignee_ids],
                        "session_id": session_id,
                        "transcript_id": transcript_id,
                        "assignee_role": assignee_role,
                        "assignee_name_hint": assignee_name,
                    },
                    user_id=creator_id,
                    user_email=creator.email,
                ))

                created_task_ids.append(str(task.id))
                logger.info(
                    "AI task created id=%s title=%r assignees=%s assignee_name=%r session=%s",
                    task.id, title, assignee_ids, assignee_name, session_id,
                )

        # ---- Reports ---------------------------------------------------------
        created_report_ids: list[str] = []
        for report_data in reports_data:
            report = AiMeetingReport(
                session_id=uuid.UUID(session_id) if session_id else None,
                transcript_id=uuid.UUID(transcript_id) if transcript_id else None,
                created_by=creator_id,
                report_type=report_data.get("type", "general"),
                department_name=report_data.get("department"),
                summary=report_data.get("summary", ""),
            )
            db.add(report)
            await db.flush()
            created_report_ids.append(str(report.id))
            logger.info(
                "AI meeting report stored id=%s type=%r session=%s",
                report.id, report.report_type, session_id,
            )

        # ---- Sentiment / urgency flags (projects-q8ro) ----------------------
        # Persist flags and action_density onto the AudioTranscript row so
        # the reviewer UI can surface critical moments without re-listening.
        if transcript_id and (flags_data or action_density is not None):
            from app.domains.audio.models import AudioTranscript as _AudioTranscript
            from sqlalchemy import select as _select

            try:
                tr = (
                    await db.execute(
                        _select(_AudioTranscript).where(
                            _AudioTranscript.id == uuid.UUID(transcript_id)
                        )
                    )
                ).scalar_one_or_none()
                if tr is not None:
                    if flags_data:
                        tr.flags = flags_data
                    if action_density is not None:
                        tr.action_density = action_density
                    logger.info(
                        "Sentiment flags stored transcript=%s flags=%d density=%s",
                        transcript_id,
                        len(flags_data),
                        action_density,
                    )
            except Exception as flag_exc:
                logger.warning(
                    "Failed to store sentiment flags transcript=%s: %s",
                    transcript_id,
                    flag_exc,
                )

        await db.commit()

    action = "candidates staged" if settings.AI_TASK_REVIEW_MODE else "tasks created"
    logger.info(
        "ai.task.commands processed session=%s: %d %s, %d reports stored",
        session_id, len(created_task_ids), action, len(created_report_ids),
    )


# ---------------------------------------------------------------------------
# Consumer loop
# ---------------------------------------------------------------------------

async def _consume_commands_loop() -> None:
    """Blocking Kafka consumer loop for ai.task.commands."""
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "ai.task.commands",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="ai-task-agent-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    logger.info("AI task agent consumer started — listening on ai.task.commands")
    try:
        async for msg in consumer:
            try:
                value = msg.value
                session_id = value.get("session_id", "")
                tasks_count = len(value.get("tasks", []))
                reports_count = len(value.get("reports", []))

                if not tasks_count and not reports_count:
                    logger.debug(
                        "ai.task.commands session=%s has 0 tasks and 0 reports — skipping",
                        session_id,
                    )
                    continue

                logger.info(
                    "Received ai.task.commands session=%s tasks=%d reports=%d",
                    session_id, tasks_count, reports_count,
                )
                await _process_command(value)
            except Exception as exc:
                logger.exception("Unhandled error in ai.task.commands handler: %s", exc)
    finally:
        await consumer.stop()
        logger.info("AI task agent consumer stopped")


def _run(coro):
    """Run a coroutine in a fresh event loop (Celery task context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Celery task entrypoint
# ---------------------------------------------------------------------------

@shared_task(
    name="app.celery.tasks.ai_task_agent_worker.ai_task_agent_consumer",
    bind=True,
    max_retries=0,     # Long-running loop — never auto-retry
    acks_late=False,
)
def ai_task_agent_consumer(self):
    """Long-running Celery task: Kafka consumer for ai.task.commands → task system."""
    logger.info("Starting AI task agent consumer task")
    _run(_consume_commands_loop())
