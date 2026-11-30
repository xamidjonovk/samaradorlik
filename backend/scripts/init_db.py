"""Idempotent DB initializer for fresh-server deploys.

Runs as the one-shot `db-init` compose service before the API/workers start:

  1. `alembic upgrade head` — builds the full schema and seeds the RBAC catalog +
     role matrix and the region-analytics dataset (all via migrations, so this is
     safe to run repeatedly; already-applied revisions are skipped).
  2. Creates an initial super_admin **only if the users table is empty**, so a
     brand-new database is immediately loginable. Credentials come from
     INIT_ADMIN_USERNAME / INIT_ADMIN_PASSWORD / INIT_ADMIN_EMAIL (env), with
     dev-friendly defaults.

Re-running on an existing DB is a no-op (migrations at head, users already exist).
"""
import asyncio
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select


def run_migrations() -> None:
    print("[init_db] alembic upgrade head ...", flush=True)
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    print("[init_db] migrations at head", flush=True)


async def seed_admin() -> None:
    # Import the app package so every ORM mapper is registered before we query.
    import app.main  # noqa: F401
    from app.domains.users.models import User
    from app.shared.core.rbac import Role
    from app.shared.core.security import hash_password
    from app.shared.db.session import AsyncSessionLocal

    username = os.getenv("INIT_ADMIN_USERNAME", "admin")
    password = os.getenv("INIT_ADMIN_PASSWORD", "Admin1234!")
    email = os.getenv("INIT_ADMIN_EMAIL", "admin@hokimiyat.uz")

    async with AsyncSessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(User))).scalar() or 0
        if count > 0:
            print(f"[init_db] {count} user(s) present — skipping admin seed", flush=True)
            return
        db.add(User(
            username=username,
            email=email,
            full_name="Super Admin",
            hashed_password=hash_password(password),
            role=Role.SUPER_ADMIN,
            score=100,
        ))
        await db.commit()
        print(f"[init_db] created initial super_admin '{username}'", flush=True)


def main() -> None:
    run_migrations()
    asyncio.run(seed_admin())
    print("[init_db] complete", flush=True)


if __name__ == "__main__":
    main()
