#!/usr/bin/env python3
"""AI analysis worker entrypoint — consumes audio.transcripts.final, calls Claude API.

Invoked by the docker-compose ai-analysis-worker service:
  python scripts/run_ai_analysis_worker.py
"""
from __future__ import annotations

import asyncio
import logging
import sys
import os

# Ensure the app package is importable when running from /app
sys.path.insert(0, "/app")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("ai_analysis_runner")


async def main() -> None:
    from app.celery.tasks.ai_analysis_worker import _consume_transcripts_loop

    logger.info("AI analysis worker starting — listening on audio.transcripts.final")
    await _consume_transcripts_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("AI analysis worker interrupted — shutting down")
