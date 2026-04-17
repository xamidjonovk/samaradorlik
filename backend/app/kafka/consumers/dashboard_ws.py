"""
Kafka consumer: broadcasts real-time events to WebSocket clients.
Runs as a background task in FastAPI lifespan.
"""
import json
import asyncio
import logging
from aiokafka import AIOKafkaConsumer

from app.core.config import settings
from app.kafka.producer import Topics

logger = logging.getLogger(__name__)

# WebSocket connection registry: {user_id: set[WebSocket]}
# Keyed by user_id for targeted notifications
# Also keyed by dept_id for department-scoped broadcasts
_user_connections: dict[str, set] = {}
_dept_connections: dict[str, set] = {}


def register_ws(user_id: str, dept_id: str | None, websocket):
    _user_connections.setdefault(user_id, set()).add(websocket)
    if dept_id:
        _dept_connections.setdefault(dept_id, set()).add(websocket)


def unregister_ws(user_id: str, dept_id: str | None, websocket):
    _user_connections.get(user_id, set()).discard(websocket)
    if dept_id:
        _dept_connections.get(dept_id, set()).discard(websocket)


async def broadcast_to_user(user_id: str, message: dict):
    dead = set()
    for ws in _user_connections.get(user_id, set()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    _user_connections.get(user_id, set()).difference_update(dead)


async def broadcast_to_dept(dept_id: str, message: dict):
    dead = set()
    for ws in _dept_connections.get(dept_id, set()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    _dept_connections.get(dept_id, set()).difference_update(dead)


async def run_dashboard_consumer():
    """Consume task/blocker events and push to connected WS clients."""
    topics = [
        Topics.TASK_STATUS_CHANGED,
        Topics.TASK_OVERDUE,
        Topics.BLOCKER_CREATED,
        Topics.BLOCKER_RESOLVED,
        Topics.TASK_CREATED,
        Topics.SCORE_UPDATE,
    ]

    consumer = AIOKafkaConsumer(
        *topics,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=f"{settings.KAFKA_CONSUMER_GROUP}-dashboard",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="latest",
    )

    await consumer.start()
    logger.info("Dashboard WS consumer started")

    try:
        async for msg in consumer:
            event = {
                "event": msg.topic,
                "data": msg.value,
            }
            dept_id = msg.value.get("dept_id")

            if dept_id:
                await broadcast_to_dept(dept_id, event)

            # Targeted user notifications
            for uid in msg.value.get("assignee_ids", []):
                await broadcast_to_user(uid, event)

            creator_id = msg.value.get("creator_id")
            if creator_id:
                await broadcast_to_user(creator_id, event)

    except asyncio.CancelledError:
        logger.info("Dashboard WS consumer stopping")
    finally:
        await consumer.stop()
