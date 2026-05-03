"""Tiny WebSocket connection registry used by domain consumers to fan-out
real-time events to connected dashboard clients.

The actual Kafka consumer that reads events and decides who to broadcast to
lives per-domain (e.g. app.domains.tasks.events). This module only owns the
in-memory connection pool + broadcast primitives so any domain can publish.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# WebSocket connection registry: {user_id: set[WebSocket]}
# Keyed by user_id for targeted notifications, by dept_id for dept-scoped
# broadcasts, by task_id for per-task subscription channels (projects-2jnn.3).
_user_connections: dict[str, set] = {}
_dept_connections: dict[str, set] = {}
_task_connections: dict[str, set] = {}


def register_ws(user_id: str, dept_id: str | None, websocket) -> None:
    _user_connections.setdefault(user_id, set()).add(websocket)
    if dept_id:
        _dept_connections.setdefault(dept_id, set()).add(websocket)


def unregister_ws(user_id: str, dept_id: str | None, websocket) -> None:
    _user_connections.get(user_id, set()).discard(websocket)
    if dept_id:
        _dept_connections.get(dept_id, set()).discard(websocket)
    for task_id in list(_task_connections.keys()):
        _task_connections.get(task_id, set()).discard(websocket)


def subscribe_task(task_id: str, websocket) -> None:
    _task_connections.setdefault(task_id, set()).add(websocket)


def unsubscribe_task(task_id: str, websocket) -> None:
    _task_connections.get(task_id, set()).discard(websocket)


async def broadcast_to_user(user_id: str, message: dict) -> None:
    dead = set()
    for ws in _user_connections.get(user_id, set()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    _user_connections.get(user_id, set()).difference_update(dead)


async def broadcast_to_dept(dept_id: str, message: dict) -> None:
    dead = set()
    for ws in _dept_connections.get(dept_id, set()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    _dept_connections.get(dept_id, set()).difference_update(dead)


async def broadcast_to_task(task_id: str, message: dict) -> None:
    dead = set()
    for ws in _task_connections.get(task_id, set()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    _task_connections.get(task_id, set()).difference_update(dead)
