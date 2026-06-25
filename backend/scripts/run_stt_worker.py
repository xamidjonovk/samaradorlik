#!/usr/bin/env python3
"""STT worker entrypoint — runs both Kafka consumer loops concurrently.

Invoked by the docker-compose stt-worker service:
  python scripts/run_stt_worker.py

Both asyncio coroutines share the same event loop so faster-whisper model
is loaded once into process memory.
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
logger = logging.getLogger("stt_runner")


async def main() -> None:
    # _consume_chunks_loop was removed in the Gemini batch migration (projects-2per).
    # The per-chunk live-transcript path is now handled by finalize-worker.
    # This worker retains only _consume_sessions_loop (ai.analysis.requests)
    # for the legacy GEMINI_BATCH_ENABLED=false path.
    from app.celery.tasks.stt_worker import _consume_sessions_loop

    logger.info("STT worker starting — legacy session consumer only (Gemini batch path uses finalize-worker)")
    await asyncio.gather(
        _consume_sessions_loop(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("STT worker interrupted — shutting down")
