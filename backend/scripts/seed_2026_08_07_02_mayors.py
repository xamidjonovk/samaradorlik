"""Step 2: create every regional city/district mayor user.

Run only after step 1:
    python scripts/seed_2026_08_07_02_mayors.py
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.main  # noqa: E402,F401 - register every ORM mapper
from sqlalchemy import func, or_, select

from app.domains.departments.models import Department
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.core.security import hash_password
from app.shared.db.session import AsyncSessionLocal
from scripts.control_plan_2026_08_07_data import (
    DEFAULT_PASSWORD,
    DEPARTMENTS,
    MAYORS,
)


async def seed_mayors() -> None:
    department_names = {item.code: item.name for item in DEPARTMENTS}

    async with AsyncSessionLocal() as db:
        departments: dict[str, Department] = {}
        for code, name in department_names.items():
            department = await db.scalar(
                select(Department).where(
                    or_(
                        Department.code == code,
                        func.lower(Department.name) == name.lower(),
                    )
                )
            )
            if department is None:
                raise RuntimeError(
                    f"Required department {name!r} does not exist. Run step 1 first."
                )
            departments[code] = department

        created = 0
        skipped = 0
        for item in MAYORS:
            existing = await db.scalar(
                select(User).where(
                    or_(
                        User.username == item.username,
                        User.email == item.email,
                        func.lower(User.full_name) == item.full_name.lower(),
                    )
                )
            )
            if existing is not None:
                skipped += 1
                print(f"[skip] user exists: {existing.username} ({existing.full_name})")
                continue

            db.add(
                User(
                    username=item.username,
                    email=item.email,
                    phone=item.phone,
                    full_name=item.full_name,
                    hashed_password=hash_password(DEFAULT_PASSWORD),
                    role=Role.RAHBAR,
                    department_id=departments[item.department_code].id,
                    level=1,
                    role_description=item.job_title,
                    job_title=item.job_title,
                    score=100,
                )
            )
            created += 1
            print(f"[create] user: {item.username} ({item.full_name})")

        await db.commit()
        print(f"Mayor users complete: created={created}, skipped={skipped}")


if __name__ == "__main__":
    asyncio.run(seed_mayors())
