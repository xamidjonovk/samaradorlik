"""Task sources — business rules.

Three rules live here, all about keeping the catalogue coherent:
  * names are unique case-insensitively (the plain unique constraint is
    exact-case only, so "Murojaat" and "murojaat" would otherwise both be
    storable). A functional unique index on lower(name) backs the pre-check,
    which is what makes it safe under concurrency;
  * a source already referenced by a task cannot be deleted — renaming stays
    available, mirroring the departments guard;
  * every mutation raises SourceConflict, which the router maps to HTTP 409.
"""
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.task_sources.models import TaskSource


class SourceConflict(Exception):
    """A rule was violated — carries the Uzbek message shown to the admin."""


async def get_source(db: AsyncSession, source_id: UUID) -> TaskSource | None:
    result = await db.execute(select(TaskSource).where(TaskSource.id == source_id))
    return result.scalar_one_or_none()


async def list_sources(db: AsyncSession) -> list[TaskSource]:
    result = await db.execute(
        select(TaskSource).order_by(TaskSource.sort_order, TaskSource.name)
    )
    return list(result.scalars().all())


async def reorder_sources(db: AsyncSession, ids: list[UUID]) -> list[TaskSource]:
    """Position in `ids` becomes sort_order.

    Ids the caller did not send (a source created in another tab mid-drag) keep
    their row but are pushed behind the reordered block, so nothing silently
    disappears from the dashboard table.
    """
    sources = {s.id: s for s in await list_sources(db)}
    unknown = [i for i in ids if i not in sources]
    if unknown:
        raise SourceConflict("Noma'lum manba — ro'yxatni yangilang")

    for position, source_id in enumerate(ids):
        sources[source_id].sort_order = position

    sent = set(ids)
    tail = len(ids)
    for source_id, source in sources.items():
        if source_id not in sent:
            source.sort_order = tail
            tail += 1

    await db.commit()
    return await list_sources(db)


async def name_taken(db: AsyncSession, name: str, *, exclude_id: UUID | None = None) -> bool:
    """Case-insensitive uniqueness check."""
    conditions = [func.lower(TaskSource.name) == name.lower()]
    if exclude_id is not None:
        conditions.append(TaskSource.id != exclude_id)
    existing = await db.scalar(select(TaskSource.id).where(*conditions).limit(1))
    return existing is not None


async def task_counts(db: AsyncSession) -> dict[UUID, int]:
    """source_id → number of tasks referencing it (one grouped query)."""
    from app.domains.tasks.models import Task

    rows = await db.execute(
        select(Task.source_id, func.count(Task.id))
        .where(Task.source_id.is_not(None))
        .group_by(Task.source_id)
    )
    return {source_id: count for source_id, count in rows.all()}


async def task_count(db: AsyncSession, source_id: UUID) -> int:
    from app.domains.tasks.models import Task

    count = await db.scalar(
        select(func.count()).select_from(Task).where(Task.source_id == source_id)
    )
    return count or 0


async def create_source(db: AsyncSession, name: str) -> TaskSource:
    if await name_taken(db, name):
        raise SourceConflict("Bu nomdagi manba allaqachon mavjud")
    source = TaskSource(name=name)
    db.add(source)
    try:
        await db.commit()
    except IntegrityError:
        # Lost the race against a concurrent create — the lower(name) index
        # caught what the pre-check could not.
        await db.rollback()
        raise SourceConflict("Bu nomdagi manba allaqachon mavjud") from None
    await db.refresh(source)
    return source


async def rename_source(db: AsyncSession, source: TaskSource, name: str) -> TaskSource:
    if await name_taken(db, name, exclude_id=source.id):
        raise SourceConflict("Bu nomdagi manba allaqachon mavjud")
    source.name = name
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise SourceConflict("Bu nomdagi manba allaqachon mavjud") from None
    await db.refresh(source)
    return source


async def delete_source(db: AsyncSession, source: TaskSource) -> None:
    count = await task_count(db, source.id)
    if count:
        raise SourceConflict(
            f"Bu manba {count} ta topshiriqda ishlatilmoqda — o'chirib bo'lmaydi. "
            "Nomini tahrirlash mumkin."
        )
    await db.delete(source)
    try:
        await db.commit()
    except IntegrityError:
        # A task started referencing it between the count and the delete.
        await db.rollback()
        raise SourceConflict(
            "Bu manba topshiriqda ishlatilmoqda — o'chirib bo'lmaydi."
        ) from None
