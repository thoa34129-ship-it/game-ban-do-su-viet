"""Analytics ingest (§B6.6, N8) and the admin summary (§B6.7)."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import AnalyticsEvent, Progress, ReviewItem, User
from app.services.analytics import summary
from conftest import ApiClient, login_admin, register

SID = str(uuid.uuid4())


def _ev(name="session_start", ts=None, **kw):
    return {"name": name, "ts": int(time.time() * 1000) if ts is None else ts, "chapter_id": None, "payload": {}, **kw}


def _rows(client):
    with client.app.state.db.SessionLocal() as s:
        return list(s.scalars(select(AnalyticsEvent).order_by(AnalyticsEvent.id)))


def test_anonymous_batch_accepted(client):
    resp = client.post("/api/analytics/events", json={"session_id": SID, "events": [_ev(), _ev("hint_used")]})
    assert resp.status_code == 202 and resp.json() == {"accepted": 2}
    rows = _rows(client)
    assert [r.name for r in rows] == ["session_start", "hint_used"] and rows[0].user_id is None


def test_logged_in_user_attached(client):
    uid = register(client, "analytic").json()["user"]["id"]
    client.post("/api/analytics/events", json={"session_id": SID, "events": [_ev(chapter_id="ch1_bach_dang_938")]})
    rows = _rows(client)
    assert rows[-1].user_id == uid and rows[-1].chapter_id == "ch1_bach_dang_938"


def test_whitelist_payload_and_batch_limits(client):
    def post(events, sid=SID):
        return client.post("/api/analytics/events", json={"session_id": sid, "events": events})

    assert post([_ev("hack")]).status_code == 422
    assert post([_ev(payload={"x": "a" * 2100})]).status_code == 422
    assert post([_ev(payload={"x": "a" * 1900})]).status_code == 202
    assert post([]).status_code == 422
    assert post([_ev() for _ in range(51)]).status_code == 422
    assert post([_ev() for _ in range(50)]).status_code == 202
    assert post([_ev()], sid="khong-phai-uuid").status_code == 422
    # a whole batch is rejected when one event is invalid
    before = len(_rows(client))
    assert post([_ev(), _ev("hack")]).status_code == 422
    assert len(_rows(client)) == before


def test_ts_bounds_never_500(client):
    def post(ts):
        return client.post("/api/analytics/events", json={"session_id": SID, "events": [_ev(ts=ts)]})

    assert post(10**15).status_code == 422
    assert post(-1).status_code == 422
    old = int((time.time() - 30 * 86400) * 1000)
    assert post(old).status_code == 202
    assert post(4102444800000).status_code == 202
    rows = _rows(client)
    now = datetime.now(timezone.utc)
    for row in rows[-2:]:
        assert abs((row.client_ts - now).total_seconds()) < 60  # replaced by server time
    recent = int((time.time() - 3600) * 1000)
    assert post(recent).status_code == 202
    assert abs(_rows(client)[-1].client_ts.timestamp() * 1000 - recent) < 2


def test_rate_limit(make_client):
    client = make_client(RATE_LIMIT_ANALYTICS="2/60")
    body = {"session_id": SID, "events": [_ev()]}
    assert client.post("/api/analytics/events", json=body).status_code == 202
    assert client.post("/api/analytics/events", json=body).status_code == 202
    resp = client.post("/api/analytics/events", json=body)
    assert resp.status_code == 429 and "retry-after" in resp.headers


def test_summary_empty_dataset(client):
    with client.app.state.db.SessionLocal() as s:
        data = summary(s, 7)
    assert len(data["daily_sessions"]) == 7
    assert all(d["sessions"] == 0 for d in data["daily_sessions"])
    assert [c["avg_best_score"] for c in data["chapters"]] == [0.0, 0.0, 0.0]
    assert data["most_missed_questions"] == []
    assert data["users"]["admins"] == 1


def test_summary_metrics_on_hand_built_dataset(client):
    p1 = ApiClient(client.app)
    u1 = register(p1, "sum1").json()["user"]["id"]
    p2 = ApiClient(client.app)
    u2 = register(p2, "sum2").json()["user"]["id"]
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with client.app.state.db.SessionLocal() as s:
        def ev(name, sid, user, days_ago):
            at = now - timedelta(days=days_ago)
            s.add(AnalyticsEvent(user_id=user, session_id=sid, name=name, chapter_id=None, payload={},
                                 client_ts=at, created_at=at))
        ev("session_start", "s1", u1, 0)
        ev("session_start", "s1", u1, 0)       # same session twice: counted once
        ev("session_start", "s2", None, 0)
        ev("session_start", "s3", u2, 2)
        ev("hint_used", "s3", u2, 2)
        ev("session_start", "s4", u2, 20)      # outside the period
        s.add(Progress(user_id=u1, chapter_id="ch1_bach_dang_938", completed_locations=["l1_dai_la"],
                       fragments=[], answers={}, completed=True, best_score=900, stars=2, play_time_s=1))
        s.add(Progress(user_id=u2, chapter_id="ch1_bach_dang_938", completed_locations=[], fragments=[],
                       answers={}, completed=False, best_score=300, stars=0, play_time_s=1))
        s.add(ReviewItem(user_id=u1, question_id="q1_dai_la_931", box=1, last_seen_session=1, wrong_count=3))
        s.add(ReviewItem(user_id=u2, question_id="q1_dai_la_931", box=1, last_seen_session=1, wrong_count=3))
        s.add(ReviewItem(user_id=u2, question_id="q1_ai_chau_938", box=1, last_seen_session=1, wrong_count=5))
        s.add(ReviewItem(user_id=u1, question_id="q1_co_loa_kinh_do", box=1, last_seen_session=1, wrong_count=5))
        s.commit()

    admin = ApiClient(client.app)
    login_admin(admin)
    data = admin.get("/api/admin/analytics/summary", params={"days": 7}).json()
    assert data["period_days"] == 7
    assert data["users"]["total"] == 3 and data["users"]["new_in_period"] == 3
    assert data["active_players_in_period"] == 2
    assert data["events_by_name"] == {"session_start": 4, "hint_used": 1}
    daily = data["daily_sessions"]
    assert len(daily) == 7 and daily == sorted(daily, key=lambda d: d["date"])
    assert daily[-1] == {"date": now.strftime("%Y-%m-%d"), "sessions": 2}
    assert daily[-3]["sessions"] == 1
    ch1 = data["chapters"][0]
    assert ch1["players_started"] == 1 and ch1["players_completed"] == 1
    assert ch1["avg_best_score"] == 600.0 and ch1["avg_stars"] == 1.0
    assert data["chapters"][1]["avg_best_score"] == 0.0
    missed = data["most_missed_questions"]
    assert [m["question_id"] for m in missed] == ["q1_dai_la_931", "q1_ai_chau_938", "q1_co_loa_kinh_do"]
    assert missed[0]["total_wrong"] == 6 and missed[0]["players"] == 2 and missed[0]["prompt"]
    assert admin.get("/api/admin/analytics/summary", params={"days": 91}).status_code == 422

    with client.app.state.db.SessionLocal() as s:
        s.get(User, u2).is_active = False
        s.commit()
    data = admin.get("/api/admin/analytics/summary").json()
    assert data["chapters"][0]["avg_best_score"] == 900.0  # disabled players excluded
