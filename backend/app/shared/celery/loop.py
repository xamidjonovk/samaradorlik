"""One persistent asyncio event loop per Celery worker process.

Background
----------
Every Celery task in this codebase used to run its coroutine via a private
``asyncio.new_event_loop() / run_until_complete / loop.close()`` helper. That
is unsafe here because ``app.shared.db.session.engine`` is a module-level
singleton: asyncpg caches pooled connections bound to the loop that created
them.

Tick N+1 checks out a connection pooled on tick N's now-closed loop, asyncpg
writes ``BEGIN ISOLATION LEVEL READ COMMITTED`` to the socket, then awaits a
Future owned by the dead loop and raises::

    RuntimeError: Task ... got Future ... attached to a different loop

The exception escapes before SQLAlchemy can roll back or return the
connection, so the Postgres backend stays ``idle in transaction`` forever and
eventually shows up in the server log as::

    unexpected EOF on client connection with an open transaction

Fix
---
Keep exactly one loop per worker process and run every task coroutine on it.
The pooled connections are then always checked out on the loop that created
them, so no cross-loop Future ever appears and connections are returned to the
pool normally.

The loop is created lazily on first use and stored per-process. Celery's
prefork model forks the parent before tasks run, so the child must not inherit
the parent's loop — ``worker_process_init`` resets it, and the PID guard in
``get_loop()`` is a second line of defence for any fork path that skips the
signal (solo/threads pools, or the loop being touched pre-fork).

On worker shutdown the engine is disposed inside the loop before closing it,
so connections are returned cleanly instead of being dropped mid-transaction.
"""
from __future__ import annotations

import asyncio
import logging
import os

logger = logging.getLogger(__name__)

_loop: asyncio.AbstractEventLoop | None = None
_loop_pid: int | None = None


def get_loop() -> asyncio.AbstractEventLoop:
    """Return this process's persistent event loop, creating it if needed."""
    global _loop, _loop_pid

    pid = os.getpid()
    if _loop is None or _loop.is_closed() or _loop_pid != pid:
        # A loop inherited across fork belongs to the parent — never reuse it.
        _loop = asyncio.new_event_loop()
        _loop_pid = pid
        asyncio.set_event_loop(_loop)
        logger.debug("Created persistent Celery event loop pid=%s", pid)
    return _loop


def run_async(coro):
    """Run ``coro`` to completion on this process's persistent loop.

    Drop-in replacement for the old per-task ``_run`` / ``_run_async`` helpers.
    Unlike those, the loop is NOT closed afterwards — closing it is what
    orphaned pooled asyncpg connections and leaked open transactions.
    """
    return get_loop().run_until_complete(coro)


def reset_loop() -> None:
    """Discard any inherited loop. Called right after a prefork child starts."""
    global _loop, _loop_pid

    _loop = None
    _loop_pid = None


def shutdown_loop() -> None:
    """Dispose the DB engine and close the loop. Called on worker shutdown."""
    global _loop, _loop_pid

    loop = _loop
    if loop is None or loop.is_closed():
        _loop = None
        _loop_pid = None
        return

    try:
        from app.shared.db.session import engine

        # Dispose inside the loop that owns the connections, before closing it.
        loop.run_until_complete(engine.dispose())
    except Exception as exc:  # pragma: no cover - best-effort cleanup
        logger.warning("Engine dispose during loop shutdown failed: %s", exc)
    finally:
        try:
            loop.close()
        except Exception as exc:  # pragma: no cover - best-effort cleanup
            logger.warning("Closing Celery event loop failed: %s", exc)
        _loop = None
        _loop_pid = None
