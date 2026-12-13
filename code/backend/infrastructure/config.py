"""Runtime settings read from environment variables."""
from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field

DEV_SECRET = "dev-only-secret-change-me-in-production-0123456789"


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv(
        "FEBOS_DATABASE_URL", "sqlite:///./febos.db"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("FEBOS_JWT_SECRET", DEV_SECRET))
    token_ttl_hours: int = field(default_factory=lambda: int(os.getenv("FEBOS_TOKEN_TTL_HOURS", "8")))
    notifier_channel: str = field(default_factory=lambda: os.getenv("FEBOS_NOTIFIER", "console_sms"))


def get_settings() -> Settings:
    settings = Settings()
    if settings.jwt_secret == DEV_SECRET:
        warnings.warn("FEBOS_JWT_SECRET not set: using the development secret.", stacklevel=2)
    return settings
