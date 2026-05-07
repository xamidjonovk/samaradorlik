#!/usr/bin/env python3
"""AI task agent worker entrypoint — consumes ai.task.commands, creates tasks + reports.

Invoked by the docker-compose ai-task-agent-worker service:
  python scripts/run_ai_task_agent_worker.py
"""
from __future__ import annotations

import asyncio
import logging
import sys

# Ensure the app package is importable when running from /app
sys.path.insert(0, "/app")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("ai_task_agent_runner")


async def main() -> None:
    from app.celery.tasks.ai_task_agent_worker import _consume_commands_loop

    logger.info("AI task agent worker starting — listening on ai.task.commands")
    await _consume_commands_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("AI task agent worker interrupted — shutting down")
