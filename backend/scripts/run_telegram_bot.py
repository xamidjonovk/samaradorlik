#!/usr/bin/env python3
"""Telegram linking bot entrypoint — long-poll getUpdates loop (samaradorlik-47k.3).

Invoked by the docker-compose telegram-bot service:
  python scripts/run_telegram_bot.py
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
logger = logging.getLogger("telegram_bot_runner")


async def main() -> None:
    from app.domains.telegram.bot import run_bot_loop

    logger.info("Telegram bot worker starting — account linking (phase 1)")
    await run_bot_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Telegram bot worker interrupted — shutting down")
