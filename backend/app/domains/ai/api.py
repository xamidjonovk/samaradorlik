"""AI agent rules — read-only heuristic analysis endpoints.

TASK_FLOW.md §14 — lightweight rules, no ML:

  GET /ai/risk-tasks              High-risk tasks (deadline < 24h, not IN_REVIEW)
  GET /ai/hidden-blockers         Tasks silently stuck with no activity
  GET /ai/reassignment-suggestions  Executors flagged as overloaded / repeated delays
  GET /ai/prioritized             Tasks sorted by deadline → escalation → priority

All endpoints require TASK_READ permission.  department_id / user_id query
params are optional scope filters.
"""
from __future__ import annotations

import logging
from datetime import timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.ai import service
from app.domains.ai.schemas import (
    HiddenBlockerOut,
    PrioritizedTaskOut,
    ReassignmentSuggestionOut,
    RiskTaskOut,
    VoiceAskOut,
)
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.tasks.models import TaskFlagType
from app.domains.users.models import User
from app.domains.virtual_office import gemini as vo_gemini
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/risk-tasks", response_model=list[RiskTaskOut])
async def list_risk_tasks(
    department_id: Optional[UUID] = Query(None),
    user_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Return tasks whose deadline is within 24 h and status is not IN_REVIEW."""
    tasks = await service.get_high_risk_tasks(
        db, department_id=department_id, user_id=user_id
    )
    now = service._utcnow()
    out = []
    for t in tasks:
        deadline = t.deadline
        if deadline and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        hours = (deadline - now).total_seconds() / 3600 if deadline else 0.0
        out.append(
            RiskTaskOut(
                id=t.id,
                title=t.title,
                status=t.status,
                priority=t.priority,
                deadline=t.deadline,
                department_id=t.department_id,
                created_at=t.created_at,
                updated_at=t.updated_at,
                hours_until_deadline=round(hours, 2),
            )
        )
    return out


@router.get("/hidden-blockers", response_model=list[HiddenBlockerOut])
async def list_hidden_blockers(
    department_id: Optional[UUID] = Query(None),
    user_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Return active tasks with no activity in the last 48 h and no open blocker."""
    tasks = await service.get_hidden_blockers(
        db, department_id=department_id, user_id=user_id
    )
    now = service._utcnow()
    out = []
    for t in tasks:
        updated = t.updated_at
        if updated and updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        hours = (now - updated).total_seconds() / 3600 if updated else 0.0
        out.append(
            HiddenBlockerOut(
                id=t.id,
                title=t.title,
                status=t.status,
                priority=t.priority,
                deadline=t.deadline,
                department_id=t.department_id,
                created_at=t.created_at,
                updated_at=t.updated_at,
                hours_since_update=round(hours, 2),
            )
        )
    return out


@router.get("/reassignment-suggestions", response_model=list[ReassignmentSuggestionOut])
async def list_reassignment_suggestions(
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Return executors who are overloaded or have repeated delays, suggesting reassignment."""
    suggestions = await service.get_reassignment_suggestions(
        db, department_id=department_id
    )
    return [ReassignmentSuggestionOut(**s) for s in suggestions]


@router.get("/prioritized", response_model=list[PrioritizedTaskOut])
async def list_prioritized_tasks(
    user_id: Optional[UUID] = Query(None),
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Return active tasks sorted by deadline proximity, escalation, then priority."""
    tasks = await service.get_prioritized_tasks(
        db, user_id=user_id, department_id=department_id
    )
    out = []
    for t in tasks:
        is_escalated = any(
            f.flag_type == TaskFlagType.ESCALATED and f.resolved_at is None
            for f in (t.flags or [])
        )
        out.append(
            PrioritizedTaskOut(
                id=t.id,
                title=t.title,
                status=t.status,
                priority=t.priority,
                deadline=t.deadline,
                department_id=t.department_id,
                created_at=t.created_at,
                updated_at=t.updated_at,
                is_escalated=is_escalated,
            )
        )
    return out


@router.post("/voice-ask", response_model=VoiceAskOut, status_code=status.HTTP_200_OK)
async def voice_ask(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_READ)),
):
    """Ovozli savolga topshiriqlar ma'lumoti asosida o'zbekcha javob qaytaradi.

    Audio transkripsiya qilinadi, so'ng foydalanuvchi ko'ra oladigan
    topshiriqlar kesimi (kechikkanlar, muddatlar, bo'lim/ijrochi statistikasi)
    LLM ga beriladi. Hech narsa yozilmaydi — endpoint faqat o'qiydi.
    Javob matni brauzerda ovoz bilan o'qiladi.
    """
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Audio bo'sh")

    if len(data) > settings.VOICE_UPLOAD_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Savol juda uzun — qisqaroq aytib qayta urinib ko'ring",
        )

    mime = file.content_type or "audio/webm"

    try:
        transcript = await vo_gemini.transcribe(data, mime)
    except Exception as exc:
        logger.exception("voice-ask: transcribe failed")
        raise HTTPException(status_code=502, detail="Ovozni tahlil qilishda xatolik") from exc

    if not transcript.strip():
        raise HTTPException(status_code=400, detail="Nutq aniqlanmadi")

    try:
        answer = await service.answer_task_question(
            db, user=current_user, question=transcript.strip()
        )
    except vo_gemini.GeminiOutputTooLong as exc:
        logger.warning("voice-ask: Gemini javobi MAX_TOKENS ga tiqildi")
        raise HTTPException(
            status_code=413,
            detail="Savol juda keng — aniqroq savol bering",
        ) from exc
    except Exception as exc:
        logger.exception("voice-ask: answer_task_question failed")
        raise HTTPException(status_code=502, detail="Javob tayyorlashda xatolik") from exc

    return VoiceAskOut(transcript=transcript.strip(), answer=answer)
