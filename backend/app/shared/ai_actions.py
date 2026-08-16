"""Shared registry for AI action adapters.

The command-centre owns governance; domain adapters own their side effect.
This prevents the AI domain from importing an ever-growing set of domains.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class AIActionContext:
    db: AsyncSession
    proposal: object
    actor: object


ActionHandler = Callable[[AIActionContext], Awaitable[dict]]
_handlers: dict[str, ActionHandler] = {}
_preflight_handlers: dict[str, ActionHandler] = {}


def register_action_handler(action_type: str, handler: ActionHandler, *, preflight: ActionHandler | None = None) -> None:
    _handlers[action_type] = handler
    if preflight is not None:
        _preflight_handlers[action_type] = preflight


def reset_action_handlers() -> None:
    _handlers.clear()
    _preflight_handlers.clear()


async def preflight_action(context: AIActionContext) -> dict:
    handler = _preflight_handlers.get(context.proposal.action_type)
    if handler is None:
        raise ValueError(f"No governed preflight registered for {context.proposal.action_type}")
    return await handler(context)


async def execute_action(context: AIActionContext) -> dict:
    handler = _handlers.get(context.proposal.action_type)
    if handler is None:
        raise ValueError(f"No governed adapter registered for {context.proposal.action_type}")
    return await handler(context)
