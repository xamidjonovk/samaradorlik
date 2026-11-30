"""Problem Case bounded context.

The package intentionally owns the investigation state machine; integrations
(notifications, task-response outbox and AI council) are adapters registered by
the application layer.
"""
