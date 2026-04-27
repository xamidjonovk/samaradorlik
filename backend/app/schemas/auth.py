# DDD migration shim — canonical home is app.domains.auth.schemas.
from app.domains.auth.schemas import (  # noqa: F401
    BootstrapLoginResponse,
    LoginRequest,
    RefreshRequest,
    Setup2FAResponse,
    TokenResponse,
    UserBrief,
    Verify2FARequest,
)

__all__ = [
    "BootstrapLoginResponse",
    "LoginRequest",
    "RefreshRequest",
    "Setup2FAResponse",
    "TokenResponse",
    "UserBrief",
    "Verify2FARequest",
]
