# DDD migration shim — canonical home is app.shared.kafka.producer.
from app.shared.kafka.producer import *  # noqa: F401,F403
from app.shared.kafka.producer import (  # noqa: F401
    Topics,
    get_producer,
    publish,
    publish_blocker_created,
    publish_blocker_resolved,
    publish_notification,
    publish_score_update,
    publish_task_created,
    publish_task_status_changed,
    stop_producer,
)

__all__ = [
    "Topics",
    "get_producer",
    "publish",
    "publish_blocker_created",
    "publish_blocker_resolved",
    "publish_notification",
    "publish_score_update",
    "publish_task_created",
    "publish_task_status_changed",
    "stop_producer",
]
