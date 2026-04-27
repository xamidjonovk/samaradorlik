# DDD migration shim — connection registry moved to app.shared.kafka.ws_client;
# the fan-out consumer now lives at app.domains.tasks.events.run_dashboard_consumer.
from app.domains.tasks.events import run_dashboard_consumer  # noqa: F401
from app.shared.kafka.ws_client import (  # noqa: F401
    broadcast_to_dept,
    broadcast_to_user,
    register_ws,
    unregister_ws,
)

__all__ = [
    "broadcast_to_dept",
    "broadcast_to_user",
    "register_ws",
    "run_dashboard_consumer",
    "unregister_ws",
]
