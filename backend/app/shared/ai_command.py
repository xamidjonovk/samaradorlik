"""Cross-domain seam for creating an AI decision case.

The problem domain submits a plain-data handoff through this registry. The AI
Command Center owns the registered handler, so neither bounded context imports
the other and both can still participate in one database transaction.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

ProblemHandoffHandler = Callable[[AsyncSession, dict[str, Any]], Awaitable[UUID]]

_problem_handoff_handler: ProblemHandoffHandler | None = None


def register_problem_handoff(handler: ProblemHandoffHandler) -> None:
    global _problem_handoff_handler
    _problem_handoff_handler = handler


async def handoff_problem(db: AsyncSession, payload: dict[str, Any]) -> UUID:
    if _problem_handoff_handler is None:
        raise RuntimeError("AI Command Center handoff handler is not registered")
    return await _problem_handoff_handler(db, payload)
