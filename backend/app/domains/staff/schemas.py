from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class StaffMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    job_title: str | None = None
    role: str
    avatar_key: str | None = None
    # Stream-proxy path, not a presigned MinIO URL: minio:9000 is internal-only
    # and unreachable from the browser. Mirrors users/schemas.py UserOut.
    avatar_url: str | None = None
    is_dept_head: bool = False
    reports: list["StaffMember"] = []


class StaffDeptNode(BaseModel):
    id: uuid.UUID
    name: str
    code: str | None = None
    parent_id: uuid.UUID | None = None
    member_count: int = 0
    heads: list[StaffMember] = []
    children: list["StaffDeptNode"] = []


class StaffTreeResponse(BaseModel):
    scope: Literal["all", "department"]
    roots: list[StaffDeptNode] = []


class ActivityDay(BaseModel):
    day: date
    score: int
    count: int
    breakdown: dict[str, int] = {}


class ActivitySeries(BaseModel):
    user_id: uuid.UUID | None = None
    dept_id: uuid.UUID | None = None
    date_from: date
    date_to: date
    days: list[ActivityDay] = []
    total_score: int = 0


class ManagerAssignRequest(BaseModel):
    manager_id: uuid.UUID | None = None


class StaffRankedUser(BaseModel):
    """One user's standing in the summary leaderboard."""

    id: uuid.UUID
    full_name: str
    job_title: str | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    avatar_key: str | None = None
    # Stream-proxy path, same convention as StaffMember/UserOut — minio:9000 is
    # internal-only, so a raw key or presigned URL would not load in a browser.
    avatar_url: str | None = None
    score: int = 0
    count: int = 0
    active_days: int = 0
    # Per-day scores oldest→newest over the window, for the sparkline.
    trend: list[int] = []


class StaffRankedDept(BaseModel):
    """One department's aggregated standing in the summary leaderboard.

    `score` is the subtree total; `avg_score` divides by in-scope members so a
    small unit is not automatically outranked by a large one.
    """

    id: uuid.UUID
    name: str
    code: str | None = None
    member_count: int = 0
    score: int = 0
    avg_score: float = 0.0
    active_days: int = 0
    trend: list[int] = []


class StaffSummaryTotals(BaseModel):
    total_staff: int = 0
    active_staff: int = 0        # users with >=1 weighted action in the window
    inactive_staff: int = 0      # in scope but silent for the whole window
    total_departments: int = 0
    total_score: int = 0
    total_actions: int = 0
    avg_score_per_staff: float = 0.0


class StaffSummaryResponse(BaseModel):
    scope: Literal["all", "department"]
    date_from: date
    date_to: date
    totals: StaffSummaryTotals
    top_users: list[StaffRankedUser] = []
    low_users: list[StaffRankedUser] = []
    top_departments: list[StaffRankedDept] = []
    low_departments: list[StaffRankedDept] = []


class StaffInactiveLogin(BaseModel):
    """Tizimga kirmayotgan bitta xodim.

    `days_since` — oxirgi kirgan kunidan beri o'tgan to'liq kunlar.
    `last_login_at` NULL bo'lsa (umuman kirmagan) `days_since` ham NULL
    bo'ladi; bunday xodim ro'yxatning eng tepasida turadi — «hech qachon»
    har qanday raqamdan uzoqroq.
    """

    id: uuid.UUID
    full_name: str
    job_title: str | None = None
    role: str
    phone: str | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    avatar_key: str | None = None
    # Stream-proxy path, StaffMember/StaffRankedUser bilan bir xil kelishuv.
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    days_since: int | None = None


class StaffInactiveLoginsResponse(BaseModel):
    scope: Literal["all", "department"]
    #: Ro'yxatga tushish uchun kerakli eng kam kunlik jimlik (0 = chegara yo'q).
    min_days: int = 0
    #: Chegaraga tushgan xodimlar soni — `items` limit bilan qirqilgan bo'lishi
    #: mumkin, bu esa to'liq son.
    total: int = 0
    items: list[StaffInactiveLogin] = []


class MemberTaskStats(BaseModel):
    """Bitta xodimning topshiriq holati.

    Ta'riflar `users/api._build_performance` bilan AYNAN bir xil, shuning
    uchun profil sahifasidagi son bilan bu yerdagi son hech qachon
    bir-biriga zid bo'lmaydi:
      • `total`     — biriktirilgan topshiriqlar (bekor qilingan/arxivlangani
                      hisobga olinmaydi)
      • `completed` — TaskAssignee.status == COMPLETED
      • `open`      — total - completed, ya'ni bajarilmagani
      • `overdue`   — yopilmagan DELAYED bayrog'i bor topshiriqlar
    """
    user_id: uuid.UUID
    total: int = 0
    completed: int = 0
    open: int = 0
    in_progress: int = 0
    in_review: int = 0
    overdue: int = 0


class MemberTaskStatsResponse(BaseModel):
    items: list[MemberTaskStats] = []


StaffMember.model_rebuild()
StaffDeptNode.model_rebuild()
