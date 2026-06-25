"""Task-flow assignment rules — ORM model.

A TaskFlowRule answers: given an *assigner* (the task creator), which users are
they allowed to put on a task's assignee list? Rules are matched by the
assigner's role and/or department; the most specific enabled rule wins. When no
rule matches, the service falls back to a safe built-in default (see service.py).
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.core.rbac import Role
from app.shared.db.session import Base


class TaskFlowRule(Base):
    __tablename__ = "task_flow_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    # Scope — the rule applies to an assigner when BOTH match (NULL = wildcard).
    scope_role: Mapped[Role | None] = mapped_column(SAEnum(Role), index=True)
    scope_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), index=True
    )

    # Allowed assignee seniority band (User.level: 1=highest .. 9=lowest).
    min_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_level: Mapped[int] = mapped_column(Integer, nullable=False, default=9)

    # When false, assignees are restricted to the assigner's department subtree.
    allow_cross_dept: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # When false (default), the creator is excluded from their own assignee list.
    allow_assign_creator: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Lower wins among rules of equal specificity.
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TaskFlowRule {self.name} role={self.scope_role} dept={self.scope_department_id}>"
