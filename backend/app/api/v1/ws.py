"""
WebSocket endpoint for real-time dashboard updates.
Client connects with JWT token as query param.
"""
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.domains.users.models import User
from app.shared.core.security import verify_token
from app.shared.db.session import AsyncSessionLocal
from app.shared.kafka.ws_client import register_ws, unregister_ws

router = APIRouter(tags=["websocket"])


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

    dept_id = None
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            dept_id = str(user.department_id) if user.department_id else None

    await websocket.accept()
    register_ws(user_id, dept_id, websocket)

    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        unregister_ws(user_id, dept_id, websocket)
