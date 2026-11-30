"""
Run inside container: docker compose exec api python scripts/seed.py
Creates: super_admin, sample departments, one user per role.
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import AsyncSession
from app.shared.db.session import AsyncSessionLocal, engine, Base
from app.domains.users.models import User
from app.domains.departments.models import Department
from app.shared.core.security import hash_password
from app.shared.core.rbac import Role


DEPARTMENTS = [
    {"name": "Hokimiyat boshqarmasi", "code": "HB"},
    {"name": "Iqtisodiyot bo'limi", "code": "IQ"},
    {"name": "Qurilish bo'limi", "code": "QU"},
    {"name": "Ijtimoiy masalalar bo'limi", "code": "IJ"},
    {"name": "Moliya bo'limi", "code": "MO"},
]

USERS = [
    {
        "username": "admin",
        "email": "admin@hokimiyat.uz",
        "full_name": "Super Admin",
        "password": "Admin1234!",
        "role": Role.SUPER_ADMIN,
        "dept_code": None,
    },
    {
        "username": "hokim",
        "email": "hokim@hokimiyat.uz",
        "full_name": "Alisher Valiyev",
        "password": "Hokim1234!",
        "role": Role.RAHBAR,
        "dept_code": "HB",
    },
    {
        "username": "boshlik",
        "email": "boshlik@hokimiyat.uz",
        "full_name": "Bobur Toshmatov",
        "password": "Boshlik1234!",
        "role": Role.BOLIM_BOSHLIGHI,
        "dept_code": "IQ",
    },
    {
        "username": "xodim1",
        "email": "xodim1@hokimiyat.uz",
        "full_name": "Zulfiya Rahimova",
        "password": "Xodim1234!",
        "role": Role.XODIM,
        "dept_code": "IQ",
    },
    {
        "username": "xodim2",
        "email": "xodim2@hokimiyat.uz",
        "full_name": "Sardor Mirzayev",
        "password": "Xodim1234!",
        "role": Role.XODIM,
        "dept_code": "QU",
    },
    {
        "username": "kuzatuvchi",
        "email": "kuzatuvchi@hokimiyat.uz",
        "full_name": "Nodira Qosimova",
        "password": "Kuzat1234!",
        "role": Role.KUZATUVCHI,
        "dept_code": None,
    },
    {
        "username": "reviewer",
        "email": "reviewer@demo",
        "full_name": "Demo Reviewer",
        "password": "Reviewer1234!",
        "role": Role.REVIEWER,
        "dept_code": None,
    },
]


async def seed():
    async with AsyncSessionLocal() as db:
        # Departments
        dept_map: dict[str, Department] = {}
        for d in DEPARTMENTS:
            dept = Department(name=d["name"], code=d["code"])
            db.add(dept)
            await db.flush()
            dept_map[d["code"]] = dept
        print(f"Created {len(DEPARTMENTS)} departments")

        # Users
        for u in USERS:
            dept = dept_map.get(u["dept_code"]) if u["dept_code"] else None
            user = User(
                username=u["username"],
                email=u["email"],
                full_name=u["full_name"],
                hashed_password=hash_password(u["password"]),
                role=u["role"],
                department_id=dept.id if dept else None,
                score=100,
            )
            db.add(user)
            print(f"  Created user: {u['username']} [{u['role']}]")

        await db.commit()
        print("\nSeed complete.")
        print("\nLogin credentials:")
        for u in USERS:
            print(f"  {u['username']}  /  {u['password']}  [{u['role']}]")


if __name__ == "__main__":
    asyncio.run(seed())
