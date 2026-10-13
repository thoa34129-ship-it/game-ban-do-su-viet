"""DATABASE_URL normalization (§B10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.db import BACKEND_DIR, normalize_url


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("postgres://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgresql://u:p@h/db?sslmode=require", "postgresql+psycopg://u:p@h/db?sslmode=require"),
        ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
        ("sqlite:////app/var/bando.db", "sqlite:////app/var/bando.db"),
    ],
)
def test_normalize(raw, expected):
    assert normalize_url(raw) == expected


def test_sqlite_relative_resolves_under_backend():
    url = normalize_url("sqlite:///./bando.db")
    assert url == "sqlite:///" + (BACKEND_DIR / "bando.db").resolve().as_posix()
    assert Path(url.removeprefix("sqlite:///")).parent == BACKEND_DIR.resolve()
