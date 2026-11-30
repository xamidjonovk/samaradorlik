"""Step 4: add `jorayev` and `bexruzi` as supervisors to all 31 tasks.

Run manually after step 3 and the task-supervisors migration:
    python scripts/seed_2026_08_07_04_supervisors.py

The seed is additive and idempotent: existing supervisor links and any other
supervisors are preserved; only missing links are created.
"""

import asyncio
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: E402,F401 - register every ORM mapper
from sqlalchemy import select

from app.domains.tasks.models import Task, TaskSupervisor
from app.domains.users.models import User
from app.shared.db.session import AsyncSessionLocal
from scripts.control_plan_2026_08_07_data import SUPERVISOR_USERNAMES, TASKS


async def seed_supervisors() -> None:
    async with AsyncSessionLocal() as db:
        supervisors = list(
            (
                await db.scalars(
                    select(User).where(
                        User.username.in_(SUPERVISOR_USERNAMES),
                        User.is_active.is_(True),
                        User.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        supervisors_by_username = {user.username: user for user in supervisors}
        missing_usernames = [
            username
            for username in SUPERVISOR_USERNAMES
            if username not in supervisors_by_username
        ]
        if missing_usernames:
            raise RuntimeError(
                "Required active supervisor user(s) not found: "
                f"{', '.join(missing_usernames)}"
            )

        task_contents = [item.content for item in TASKS]
        found_tasks = list(
            (
                await db.scalars(
                    select(Task).where(Task.description.in_(task_contents))
                )
            ).all()
        )
        tasks_by_description: dict[str, list[Task]] = defaultdict(list)
        for task in found_tasks:
            tasks_by_description[task.description].append(task)

        missing_task_numbers = [
            number
            for number, item in enumerate(TASKS, start=1)
            if not tasks_by_description[item.content]
        ]
        if missing_task_numbers:
            raise RuntimeError(
                "Control-plan task(s) not found: "
                f"{', '.join(map(str, missing_task_numbers))}. Run step 3 first."
            )

        duplicate_task_numbers = [
            number
            for number, item in enumerate(TASKS, start=1)
            if len(tasks_by_description[item.content]) > 1
        ]
        if duplicate_task_numbers:
            raise RuntimeError(
                "More than one task matches control-plan row(s): "
                f"{', '.join(map(str, duplicate_task_numbers))}"
            )

        tasks = [tasks_by_description[item.content][0] for item in TASKS]
        task_ids = [task.id for task in tasks]
        supervisor_ids = [
            supervisors_by_username[username].id
            for username in SUPERVISOR_USERNAMES
        ]
        existing_rows = await db.execute(
            select(TaskSupervisor.task_id, TaskSupervisor.user_id).where(
                TaskSupervisor.task_id.in_(task_ids),
                TaskSupervisor.user_id.in_(supervisor_ids),
            )
        )
        existing_pairs = {
            (task_id, user_id)
            for task_id, user_id in existing_rows.all()
        }

        created = 0
        skipped = 0
        for task in tasks:
            for username in SUPERVISOR_USERNAMES:
                supervisor = supervisors_by_username[username]
                pair = (task.id, supervisor.id)
                if pair in existing_pairs:
                    skipped += 1
                    continue
                db.add(TaskSupervisor(task_id=task.id, user_id=supervisor.id))
                created += 1

        await db.commit()
        print(
            "Task supervisors complete: "
            f"tasks={len(tasks)}, supervisors={len(supervisors)}, "
            f"created={created}, skipped={skipped}"
        )


if __name__ == "__main__":
    asyncio.run(seed_supervisors())
