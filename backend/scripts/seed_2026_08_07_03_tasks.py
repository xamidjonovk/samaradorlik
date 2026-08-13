"""Step 3: assign the DOCX control-plan tasks to the three mayors.

Run only after steps 1 and 2:
    python scripts/seed_2026_08_07_03_tasks.py
"""

import asyncio
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: E402,F401 - register every ORM mapper
from sqlalchemy import func, or_, select

from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.task_sources.models import TaskSource
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from scripts.control_plan_2026_08_07_data import (
    CONTROL_PLAN_TAG,
    CREATOR_DEPARTMENT_CODE,
    MAYORS,
    TASKS,
    TASK_SOURCE_DEFAULT_NAME,
    TASK_SOURCE_NORMALIZED_NAME,
    normalize_task_source_name,
    resolve_deadline,
    task_title,
)


async def seed_tasks() -> None:
    assigned_at = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        source_candidates = list((await db.scalars(select(TaskSource))).all())
        matching_sources = [
            source
            for source in source_candidates
            if normalize_task_source_name(source.name) == TASK_SOURCE_NORMALIZED_NAME
        ]
        source_created = False
        if matching_sources:
            source = min(
                matching_sources,
                key=lambda item: (
                    item.name != TASK_SOURCE_DEFAULT_NAME,
                    item.name != "O.Tursunov",
                    item.name.lower(),
                    str(item.id),
                ),
            )
        else:
            source = TaskSource(name=TASK_SOURCE_DEFAULT_NAME)
            db.add(source)
            await db.flush()
            source_created = True
            print(f"[create] task source: {source.name}")

        creator_department = await db.scalar(
            select(Department).where(Department.code == CREATOR_DEPARTMENT_CODE)
        )
        if creator_department is None:
            raise RuntimeError(
                f"Required creator department {CREATOR_DEPARTMENT_CODE!r} does not exist."
            )

        creator = (
            await db.scalars(
                select(User)
                .where(
                    User.department_id == creator_department.id,
                    User.role == Role.BOLIM_BOSHLIGHI,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(User.username.asc())
            )
        ).first()
        if creator is None:
            raise RuntimeError(
                "HEAD_ZAM department has no active Bo'lim boshlig'i "
                "(role=bolim_boshlighi) to assign these tasks."
            )

        mayors: dict[str, User] = {}
        task_department_codes = {item.department_code for item in TASKS}
        for item in MAYORS:
            if item.department_code not in task_department_codes:
                continue
            mayor = await db.scalar(
                select(User).where(
                    or_(
                        User.username == item.username,
                        User.email == item.email,
                        func.lower(User.full_name) == item.full_name.lower(),
                    ),
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
            )
            if mayor is None:
                raise RuntimeError(
                    f"Required mayor user {item.username!r} does not exist. Run step 2 first."
                )
            mayors[item.department_code] = mayor

        created = 0
        skipped = 0
        linked = 0
        source_updated = 0
        title_updated = 0
        deadline_updated = 0
        for sequence_number, item in enumerate(TASKS, start=1):
            mayor = mayors[item.department_code]
            title = task_title(sequence_number, item.content)
            deadline = resolve_deadline(item.deadline_kind, assigned_at)
            task = await db.scalar(
                select(Task).where(
                    or_(
                        Task.description == item.content,
                        Task.title == title,
                    )
                )
            )

            if task is None:
                task = Task(
                    title=title,
                    description=item.content,
                    type=TaskType.SIMPLE,
                    priority=TaskPriority.MEDIUM,
                    status=TaskStatus.ASSIGNED,
                    creator_id=creator.id,
                    department_id=mayor.department_id,
                    source_id=source.id,
                    deadline=deadline,
                    tags=[CONTROL_PLAN_TAG, item.department_code.lower()],
                    created_at=assigned_at,
                    updated_at=assigned_at,
                )
                db.add(task)
                await db.flush()
                db.add(
                    AuditLog(
                        entity_type="task",
                        entity_id=str(task.id),
                        action="created",
                        new_data={
                            "title": title,
                            "assignees": [str(mayor.id)],
                            "seed": CONTROL_PLAN_TAG,
                            "source_id": str(source.id),
                            "source_name": source.name,
                        },
                        user_id=creator.id,
                        user_email=creator.email,
                    )
                )
                created += 1
                print(f"[create] task -> {mayor.username}: {title[:80]}")
            else:
                skipped += 1
                print(f"[skip] task exists: {task.title[:80]}")

            if task.source_id != source.id:
                task.source_id = source.id
                source_updated += 1
            if task.title != title:
                task.title = title
                title_updated += 1
            if task.deadline != deadline:
                task.deadline = deadline
                deadline_updated += 1

            assignee = await db.scalar(
                select(TaskAssignee).where(
                    TaskAssignee.task_id == task.id,
                    TaskAssignee.user_id == mayor.id,
                )
            )
            if assignee is None:
                db.add(
                    TaskAssignee(
                        task_id=task.id,
                        user_id=mayor.id,
                        is_responsible=True,
                        status=TaskStatus.ASSIGNED,
                        assigned_at=assigned_at,
                    )
                )
                linked += 1
            elif not assignee.is_responsible:
                assignee.is_responsible = True

        await db.commit()
        print(
            "Tasks complete: "
            f"creator={creator.username}, source={source.name!r}, "
            f"source_created={source_created}, created={created}, "
            f"skipped={skipped}, linked={linked}, source_updated={source_updated}, "
            f"title_updated={title_updated}, deadline_updated={deadline_updated}"
        )


if __name__ == "__main__":
    asyncio.run(seed_tasks())
