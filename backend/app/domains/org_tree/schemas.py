from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


class OrgEmployee(BaseModel):
    """Xodim tugun — bo'lim ostidagi barg."""

    id: UUID
    full_name: str
    role: str
    level: int
    score: int
    is_head: bool = False
    # Joriy (IN_PROGRESS) topshiriqlar soni — "kim nima qilyapti".
    in_progress_count: int = 0


class OrgDeptNode(BaseModel):
    """Bo'lim tugun — ichida xodimlar + ichki bo'limlar."""

    id: UUID
    name: str
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None
    # Ushbu bo'limning bevosita faol a'zolari soni.
    member_count: int = 0
    members: List[OrgEmployee] = []
    children: List["OrgDeptNode"] = []


class OrgTreeResponse(BaseModel):
    # scope: "all" (rahbar/super_admin) yoki "department" (bo'lim boshlig'i va boshqalar).
    scope: str
    roots: List[OrgDeptNode] = []
