"""
WebSocket endpoint for real-time dashboard updates.
Client connects with JWT token as query param.

Per-task subscription (projects-2jnn.3): clients send
`{"action": "subscribe_task", "task_id": "..."}` after connect to receive
comment.created/updated/deleted fan-out for that task. Server enforces the
same authz as the comment-list endpoint (super admin, task creator, or
assignee). Unknown text/JSON is ignored — keeps the legacy "ping" keepalive
working.
"""
import json
import logging
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.domains.tasks.models import Task, TaskAssignee
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.core.security import verify_token
from app.shared.db.session import AsyncSessionLocal
from app.shared.kafka.ws_client import (
    register_ws,
    subscribe_task,
    unregister_ws,
    unsubscribe_task,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


async def _can_view_task(db, task_id_str: str, user: User) -> bool:
    """Mirror of tasks.api._can_access_task_comments — duplicated to avoid
    a circular import from a shared low-level layer into the tasks domain
    API module. Keep in sync with that function."""
    if user.role == Role.SUPER_ADMIN:
        return True
    try:
        tid = uuid.UUID(task_id_str)
    except (ValueError, AttributeError):
        return False
    task = await db.get(Task, tid)
    if not task:
        return False
    if task.creator_id == user.id:
        return True
    res = await db.execute(
        select(TaskAssignee).where(
            TaskAssignee.task_id == tid,
            TaskAssignee.user_id == user.id,
        )
    )
    return res.scalar_one_or_none() is not None


@router.websocket("/ws/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    user_id: str,
    token: str = Query(...),
):
    token_user_id = verify_token(token, token_type="access")
    if not token_user_id or token_user_id != user_id:
        await websocket.close(code=4001)
        return

    user: User | None = None
    dept_id: str | None = None
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            dept_id = str(user.department_id) if user.department_id else None

    if user is None:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    register_ws(user_id, dept_id, websocket)
    task_subs: set[str] = set()

    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
                continue

            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                continue
            if not isinstance(msg, dict):
                continue
            action = msg.get("action")
            task_id = msg.get("task_id")
            if not isinstance(task_id, str) or not task_id:
                continue

            if action == "subscribe_task":
                async with AsyncSessionLocal() as db:
                    if not await _can_view_task(db, task_id, user):
                        await websocket.send_json({
                            "event": "subscribe_task.denied",
                            "data": {"task_id": task_id},
                        })
                        continue
                subscribe_task(task_id, websocket)
                task_subs.add(task_id)
                await websocket.send_json({
                    "event": "subscribe_task.ok",
                    "data": {"task_id": task_id},
                })
            elif action == "unsubscribe_task":
                unsubscribe_task(task_id, websocket)
                task_subs.discard(task_id)
                await websocket.send_json({
                    "event": "unsubscribe_task.ok",
                    "data": {"task_id": task_id},
                })
    except WebSocketDisconnect:
        pass
    finally:
        for tid in task_subs:
            unsubscribe_task(tid, websocket)
        unregister_ws(user_id, dept_id, websocket)


# ---------------------------------------------------------------------------
# WS /ws/meeting/{session_id} — meeting heartbeat channel (projects-xqyx)
# ---------------------------------------------------------------------------

@router.websocket("/ws/meeting/{session_id}")
async def meeting_heartbeat_ws(
    websocket: WebSocket,
    session_id: str,
    token: str = Query(...),
):
    """Session-scoped heartbeat channel for the Gemini batch flow.

    Browser sends "ping" every 10s while recording.
    - Server responds "pong" and updates audio_sessions.last_heartbeat_at.
    - On disconnect: starts grace timer (default 120s).
    - Reconnect with same session_id: cancels existing grace timer.
    - Grace expiry: publishes audio.session.finalize with trigger=heartbeat_grace.
    """
    from datetime import datetime, timezone
    from sqlalchemy import select, update
    from app.domains.audio.models import AudioSession, AudioSessionStatus
    from app.domains.audio.ws_heartbeat import start_grace_timer, cancel_grace_timer

    # Auth: verify bearer token
    token_user_id = verify_token(token, token_type="access")
    if not token_user_id:
        await websocket.close(code=4001)
        return

    # Validate session ownership and state
    try:
        session_uuid = uuid.UUID(session_id)
    except (ValueError, AttributeError):
        await websocket.close(code=4003)
        return

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AudioSession).where(AudioSession.id == session_uuid)
        )
        session = result.scalar_one_or_none()

    if session is None:
        await websocket.close(code=4004)
        return
    if str(session.user_id) != token_user_id:
        await websocket.close(code=4003)
        return
    if session.status != AudioSessionStatus.RECORDING:
        await websocket.close(code=4005)
        return

    # Cancel any existing grace timer (reconnect case)
    cancel_grace_timer(session_id)

    await websocket.accept()
    grace = session.heartbeat_grace_seconds or 120
    logger.info(
        "Meeting heartbeat WS connected session=%s user=%s grace=%ds",
        session_id, token_user_id, grace,
    )

    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                # Update last_heartbeat_at in DB
                async with AsyncSessionLocal() as db:
                    await db.execute(
                        update(AudioSession)
                        .where(AudioSession.id == session_uuid)
                        .values(last_heartbeat_at=datetime.now(timezone.utc))
                    )
                    await db.commit()
                await websocket.send_text("pong")

    except WebSocketDisconnect:
        logger.info(
            "Meeting heartbeat WS disconnected session=%s — starting grace timer (%ds)",
            session_id, grace,
        )
        start_grace_timer(session_id, grace)
    except Exception as exc:
        logger.error(
            "Meeting heartbeat WS error session=%s: %s — starting grace timer",
            session_id, exc,
        )
        start_grace_timer(session_id, grace)
