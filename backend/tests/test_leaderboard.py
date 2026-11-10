"""Leaderboard (§B6.5, AC 17): ordering, competition rank, exclusions, `me`."""

from __future__ import annotations

from sqlalchemy import select

from app.models import User
from app.services.content import chapter_infos
from conftest import ApiClient, login_admin, register

CH1 = "ch1_bach_dang_938"
CH2 = "ch2_nguyen_mong_3"


def _score(client, chapter, questions, timeline=0, speed=0):
    """PUT a completed chapter whose answers and timeline order justify the breakdown (the server recomputes the
    question and timeline points, L1): questions // 100 first-try answers, timeline 300 = sorted, 0 = reversed."""
    assert questions % 100 == 0 and timeline in (0, 300)
    with client.app.state.db.SessionLocal() as s:
        info = chapter_infos(s, client.app.state.bundle_cache)[chapter]
    right = {"correct": True, "attempts": 1, "hint_used": False}
    order = sorted(info.timeline_event_ids, key=lambda e: info.sort_keys[e], reverse=timeline == 0)
    body = {
        "completed_locations": list(info.location_ids), "fragments": [],
        "answers": {q: dict(right) for q in info.scored_question_ids[: questions // 100]},
        "timeline_order": order, "completed": True,
        "run": {"score": questions + timeline + speed,
                "breakdown": {"questions": questions, "timeline": timeline, "speed": speed}},
        "play_time_s": 10,
    }
    resp = client.put(f"/api/progress/chapters/{chapter}", json=body)
    assert resp.status_code == 200, resp.text


def _player(app_client, name):
    c = ApiClient(app_client.app)
    assert register(c, name).status_code == 201
    return c


def test_ordering_ties_and_me(client):
    a = _player(client, "alpha")
    b = _player(client, "bravo")
    c = _player(client, "charlie")
    d = _player(client, "delta")
    _player(client, "noprogress")
    _score(a, CH1, 600, 300, 0)      # 900 = perfect without speed -> 3 stars (L2)
    _score(b, CH1, 300, 300, 0)      # 600 -> 1 star
    _score(b, CH2, 300, 0, 0)        # +300 -> 900 total, 1 star
    _score(c, CH1, 600, 300, 0)      # 900, 3 stars (tie with alpha, later update)
    _score(d, CH1, 100, 0, 0)        # 100, 0 stars

    data = client.get("/api/leaderboard").json()
    names = [i["display_name"] for i in data["items"]]
    assert names == ["Người chơi alpha", "Người chơi charlie", "Người chơi bravo", "Người chơi delta"]
    assert [i["rank"] for i in data["items"]] == [1, 1, 3, 4]
    assert data["items"][0]["total_score"] == 900 and data["items"][0]["total_stars"] == 3
    assert data["me"] is None  # anonymous caller

    me = b.get("/api/leaderboard", params={"limit": 1}).json()
    assert len(me["items"]) == 1
    assert me["me"]["rank"] == 3 and me["me"]["total_score"] == 900
    assert _player(client, "late").get("/api/leaderboard").json()["me"] is None


def test_excludes_admins_and_disabled(client):
    p = _player(client, "visible")
    q = _player(client, "hidden")
    _score(p, CH1, 100)
    _score(q, CH1, 600)
    with client.app.state.db.SessionLocal() as s:
        s.scalar(select(User).where(User.username == "hidden")).is_active = False
        s.commit()
    admin = ApiClient(client.app)
    login_admin(admin)
    _score(admin, CH1, 600, 300, 200)
    data = admin.get("/api/leaderboard").json()
    assert [i["display_name"] for i in data["items"]] == ["Người chơi visible"]
    assert data["me"] is None  # admins are never ranked


def test_limit_bounds(client):
    assert client.get("/api/leaderboard", params={"limit": 0}).status_code == 422
    assert client.get("/api/leaderboard", params={"limit": 101}).status_code == 422
    assert client.get("/api/leaderboard", params={"limit": 100}).status_code == 200
