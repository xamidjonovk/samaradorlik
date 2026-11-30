"""Durable Kafka consumer for LangGraph AI Council runs."""
from __future__ import annotations

import json
import logging
from uuid import UUID

from aiokafka import AIOKafkaConsumer

from app.shared.core.config import settings
from app.domains.ai_command_center.council.runner import execute_run

logger = logging.getLogger(__name__)


async def consume_council_runs() -> None:
    consumer = AIOKafkaConsumer(
        "ai.council.commands",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="ai-council-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    logger.info("AI Council worker listening on ai.council.commands")
    try:
        async for message in consumer:
            try:
                await execute_run(UUID(str(message.value["run_id"])))
                await consumer.commit()
            except Exception:
                logger.exception("AI Council run failed unexpectedly: %r", message.value)
    finally:
        await consumer.stop()
