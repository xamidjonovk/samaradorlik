"""Shared identity seam.

Cross-domain identity reads (department chain walks, role lookups) live here
so domain code (tasks, blockers, etc.) does not import the users/departments
ORM models directly. Implementation uses raw SQL via SQLAlchemy `text()` to
avoid pulling app.domains.* into app.shared (forbidden by import-linter
contract 1).
"""
from app.shared.identity.lookup import (
    DepartmentNode,
    find_active_rahbar_ids,
    walk_department_chain,
)
from app.shared.identity.telegram_linked import (
    WithTelegramLinked,
    derive_telegram_linked,
)

__all__ = [
    "DepartmentNode",
    "find_active_rahbar_ids",
    "walk_department_chain",
    "WithTelegramLinked",
    "derive_telegram_linked",
]
