"""
WebSocket endpoint for real-time dashboard updates.
Client connects with JWT token as query param.
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.security import verify_token
from app.db.session import AsyncSessionLocal
from app.models.user import User
from app.kafka.consumers.dashboard_ws import register_ws, unregister_ws

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    user_id: str,
    token: str = Query(...),
):
    # Authenticate
    token_user_id = verify_token(token, token_type="access")
    if not token_user_id or token_user_id != user_id:
        await websocket.close(code=4001)
        return

    # Get user dept for dept-scoped broadcasts
    dept_id = None
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            dept_id = str(user.department_id) if user.department_id else None

    await websocket.accept()
    register_ws(user_id, dept_id, websocket)

    try:
        # Keep connection alive — client can send pings
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        unregister_ws(user_id, dept_id, websocket)
