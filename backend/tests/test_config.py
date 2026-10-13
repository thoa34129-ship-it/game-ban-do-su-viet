"""Settings (§B14.1, AC 22)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings, parse_rate


def test_production_short_secret_raises():
    with pytest.raises(ValidationError, match="SECRET_KEY must be ≥32 chars in production"):
        Settings(_env_file=None, APP_ENV="production", SECRET_KEY="short")


def test_production_missing_secret_raises(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="production")


def test_production_defaults():
    s = Settings(_env_file=None, APP_ENV="production", SECRET_KEY="x" * 32)
    assert s.COOKIE_SECURE is True
    assert s.TRUSTED_PROXY_HOPS == 1
    dev = Settings(_env_file=None, APP_ENV="development", SECRET_KEY="y" * 40)
    assert dev.COOKIE_SECURE is False
    assert dev.TRUSTED_PROXY_HOPS == 0
    assert dev.session_max_age == 7 * 86400


def test_rate_limits_from_env(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN_IP", "3/60")
    s = Settings(_env_file=None, SECRET_KEY="z" * 40)
    assert s.rate("login_ip") == (3, 60)
    assert s.rate("register") == (30, 3600)
    assert parse_rate(" 100 / 60 ") == (100, 60)


@pytest.mark.parametrize("bad", ["abc", "10", "0/60", "5/0", "-1/60"])
def test_invalid_rate_limit_is_fatal(bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, SECRET_KEY="z" * 40, RATE_LIMIT_ANALYTICS=bad)


def test_paths_relative_to_backend():
    s = Settings(_env_file=None, SECRET_KEY="z" * 40)
    assert (s.TEMPLATES_DIR / "base.html").is_file()
    assert (s.STATIC_DIR / "css" / "app.css").is_file()
    assert (s.DATA_DIR / "sources.json").is_file()
