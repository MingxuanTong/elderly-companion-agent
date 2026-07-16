from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./roleplay_chat.db")
    app_secret: str = os.getenv("APP_SECRET", "local-development-secret-change-me")
    data_encryption_key: str = os.getenv("DATA_ENCRYPTION_KEY", "")
    invite_codes: str = os.getenv("INVITE_CODES", "student-001:demo001,student-002:demo002")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "change-me")
    consent_version: str = os.getenv("CONSENT_VERSION", "2026-07-v1")
    cookie_secure: bool = _bool_env("COOKIE_SECURE", False)
    session_hours: int = int(os.getenv("SESSION_HOURS", "12"))
    max_message_chars: int = int(os.getenv("MAX_MESSAGE_CHARS", "2000"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
    environment: str = os.getenv("APP_ENV", "development")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


settings = Settings()
