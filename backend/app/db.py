"""Database layer (§B10): URL normalization, engine/session factory, UTC datetimes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Request
from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.types import TypeDecorator

BACKEND_DIR = Path(__file__).resolve().parent.parent

_SQLITE_RELATIVE = "sqlite:///./"


def normalize_url(url: str, backend_dir: Path = BACKEND_DIR) -> str:
    """postgres:// and postgresql:// -> postgresql+psycopg://; sqlite:///./x -> absolute path under backend/."""
    url = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    if url.startswith(_SQLITE_RELATIVE):
        rest = url[len(_SQLITE_RELATIVE):]
        return "sqlite:///" + (backend_dir / rest).resolve().as_posix()
    return url


def _sqlite_pragma(dbapi_conn, _record) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def make_engine(url: str) -> Engine:
    url = normalize_url(url)
    if url.startswith("sqlite"):
        engine = create_engine(url, pool_pre_ping=True, connect_args={"check_same_thread": False})
        event.listen(engine, "connect", _sqlite_pragma)
        return engine
    return create_engine(url, pool_pre_ping=True)


class Database:
    """One engine + session factory per app instance (tests build one per test)."""

    def __init__(self, url: str) -> None:
        self.url = normalize_url(url)
        self.engine = make_engine(url)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

    def dispose(self) -> None:
        self.engine.dispose()


def get_db(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.db.SessionLocal()
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Aware-UTC datetimes on every backend (SQLite returns naive values, psycopg aware ones)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:  # programming error: never store naive datetimes
            raise ValueError("naive datetime")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def iso_z(dt: datetime | None) -> str | None:
    """The only datetime serializer used by API responses."""
    return None if dt is None else dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
