"""Telegram domain.

Phase 1 (samaradorlik-47k): account linking — a platform user is bound to
their Telegram account via a server-issued nonce deeplink plus a verified
contact share.

Phase 2 (samaradorlik-0z6): Telegram becomes a task surface. Voice messages
become tasks through the Virtual Office pipeline, inline buttons drive status
moves / responses / review decisions, and platform notification events are
mirrored to the chat. Every action resolves the Telegram sender to a platform
user and calls the same backend handler the web API uses.
"""
from app.domains.telegram.consumer import install as _install_telegram_fanout

# Registered here for the same reason as the notifications consumer: app.main
# imports this package at startup, so the handler is attached to the shared
# publisher before the first request is served.
_install_telegram_fanout()
