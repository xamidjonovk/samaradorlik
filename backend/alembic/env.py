import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context

from app.shared.core.config import settings
from app.shared.db.session import Base
# Import each domain's models so SQLAlchemy registers them with Base.metadata.
import app.domains.audio.models  # noqa: F401
import app.domains.audit.models  # noqa: F401
import app.domains.auth.models  # noqa: F401
import app.domains.blockers.models  # noqa: F401
import app.domains.calendar.models  # noqa: F401
import app.domains.deadline_requests.models  # noqa: F401
import app.domains.departments.models  # noqa: F401
import app.domains.notifications.models  # noqa: F401
import app.domains.recurrences.models  # noqa: F401
import app.domains.saved_views.models  # noqa: F401
import app.domains.startups.models  # noqa: F401
import app.domains.tasks.models  # noqa: F401
import app.domains.users.models  # noqa: F401
import app.domains.permissions.models  # noqa: F401
import app.domains.region_analytics.models  # noqa: F401
import app.domains.virtual_office.models  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("+asyncpg", ""))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = settings.DATABASE_URL
    connectable = async_engine_from_config(cfg, prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
