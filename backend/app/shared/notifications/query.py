"""Read-only cross-aggregate query for notification_send_log.

Lifted out of app.domains.notifications.models so domain code (e.g.
tasks.api._attach_assignment_delivery) can surface delivery state without
importing the notifications domain. Raw SQL — same convention as
app.shared.task_flow.queries.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Mapping
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class SendLogRow:
    user_id: UUID
    outcome: str
    triggered_at: datetime
    skip_reason: str | None


async def latest_send_log_per_user(
    db: AsyncSession,
    *,
    event_type: str,
    user_ids: Iterable[UUID],
    since: Mapping[UUID, datetime] | None = None,
) -> dict[UUID, SendLogRow]:
    """Newest notification_send_log row per recipient for `event_type`.

    `since` filters out rows triggered before that user's threshold (used to
    skip stale logs that pre-date the current task assignment). Users with
    no qualifying row are omitted from the result.
    """
    user_id_list = [uid for uid in user_ids]
    if not user_id_list:
        return {}

    stmt = text(
        "SELECT DISTINCT ON (recipient_user_id) "
        "  recipient_user_id, outcome, triggered_at, skip_reason "
        "FROM notification_send_log "
        "WHERE event_type = :event_type "
        "  AND recipient_user_id IN :user_ids "
        "ORDER BY recipient_user_id, triggered_at DESC"
    ).bindparams(bindparam("user_ids", expanding=True))

    res = await db.execute(
        stmt,
        {"event_type": event_type, "user_ids": user_id_list},
    )
    out: dict[UUID, SendLogRow] = {}
    for uid, outcome, triggered_at, skip_reason in res.all():
        threshold = (since or {}).get(uid)
        if threshold is not None and triggered_at < threshold:
            continue
        out[uid] = SendLogRow(
            user_id=uid,
            outcome=outcome.value if hasattr(outcome, "value") else str(outcome),
            triggered_at=triggered_at,
            skip_reason=skip_reason,
        )
    return out
