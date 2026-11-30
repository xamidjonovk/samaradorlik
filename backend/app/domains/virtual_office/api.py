# -*- coding: utf-8 -*-
"""Virtual office FastAPI routeri — /v1/virtual-office/*.

Ruxsatlar: ko'rish uchun `virtual_office:view`, ovoz/chat orqali topshiriq
yaratish uchun `virtual_office:manage`. Auth/RBAC tizimning umumiy mexanizmi
orqali (require_permission).
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import require_permission
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db
from app.shared.storage import put_object

from . import membership, service
from .models import VoSession
from .schemas import (
    ChatRequest,
    DeptStructureOut,
    OfficeOut,
    SessionListItem,
    SessionOut,
)

router = APIRouter(prefix="/virtual-office", tags=["virtual-office"])

_VIEW = require_permission(Permission.VIRTUAL_OFFICE_VIEW)
_MANAGE = require_permission(Permission.VIRTUAL_OFFICE_MANAGE)


# ---------------------------------------------------------------------------
# Ofis tuzilmasi (dinamik a'zolik)
# ---------------------------------------------------------------------------
@router.get("/me", response_model=OfficeOut)
async def my_office(db: AsyncSession = Depends(get_db), user: User = Depends(_VIEW)):
    """Joriy foydalanuvchining virtual ofisi (ega + dinamik a'zolar)."""
    return await membership.get_office(db, user)


@router.get("/department/{dept_id}", response_model=DeptStructureOut)
async def department_structure(
    dept_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(_VIEW)
):
    """Read-only bo'lim tuzilmasi — Raxbar a'zo (bo'lim boshlig'i) ustiga bosganda."""
    data = await membership.get_department_structure(db, dept_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bo'lim topilmadi")
    return data


# ---------------------------------------------------------------------------
# Seans yaratish (ovoz / chat / hujjat) → real Tasklar
# ---------------------------------------------------------------------------
async def _new_session(db: AsyncSession, user: User, source_type: str, **kw) -> VoSession:
    sess = VoSession(creator_id=user.id, source_type=source_type, status="processing", **kw)
    db.add(sess)
    await db.flush()
    return sess


def _serialize(sess: VoSession, tasks: list[dict]) -> dict:
    return {
        "id": str(sess.id),
        "source_type": sess.source_type,
        "status": sess.status,
        "transcript": sess.transcript,
        "summary": sess.summary,
        "error_message": sess.error_message,
        "messages": sess.messages or [],
        "tasks": tasks,
        "created_at": sess.created_at,
    }


@router.post("/sessions/chat", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_chat_session(
    body: ChatRequest, db: AsyncSession = Depends(get_db), user: User = Depends(_MANAGE)
):
    """Chat matnidan topshiriq(lar) yaratish — fonda, poller orqali kuzatiladi."""
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Matn bo'sh")
    members = await membership.assignable_members(db, user)
    if not members:
        raise HTTPException(status_code=409, detail="Ofisda a'zo yo'q — topshiriq belgilab bo'lmaydi")

    sess = await _new_session(db, user, "chat")
    sess.transcript = text
    sess.status = "summarizing"
    await db.commit()
    sess_id, creator_id = sess.id, user.id
    service.spawn(service.run_chat(sess_id, creator_id, text))
    return _serialize(sess, [])


@router.post("/sessions/audio", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_audio_session(
    file: UploadFile = File(...), db: AsyncSession = Depends(get_db), user: User = Depends(_MANAGE)
):
    """Ovozli buyruqdan topshiriq(lar) yaratish (Gemini STT) — fonda ishlaydi."""
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Audio bo'sh")
    # Brauzerdagi 5-daqiqalik chegara faqat UX — bu yerda ham tekshiramiz.
    if len(data) > settings.VOICE_UPLOAD_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Ovoz yozuvi juda uzun — qisqaroq yozib qayta urinib ko'ring",
        )
    members = await membership.assignable_members(db, user)
    if not members:
        raise HTTPException(status_code=409, detail="Ofisda a'zo yo'q")

    mime = file.content_type or "audio/webm"
    sess = await _new_session(db, user, "audio", source_filename=file.filename)
    key = f"vo/{sess.id}/{file.filename or 'audio.webm'}"
    try:
        put_object(key, data, content_type=mime)
        sess.source_key = key
    except Exception as exc:  # noqa: BLE001
        sess.status = "failed"
        sess.error_message = str(exc)[:1000]
        await db.commit()
        return _serialize(sess, [])
    sess.status = "transcribing"
    await db.commit()
    sess_id, creator_id = sess.id, user.id
    service.spawn(service.run_audio(sess_id, creator_id, data, mime))
    return _serialize(sess, [])


@router.post("/sessions/document", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_document_session(
    file: UploadFile = File(...), db: AsyncSession = Depends(get_db), user: User = Depends(_MANAGE)
):
    """PDF hujjatdan topshiriq(lar) yaratish — fonda ishlaydi."""
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Hujjat bo'sh")
    members = await membership.assignable_members(db, user)
    if not members:
        raise HTTPException(status_code=409, detail="Ofisda a'zo yo'q")

    mime = file.content_type or "application/pdf"
    sess = await _new_session(db, user, "document", source_filename=file.filename)
    key = f"vo/{sess.id}/{file.filename or 'doc.pdf'}"
    try:
        put_object(key, data, content_type=mime)
        sess.source_key = key
    except Exception as exc:  # noqa: BLE001
        sess.status = "failed"
        sess.error_message = str(exc)[:1000]
        await db.commit()
        return _serialize(sess, [])
    sess.status = "transcribing"
    await db.commit()
    sess_id, creator_id = sess.id, user.id
    service.spawn(service.run_document(sess_id, creator_id, data))
    return _serialize(sess, [])


# ---------------------------------------------------------------------------
# Tarix
# ---------------------------------------------------------------------------
@router.get("/sessions", response_model=list[SessionListItem])
async def list_sessions(db: AsyncSession = Depends(get_db), user: User = Depends(_VIEW)):
    rows = (
        await db.execute(
            select(VoSession)
            .where(VoSession.creator_id == user.id)
            .order_by(VoSession.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        {
            "id": str(s.id),
            "source_type": s.source_type,
            "status": s.status,
            "summary": s.summary,
            "task_count": len(s.created_task_ids or []),
            "created_at": s.created_at,
        }
        for s in rows
    ]


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(
    session_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(_VIEW)
):
    sess = (
        await db.execute(
            select(VoSession).where(VoSession.id == session_id, VoSession.creator_id == user.id)
        )
    ).scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Seans topilmadi")
    return _serialize(sess, await service.session_tasks(db, sess))
