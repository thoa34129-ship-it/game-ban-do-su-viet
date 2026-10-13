"""UTCDateTime / iso_z (M4, AC 27)."""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, insert, select
from sqlalchemy.exc import StatementError

from app.db import UTCDateTime, iso_z, make_engine, utcnow
from app.services.analytics import client_time
from conftest import register

ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


@pytest.fixture
def engine(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL") or "sqlite:///" + (tmp_path / "types.db").as_posix()
    eng = make_engine(url)
    yield eng
    eng.dispose()


def _table():
    md = MetaData()
    t = Table("dt_roundtrip", md, Column("id", Integer, primary_key=True), Column("at", UTCDateTime))
    return md, t


def test_utc_roundtrip_is_aware(engine):
    md, t = _table()
    md.create_all(engine)
    value = datetime(2025, 1, 1, 19, 30, 5, tzinfo=timezone(timedelta(hours=7)))
    with engine.begin() as conn:
        conn.execute(insert(t).values(id=1, at=value))
        got = conn.execute(select(t.c.at)).scalar_one()
    assert got.tzinfo is timezone.utc
    assert got == value
    md.drop_all(engine)


def test_naive_bind_raises(engine):
    md, t = _table()
    md.create_all(engine)
    with pytest.raises(StatementError):
        with engine.begin() as conn:
            conn.execute(insert(t).values(id=1, at=datetime(2025, 1, 1, 12, 0, 0)))
    md.drop_all(engine)


def test_iso_z_format():
    assert iso_z(datetime(2025, 1, 1, 19, 0, 0, 123456, tzinfo=timezone(timedelta(hours=7)))) == "2025-01-01T12:00:00Z"
    assert iso_z(None) is None


def test_user_out_dates_are_iso_z(client):
    from conftest import login_admin

    register(client, "datecheck")
    login_admin(client)
    items = client.get("/api/admin/users", params={"q": "datecheck"}).json()["items"]
    assert ISO_Z.match(items[0]["created_at"])
    assert ISO_Z.match(items[0]["last_login_at"])


def test_ts_window_check_has_no_type_error():
    now = utcnow()
    now_ms = int(now.timestamp() * 1000)
    assert client_time(now_ms - 1000, now) == datetime.fromtimestamp((now_ms - 1000) / 1000, tz=timezone.utc)
    assert client_time(now_ms - 30 * 86400 * 1000, now) is now
    assert client_time(4102444800000, now) is now
