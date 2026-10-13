"""Application settings (§B14.1).

Read from the environment and from `.env` files at the repo root and in `backend/` (the latter wins).
Paths default relative to the `app` package parent, so the same code works in the repo (`backend/`) and in the
Docker image (`/app`).
"""

from __future__ import annotations

import logging
import re
import secrets
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "1.0.0"

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DEV_SECRET_FILE = BACKEND_DIR / ".dev_secret_key"

# Placeholder used in .env.example; a bootstrap admin with this password logs a WARNING.
EXAMPLE_ADMIN_PASSWORD = "doi-mat-khau-nay-123"

_RATE_RE = re.compile(r"^\s*(\d+)\s*/\s*(\d+)\s*$")

log = logging.getLogger("app.config")


def parse_rate(value: str) -> tuple[int, int]:
    """'<count>/<seconds>' -> (count, seconds); both must be positive."""
    m = _RATE_RE.match(value or "")
    if not m or int(m.group(1)) <= 0 or int(m.group(2)) <= 0:
        raise ValueError(f"giới hạn tần suất không hợp lệ: {value!r} (dạng <số lần>/<số giây>)")
    return int(m.group(1)), int(m.group(2))


def _dev_secret() -> str:
    try:
        value = DEV_SECRET_FILE.read_text(encoding="utf-8").strip()
        if len(value) >= 32:
            return value
    except OSError:
        pass
    value = secrets.token_urlsafe(48)
    try:
        DEV_SECRET_FILE.write_text(value, encoding="utf-8")
    except OSError:  # read-only checkout: keep the generated key for this process only
        pass
    log.warning("SECRET_KEY chưa đặt: dùng khóa phát triển lưu tại %s", DEV_SECRET_FILE)
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    SECRET_KEY: str = ""
    DATABASE_URL: str = "sqlite:///./bando.db"
    COOKIE_SECURE: bool | None = None
    SESSION_DAYS: int = 7
    ADMIN_EMAIL: str | None = None
    ADMIN_USERNAME: str | None = None
    ADMIN_PASSWORD: str | None = None
    ADMIN_DISPLAY_NAME: str | None = None
    DATA_DIR: Path = REPO_DIR / "data"
    GAME_BUILD_DIR: Path = REPO_DIR / "game" / "build" / "web"
    TEMPLATES_DIR: Path = BACKEND_DIR / "templates"
    STATIC_DIR: Path = BACKEND_DIR / "static"
    LOG_LEVEL: str = "INFO"
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_LOGIN_IP: str = "10/60"
    RATE_LIMIT_LOGIN_ACCOUNT: str = "5/900"
    RATE_LIMIT_REGISTER: str = "30/3600"
    RATE_LIMIT_ANALYTICS: str = "120/60"
    TRUSTED_PROXY_HOPS: int | None = None
    SEED_ON_STARTUP: Literal["never", "if_empty", "upsert"] = "if_empty"

    @field_validator("RATE_LIMIT_LOGIN_IP", "RATE_LIMIT_LOGIN_ACCOUNT", "RATE_LIMIT_REGISTER", "RATE_LIMIT_ANALYTICS")
    @classmethod
    def _check_rate(cls, v: str) -> str:
        parse_rate(v)
        return v

    @field_validator("SESSION_DAYS")
    @classmethod
    def _check_days(cls, v: int) -> int:
        if not 1 <= v <= 365:
            raise ValueError("SESSION_DAYS phải trong khoảng 1–365")
        return v

    @model_validator(mode="after")
    def _finalize(self) -> "Settings":
        if self.is_production:
            if len(self.SECRET_KEY or "") < 32:
                raise ValueError("SECRET_KEY must be ≥32 chars in production")
        elif not self.SECRET_KEY:
            self.SECRET_KEY = _dev_secret()
        if self.COOKIE_SECURE is None:
            self.COOKIE_SECURE = self.is_production
        if self.TRUSTED_PROXY_HOPS is None:
            self.TRUSTED_PROXY_HOPS = 1 if self.is_production else 0
        if self.TRUSTED_PROXY_HOPS < 0:
            raise ValueError("TRUSTED_PROXY_HOPS phải ≥ 0")
        return self

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() == "production"

    @property
    def session_max_age(self) -> int:
        return self.SESSION_DAYS * 86400

    def rate(self, name: str) -> tuple[int, int]:
        """name in {'login_ip', 'login_account', 'register', 'analytics'} -> (count, seconds)."""
        return parse_rate(getattr(self, f"RATE_LIMIT_{name.upper()}"))
