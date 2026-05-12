"""Entrypoint for the finalize-worker container.

Directly runs the audio.session.finalize Kafka consumer loop without Celery
task dispatch overhead. Pattern mirrors run_stt_worker.py.

Invoked by the docker-compose finalize-worker service:
    python scripts/run_finalize_worker.py
"""
from __future__ import annotations

import asyncio
import logging
import sys

sys.path.insert(0, "/app")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("finalize_runner")


async def main() -> None:
    from app.celery.tasks.finalize_worker import _consume_finalize_loop

    logger.info("Finalize worker starting — listening on audio.session.finalize")
    await _consume_finalize_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Finalize worker interrupted — shutting down")
