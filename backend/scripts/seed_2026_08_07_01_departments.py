"""Step 1: create all regional city/district departments under SUB_HEAD.

Run manually inside the API container:
    python scripts/seed_2026_08_07_01_departments.py
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: E402,F401 - register every ORM mapper
from sqlalchemy import func, or_, select

from app.domains.departments.models import Department
from app.shared.db.session import AsyncSessionLocal
from scripts.control_plan_2026_08_07_data import DEPARTMENTS, PARENT_DEPARTMENT_CODE


async def seed_departments() -> None:
    async with AsyncSessionLocal() as db:
        parent = await db.scalar(
            select(Department).where(Department.code == PARENT_DEPARTMENT_CODE)
        )
        if parent is None:
            raise RuntimeError(
                f"Required parent department {PARENT_DEPARTMENT_CODE!r} does not exist. "
                "Run its prerequisite seed first."
            )

        created = 0
        skipped = 0
        for item in DEPARTMENTS:
            existing = await db.scalar(
                select(Department).where(
                    or_(
                        Department.code == item.code,
                        func.lower(Department.name) == item.name.lower(),
                    )
                )
            )
            if existing is not None:
                skipped += 1
                print(f"[skip] department exists: {existing.name} ({existing.code})")
                continue

            db.add(
                Department(
                    name=item.name,
                    code=item.code,
                    parent_id=parent.id,
                )
            )
            created += 1
            print(f"[create] department: {item.name} -> {PARENT_DEPARTMENT_CODE}")

        await db.commit()
        print(f"Departments complete: created={created}, skipped={skipped}")


if __name__ == "__main__":
    asyncio.run(seed_departments())
