"""Task-flow bounded context.

Admin-configurable rules that gate *who may assign tasks to whom*, layered on
top of the existing department hierarchy and seniority levels. See
docs/ "Task Flow — Assignment Rules.md".
"""
from app.domains.taskflow.api import router

__all__ = ["router"]
