"""Districts domain — FastAPI router.

Prefix: /v1/districts  Tag: districts

Read-only endpoint. Returns active districts ordered by sort_order, name_uz.
Auth required (any authenticated user).
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.domains.districts.models import District
from app.domains.districts.schemas import DistrictOut
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/districts", tags=["districts"])


@router.get("/", response_model=list[DistrictOut])
async def list_districts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DistrictOut]:
    """List all active districts ordered by sort_order then name_uz."""
    result = await db.execute(
        select(District)
        .where(District.is_active.is_(True))
        .order_by(District.sort_order.asc(), District.name_uz.asc())
    )
    districts = result.scalars().all()
    return [DistrictOut.model_validate(d) for d in districts]
