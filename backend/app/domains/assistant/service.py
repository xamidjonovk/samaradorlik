# -*- coding: utf-8 -*-
"""Assistant pipeline: raw submission → AI draft → routed task.

Reuse, not reinvention:

* transcription / extraction / task-extraction all call
  `app.domains.virtual_office.gemini` unchanged — same models, same prompts.
* the assignable-member list comes from `virtual_office.membership`, so the AI
  sees exactly the people it already sees in the office flow.
* routing a draft builds a Task through the same task-flow validation the rest
  of the app uses (`taskflow.service.split_assignees`).

Ordering rule: the submission row is committed BEFORE analysis starts, so a
crash, a timeout or a Gemini outage can never lose the hokim's input.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.assistant.models import (
    AssistantDraft,
    AssistantDraftEvent,
    AssistantDraftTask,
    AssistantSubmission,
    AssistantSubmissionFile,
    DraftState,
    DraftTaskState,
    SubmissionStatus,
)
from app.domains.assistant import extraction, resolver
from app.domains.assistant import transcribe as stt
from app.domains.users.models import User
from app.domains.virtual_office import gemini, membership

logger = logging.getLogger(__name__)

# Files the existing AI workflow can actually read. Anything else is stored and
# shown to the reviewer, but not fed to the model — writing a new multimodal
# prompt was explicitly out of scope.
_AI_READABLE_TYPES = ("application/pdf",)


def record_event(
    db: AsyncSession,
    draft: AssistantDraft,
    *,
    to_state: str,
    actor_id: uuid.UUID | None,
    from_state: str | None = None,
    note: str | None = None,
) -> None:
    """Append a transition to the immutable draft log."""
    db.add(
        AssistantDraftEvent(
            draft_id=draft.id,
            actor_id=actor_id,
            from_state=from_state,
            to_state=to_state,
            note=note,
        )
    )


async def _assignable(db: AsyncSession, creator: User) -> list[User]:
    return await membership.assignable_members(db, creator)


def _member_payload(members: list[User], dept_names: dict) -> list[dict]:
    return [
        {
            "id": str(m.id),
            "full_name": m.full_name,
            "role": m.role.value if hasattr(m.role, "value") else str(m.role),
            "level": m.level,
            "department_name": dept_names.get(m.department_id),
        }
        for m in members
    ]


async def _build_source_text(
    db: AsyncSession, sub: AssistantSubmission
) -> tuple[str, bool]:
    """Everything the AI should read, plus whether it came from a document.

    Order: typed note first (the hokim's own words), then the transcript, then
    text extracted from readable attachments.
    """
    parts: list[str] = []
    from_document = False

    if sub.text_input:
        parts.append(sub.text_input.strip())

    if sub.audio_key and not sub.transcript:
        # Audio arrived but was not transcribed yet (upload path stores bytes).
        pass
    if sub.transcript:
        parts.append(sub.transcript.strip())

    files = (
        await db.execute(
            select(AssistantSubmissionFile).where(
                AssistantSubmissionFile.submission_id == sub.id
            )
        )
    ).scalars().all()

    for f in files:
        if f.content_type not in _AI_READABLE_TYPES:
            continue
        try:
            from app.shared.storage import get_object_stream

            resp = get_object_stream(f.storage_key)
            try:
                data = resp.read()
            finally:
                resp.close()
                resp.release_conn()
            text = await asyncio.get_event_loop().run_in_executor(
                None, gemini.extract_pdf_text, data
            )
            if text and text.strip():
                parts.append(f"[{f.filename}]\n{text.strip()}")
                from_document = True
        except Exception:  # noqa: BLE001 — one unreadable file must not kill the run
            logger.exception("assistant: pdf extraction failed for %s", f.storage_key)

    return "\n\n".join(p for p in parts if p), from_document


def _looks_like_stt_prompt(text: str) -> bool:
    """True when the model echoed its own instruction instead of transcribing.

    Gemini is handed `_STT_PROMPT` as a content part alongside the audio. When
    the recording carries nothing it can recognise, the most probable
    continuation it produces is that very instruction — which then gets stored
    and shown to the hokim as their own words. A government user reading the
    system's internal instruction in place of their speech destroys trust in
    the feature, so the echo is caught here and treated as "not recognised".

    Deliberately checked on THIS side rather than in
    `virtual_office/gemini.py`: that module also serves the meetings pipeline
    and stays untouched.
    """
    candidate = " ".join(text.split()).strip().strip('"').strip("'").casefold()
    if not candidate:
        return True
    prompt = " ".join(gemini._STT_PROMPT.split()).casefold()
    if candidate == prompt:
        return True
    # A wrapped echo ("Matn: <prompt>") — the prompt still dominates the reply.
    if prompt in candidate and len(candidate) <= len(prompt) * 2:
        return True
    # A TRUNCATED echo — the model returned only the tail of the instruction
    # ("Faqat aytilgan matnni so'zma-so'z qaytaring, ..."). Observed in
    # practice, and the two checks above miss it because the reply is a
    # SUBSTRING of the prompt rather than the other way round. Anything long
    # enough to be meaningful that is still contained in the instruction is an
    # echo, not speech.
    return len(candidate) >= 20 and candidate in prompt


async def transcribe_audio(audio: bytes, mime: str) -> str:
    """Same STT entry point the Ovoz buyruq flow uses.

    Returns an empty string when the model gave nothing usable — the caller
    treats that as "audio not recognised", never as a transcript.
    """
    text = await stt.transcribe(audio, mime_type=mime)
    if _looks_like_stt_prompt(text or ""):
        logger.warning("assistant: STT returned its own prompt — discarding")
        return ""
    return text


async def analyze_submission(
    db: AsyncSession, submission_id: uuid.UUID, creator_id: uuid.UUID
) -> None:
    """Run the existing AI workflow over a stored submission and fill its draft.

    Never raises: a failure lands as `Xatolik` on both the submission and the
    draft, with the original intact and a retry available.
    """
    sub = (
        await db.execute(
            select(AssistantSubmission).where(AssistantSubmission.id == submission_id)
        )
    ).scalar_one_or_none()
    if sub is None:
        return

    draft = (
        await db.execute(
            select(AssistantDraft).where(AssistantDraft.submission_id == submission_id)
        )
    ).scalar_one_or_none()
    if draft is None:
        return

    creator = (
        await db.execute(select(User).where(User.id == creator_id))
    ).scalar_one_or_none()
    if creator is None:
        await _fail(db, sub, draft, "Yuboruvchi topilmadi")
        return

    # Yangi submit endpoint bu holatni queue'ga qo'yishdan oldin belgilaydi,
    # retry endpoint esa FAILED/EDITING holatdan shu yerga kiradi. Birinchi
    # holatda ikkinchi ANALYZING event yozmaymiz.
    if draft.state != DraftState.ANALYZING.value:
        previous_state = draft.state
        sub.status = SubmissionStatus.ANALYZING.value
        draft.state = DraftState.ANALYZING.value
        record_event(
            db,
            draft,
            to_state=DraftState.ANALYZING.value,
            from_state=previous_state,
            actor_id=None,
        )
        await db.commit()

    try:
        source_text, is_document = await _build_source_text(db, sub)
        if not source_text.strip():
            await _fail(
                db, sub, draft,
                "Tahlil uchun matn topilmadi. Ovoz tanilmagan yoki fayl o'qilmadi.",
            )
            return

        members = await _assignable(db, creator)
        if not members:
            await _fail(db, sub, draft, "Ofisda topshiriq beriladigan xodim yo'q")
            return

        dept_ids = {m.department_id for m in members if m.department_id}
        dept_names = await membership._dept_name_map(db, dept_ids)
        scope = "top" if membership._is_top(creator) else "department"
        payload = _member_payload(members, dept_names)

        # The assistant's own extraction (`assistant.extraction`), not the
        # office prompt: it lets the model answer "I could not tell who" with a
        # null `member_id` instead of being pushed onto an arbitrary employee.
        # `virtual_office.gemini` is untouched and still serves the meetings
        # pipeline exactly as before.
        result = await extraction.extract_tasks(
            source_text,
            payload,
            scope=scope,
            is_document=is_document and not sub.transcript and not sub.text_input,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("assistant: analysis failed for submission %s", submission_id)
        await _fail(db, sub, draft, str(exc)[:1000])
        return

    tasks = result.get("tasks") or []
    summary = result.get("summary") or ""

    # Second opinion on every proposed executor: an id the model invented, or
    # one that is not actually assignable, is dropped rather than routed to.
    for t in tasks:
        user_id, level = resolver.resolve_executor(
            member_id=t.get("member_id"),
            mention=t.get("member_mention"),
            confidence=t.get("confidence"),
            members=payload,
        )
        t["_resolved_id"] = user_id
        t["_resolved_confidence"] = level
        t["_prefill"] = resolver.should_prefill(user_id, level)

    suggested: list[str] = []
    for t in tasks:
        mid = t.get("_resolved_id") if t.get("_prefill") else None
        if mid and mid not in suggested:
            suggested.append(mid)

    # One submission may carry instructions for several executors — every
    # extracted task becomes its own editable, independently routable row.
    # A re-analysis replaces only rows nobody has routed yet.
    await _replace_pending_task_rows(db, draft, tasks)

    first: dict[str, Any] = tasks[0] if tasks else {}
    # The single-task columns stay filled with the first task so that every
    # existing consumer of `assistant_drafts` keeps working unchanged. When
    # NOTHING was extracted they stay empty: an AI failure message is not a
    # task, and writing one into `title` would fabricate work that was never
    # assigned.
    draft.title = (first.get("title") or "").strip()[:500] or None
    draft.description = first.get("description") or None
    draft.suggested_assignee_ids = suggested
    draft.priority = _normalise_priority(first.get("priority"))
    draft.deadline = _parse_deadline(first.get("deadline"))
    draft.ai_fields = {
        "summary": summary,
        "tasks": tasks,
        "source_chars": len(source_text),
        # Read by the UI to show the calm "no task identified" empty state.
        "no_tasks": not tasks,
    }
    draft.state = DraftState.EDITING.value
    record_event(
        db, draft, to_state=DraftState.EDITING.value,
        from_state=DraftState.ANALYZING.value, actor_id=None,
        note=(
            f"AI tahlili yakunlandi — {len(tasks)} ta topshiriq"
            if tasks
            else "AI tahlili yakunlandi — topshiriq aniqlanmadi"
        ),
    )

    sub.transcript = sub.transcript or (source_text if not sub.text_input else sub.transcript)
    sub.status = SubmissionStatus.ANALYZED.value
    await db.commit()


# ---------------------------------------------------------------------------
# Task rows
# ---------------------------------------------------------------------------
def _task_row_from_ai(draft_id: uuid.UUID, position: int, raw: dict) -> AssistantDraftTask:
    """Build one task row, pre-filling the executor only when it is certain.

    `_prefill` is set by `resolve_executor` / `should_prefill`: a name the hokim
    said that maps to exactly one assignable employee. Everything weaker —
    two possible people, a department guess, nobody named at all — leaves
    `assignee_ids` empty so the reviewer is asked rather than misled.
    """
    prefill = bool(raw.get("_prefill"))
    resolved = str(raw.get("_resolved_id") or "").strip()
    mention = (raw.get("member_mention") or "").strip() or None

    return AssistantDraftTask(
        draft_id=draft_id,
        position=position,
        title=(raw.get("title") or "").strip()[:500] or None,
        description=raw.get("description") or None,
        assignee_ids=[resolved] if (prefill and resolved) else [],
        deadline=_parse_deadline(raw.get("due_date") or raw.get("deadline")),
        priority=_normalise_priority(raw.get("priority")),
        state=DraftTaskState.EDITING.value,
        ai_fields=raw,
        version=1,
        suggested_by_ai=prefill,
        ai_mention=mention[:300] if mention else None,
        ai_confidence=(raw.get("_resolved_confidence") or raw.get("confidence") or None),
    )


async def _replace_pending_task_rows(
    db: AsyncSession, draft: AssistantDraft, tasks: list[dict]
) -> None:
    """Write the freshly extracted tasks as child rows.

    Rows already routed to an executor are left alone — a re-analysis must
    never orphan a task that is being worked on. Pending rows from a previous
    run are dropped, since the new extraction supersedes them.
    """
    existing = (
        await db.execute(
            select(AssistantDraftTask).where(AssistantDraftTask.draft_id == draft.id)
        )
    ).scalars().all()

    kept = [r for r in existing if r.state == DraftTaskState.ROUTED.value]
    for row in existing:
        if row.state != DraftTaskState.ROUTED.value:
            await db.delete(row)

    start = max((r.position for r in kept), default=-1) + 1
    for offset, raw in enumerate(tasks):
        db.add(_task_row_from_ai(draft.id, start + offset, raw))


async def ensure_task_rows(
    db: AsyncSession, draft: AssistantDraft
) -> list[AssistantDraftTask]:
    """Return the group's task rows. READ-ONLY — never writes.

    This used to materialise legacy drafts lazily, on read. That turned every
    page view into a write: opening `Topshiriq tahlili` created rows, which
    raised the pending count, so the sidebar showed 3 before the click and 4
    after it. A counter that moves because somebody looked at a screen is a
    defect, not a race.

    Drafts predating the child table are now materialised once, by migration
    `ac1c000assist03`, so there is nothing left to do here.

    The name is kept so every existing caller keeps working unchanged.
    """
    rows = (
        await db.execute(
            select(AssistantDraftTask)
            .where(AssistantDraftTask.draft_id == draft.id)
            .order_by(AssistantDraftTask.position, AssistantDraftTask.created_at)
        )
    ).scalars().all()
    return list(rows)


def sync_draft_head(draft: AssistantDraft, rows: list[AssistantDraftTask]) -> None:
    """Keep the legacy single-task columns pointing at the first live row.

    Existing consumers read `assistant_drafts.title` / `.description`; they
    must keep seeing something sensible after the reviewer edits or deletes
    rows in the new UI.
    """
    live = [r for r in rows if r.state != DraftTaskState.DELETED.value]
    if not live:
        return
    head = live[0]
    draft.title = head.title
    draft.description = head.description
    draft.deadline = head.deadline
    draft.priority = head.priority or "medium"
    draft.suggested_assignee_ids = [str(i) for i in (head.assignee_ids or [])]
    if all(r.state == DraftTaskState.ROUTED.value for r in live):
        draft.state = DraftState.ROUTED.value
        draft.routed_task_id = head.routed_task_id


async def _fail(
    db: AsyncSession,
    sub: AssistantSubmission,
    draft: AssistantDraft,
    message: str,
) -> None:
    sub.status = SubmissionStatus.FAILED.value
    sub.error_message = message
    prev = draft.state
    draft.state = DraftState.FAILED.value
    draft.error_message = message
    record_event(
        db, draft, to_state=DraftState.FAILED.value, from_state=prev,
        actor_id=None, note=message[:500],
    )
    await db.commit()


def _normalise_priority(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in ("high", "yuqori", "urgent"):
        return "high"
    if raw in ("low", "past"):
        return "low"
    return "medium"


def _parse_deadline(value: Any) -> datetime | None:
    """Accept the bare `YYYY-MM-DD` the prompt returns; ignore anything odd."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        if len(raw) == 10:
            dt = datetime.fromisoformat(raw)
            return dt.replace(hour=18, minute=0, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
