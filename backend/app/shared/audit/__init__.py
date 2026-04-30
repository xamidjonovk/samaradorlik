"""In-process audit publisher seam.

Domains emit an AuditEvent via publisher.publish; the audit domain registers
a consumer at startup that materializes the event into an AuditLog row on
the caller's session. Keeps app.shared free of app.domains imports while
letting any aggregate record audit-trail entries without a direct dependency
on app.domains.audit.models.
"""
from app.shared.audit import publisher
from app.shared.audit.events import AuditEvent

__all__ = [
    "AuditEvent",
    "publisher",
]
