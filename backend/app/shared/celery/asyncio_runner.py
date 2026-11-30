# -*- coding: utf-8 -*-
"""Run an async coroutine from a synchronous Celery task body.

Why this exists
---------------
Celery tasks are sync, so each one spins up a fresh event loop to await its
coroutine. The async engine in `app.shared.db.session` is module-level, so its
asyncpg connection pool is shared by every task in the worker process — but an
asyncpg connection is bound to the event loop that opened it. Handing a pooled
connection to a later loop raises one of:

    InterfaceError: cannot perform operation: another operation is in progress
    RuntimeError: Event loop is closed
    RuntimeError: ... got Future ... attached to a different loop

which is exactly what made `check_overdue_tasks` fail, so overdue tasks never
got their DELAYED flag.

Disposing the pool before the loop closes keeps every connection inside the
loop that created it. The cost is one reconnect per task run — irrelevant for
periodic jobs, and far cheaper than a job that silently dies every other tick.

Long-running consumer loops (Kafka workers that own their process for hours)
do not need this: they open one loop and keep it.
"""
from __future__ import annotations

import asyncio
from typing import Any, Coroutine


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Execute `coro` in a private event loop, then release pooled connections."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        try:
            from app.shared.db.session import engine

            loop.run_until_complete(engine.dispose())
        except Exception:  # noqa: BLE001 — teardown must never mask the result
            pass
        finally:
            asyncio.set_event_loop(None)
            loop.close()
