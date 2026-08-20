#!/usr/bin/env python3
"""Entrypoint for the durable LangGraph AI Council worker."""
from __future__ import annotations

import asyncio
import logging
import sys

sys.path.insert(0, "/app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

if __name__ == "__main__":
    from app.celery.tasks.ai_council_worker import consume_council_runs
    asyncio.run(consume_council_runs())
