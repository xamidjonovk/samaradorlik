"""Governed adapters for AI action proposals.

They deliberately accept one resolved active user UUID only. No recipient
name, department, role or broadcast selector is ever expanded here.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from app.domains.tasks import dependencies as dependency_svc
from app.domains.tasks.models import Task, TaskAssignee, TaskPriority, TaskStatus, TaskType
from app.domains.users.models import User
from app.shared.ai_actions import AIActionContext, register_action_handler
from app.shared.notifications import NotificationEvent, publisher as notifier


async def _active_user(context: AIActionContext, raw_id: object) -> User:
    try:
        user_id = UUID(str(raw_id))
    except (ValueError, TypeError) as exc:
        raise ValueError("recipient_id must be one resolved user UUID") from exc
    user = (await context.db.execute(select(User).where(User.id == user_id, User.is_active.is_(True), User.deleted_at.is_(None)))).scalar_one_or_none()
    if user is None:
        raise ValueError("recipient must be an active resolved user")
    return user


async def _exact_notification(context: AIActionContext, *, event_type: str, notif_type: str, title: str, body: str, data: dict) -> dict:
    recipient = await _active_user(context, context.proposal.payload.get("recipient_id"))
    await notifier.publish(context.db, NotificationEvent(user_id=recipient.id, sender_id=context.actor.id, event_type=event_type, notif_type=notif_type, title=title[:240], body=body[:1000], data=data))
    return {"recipient_id": str(recipient.id), "recipient_count": 1, "event_type": event_type}


async def send_message(context: AIActionContext) -> dict:
    payload = context.proposal.payload
    return await _exact_notification(context, event_type="ai_command.message", notif_type="ai_command_message", title=payload.get("title") or "AI Kengash xabari", body=payload["text"], data={"case_id": str(context.proposal.case_id), "action_id": str(context.proposal.id), "url": f"/ai-hokimlik/javob/{context.proposal.id}"})


async def exact_recipient_preflight(context: AIActionContext) -> dict:
    recipient = await _active_user(context, context.proposal.payload.get("recipient_id"))
    return {"recipient_id": str(recipient.id), "recipient_name": recipient.full_name, "recipient_count": 1}


async def request_information(context: AIActionContext) -> dict:
    payload = context.proposal.payload
    return await _exact_notification(context, event_type="ai_command.information_requested", notif_type="ai_command_information_request", title="AI Kengash savoli", body="Savol matnini himoyalangan AI Kengash oynasida ko‘ring.", data={"case_id": str(context.proposal.case_id), "action_id": str(context.proposal.id), "deadline": payload.get("deadline"), "url": "/ai-hokimlik"})


async def create_task(context: AIActionContext) -> dict:
    """Create a one-assignee task after the same TaskFlow policy gate.

    The caller owns the surrounding transaction; a notification event and task
    aggregate are therefore committed atomically with the action receipt.
    """
    payload = context.proposal.payload
    assignee = await _active_user(context, payload.get("assignee_id"))
    from app.domains.taskflow import service as flow_service
    await flow_service.validate_assignment(context.db, context.actor, [assignee.id])
    if assignee.assignment_locked:
        raise ValueError("assignee assignment is locked")
    try:
        priority = TaskPriority(payload.get("priority", "medium"))
        task_type = TaskType(payload.get("type", "simple"))
    except ValueError as exc:
        raise ValueError("invalid task priority or type") from exc
    deadline = payload.get("deadline")
    if isinstance(deadline, str):
        deadline = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    if deadline is not None and deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    if deadline is None:
        from app.domains.calendar.service import business_deadline_default
        from app.shared.core.config import settings
        deadline = await business_deadline_default(context.db, datetime.now(timezone.utc), settings.DEFAULT_DEADLINE_DAYS, department_id=payload.get("department_id") or context.actor.department_id)
    task = Task(title=payload["title"], description=payload.get("description"), type=task_type, priority=priority, creator_id=context.actor.id, department_id=payload.get("department_id") or context.actor.department_id, deadline=deadline, status=TaskStatus.CREATED, tags=["ai-command-center"])
    context.db.add(task)
    await context.db.flush()
    context.db.add(TaskAssignee(task_id=task.id, user_id=assignee.id, is_responsible=True, status=TaskStatus.ASSIGNED))
    task.status = await dependency_svc.initial_status_for_new_task(context.db, [])
    await notifier.publish(context.db, NotificationEvent(user_id=assignee.id, sender_id=context.actor.id, event_type="task.assigned", notif_type="task_assigned", title=f"Yangi topshiriq: {task.title}", body=(task.description or "Sizga yangi topshiriq berildi.")[:240], data={"task_id": str(task.id), "priority": task.priority.value}))
    return {"task_id": str(task.id), "assignee_id": str(assignee.id), "recipient_count": 1}


async def create_task_preflight(context: AIActionContext) -> dict:
    assignee = await _active_user(context, context.proposal.payload.get("assignee_id"))
    from app.domains.taskflow import service as flow_service
    await flow_service.validate_assignment(context.db, context.actor, [assignee.id])
    if assignee.assignment_locked:
        raise ValueError("assignee assignment is locked")
    return {"assignee_id": str(assignee.id), "assignee_name": assignee.full_name, "recipient_count": 1, "taskflow_allowed": True}


def register_ai_action_adapters() -> None:
    register_action_handler("send_message", send_message, preflight=exact_recipient_preflight)
    register_action_handler("request_information", request_information, preflight=exact_recipient_preflight)
    register_action_handler("create_task", create_task, preflight=create_task_preflight)
