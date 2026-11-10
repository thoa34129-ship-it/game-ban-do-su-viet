"""Progress merge, review and guest import (§B6.4, §B15, H1). The case table is shared with the game."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.models import Progress, User
from app.services.content import chapter_infos
from app.services.progress import merge_record
from conftest import PROGRESS_CASES, register

CASES = json.loads(PROGRESS_CASES.read_text(encoding="utf-8"))["cases"]
CH1 = "ch1_bach_dang_938"
ALL_L1 = ["l1_dai_la", "l1_ai_chau", "l1_cua_bien", "l1_bach_dang", "l1_co_loa"]
TL1 = [
    "ev_931_duong_dinh_nghe", "ev_937_kieu_cong_tien", "ev_938_ngo_quyen_ra_bac",
    "ev_938_dong_coc", "ev_938_tran_bach_dang", "ev_939_xung_vuong",
]
Q1 = ["q1_dai_la_931", "q1_ai_chau_938", "q1_cua_bien_hoang_thao", "q1_bach_dang_thuy_trieu", "q1_bach_dang_thu_tu",
      "q1_co_loa_kinh_do"]
RIGHT = {"correct": True, "attempts": 1, "hint_used": False}
ANS1 = {q: dict(RIGHT) for q in Q1}
CH3 = "ch3_lam_son"


def payload(**kw) -> dict:
    base = {
        "completed_locations": [], "fragments": [], "answers": {}, "timeline_order": None,
        "completed": False, "run": None, "play_time_s": 0,
    }
    base.update(kw)
    return base


def _seed_record(client, user_id: int, record: dict) -> None:
    with client.app.state.db.SessionLocal() as s:
        for row in s.scalars(select(Progress).where(Progress.user_id == user_id)):
            s.delete(row)
        s.flush()
        if record is not None:
            fields = {k: v for k, v in record.items() if k != "chapter_id"}
            s.add(Progress(user_id=user_id, chapter_id=record["chapter_id"], **fields))
        s.commit()


@pytest.fixture
def player(client):
    resp = register(client, "progress")
    assert resp.status_code == 201
    return resp.json()["user"]["id"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_case_table_pure(client, case):
    with client.app.state.db.SessionLocal() as s:
        info = chapter_infos(s, client.app.state.bundle_cache)[case["chapter_id"]]
    merged = merge_record(case["record_before"], case["payload"], info)
    for key, value in case["expected"].items():
        assert merged[key] == value, (case["name"], key)


def test_case_table_via_api(client, player):
    for case in CASES:
        _seed_record(client, player, case["record_before"])
        resp = client.put(f"/api/progress/chapters/{case['chapter_id']}", json=case["payload"])
        assert resp.status_code == 200, (case["name"], resp.text)
        body = resp.json()
        for key, value in case["expected"].items():
            assert body[key] == value, (case["name"], key)
        assert body["updated_at"].endswith("Z")


def test_merge_monotonic(client, player):
    """H1: after a completed high-score PUT, a worse PUT changes nothing that matters."""
    fragments = [f"f1_{x[3:]}" for x in ALL_L1]
    best = payload(
        completed_locations=ALL_L1, fragments=fragments, timeline_order=TL1, completed=True, answers=ANS1,
        run={"score": 1050, "breakdown": {"questions": 600, "timeline": 300, "speed": 150}}, play_time_s=800,
    )
    first = client.put(f"/api/progress/chapters/{CH1}", json=best).json()
    assert first["completed"] is True and first["best_score"] == 1050 and first["stars"] == 3
    worse = payload(
        completed_locations=["l1_dai_la"], completed=False,
        run={"score": 300, "breakdown": {"questions": 100, "timeline": 0, "speed": 200}}, play_time_s=30,
    )
    second = client.put(f"/api/progress/chapters/{CH1}", json=worse).json()
    for key in ("best_score", "stars", "completed", "completed_locations", "fragments", "timeline_order",
                "best_breakdown", "play_time_s"):
        assert second[key] == first[key], key
    assert sorted(second["completed_locations"]) == sorted(ALL_L1)


def test_score_mismatch_422(client, player):
    bad = payload(run={"score": 999, "breakdown": {"questions": 100, "timeline": 100, "speed": 100}})
    resp = client.put(f"/api/progress/chapters/{CH1}", json=bad)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "score_mismatch"


def test_limits_422(client, player):
    too_many = payload(completed_locations=[f"l_{i:03d}" for i in range(201)])
    assert client.put(f"/api/progress/chapters/{CH1}", json=too_many).status_code == 422
    bad_attempts = payload(answers={"q1_dai_la_931": {"correct": True, "attempts": 11, "hint_used": False}})
    assert client.put(f"/api/progress/chapters/{CH1}", json=bad_attempts).status_code == 422
    missing = payload()
    del missing["run"]
    assert client.put(f"/api/progress/chapters/{CH1}", json=missing).status_code == 422


def test_unknown_chapter_404_and_anonymous_401(client):
    assert client.put("/api/progress/chapters/ch9_khong_co", json=payload()).status_code == 401
    register(client, "p404")
    resp = client.put("/api/progress/chapters/ch9_khong_co", json=payload())
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "not_found"


def test_get_progress_totals(client, player):
    client.put(
        f"/api/progress/chapters/{CH1}",
        json=payload(completed_locations=ALL_L1, timeline_order=TL1, completed=True, answers=ANS1,
                     run={"score": 1000, "breakdown": {"questions": 600, "timeline": 300, "speed": 100}}),
    )
    client.put(  # an unfinished chapter: the run is ignored (L1)
        "/api/progress/chapters/ch2_nguyen_mong_3",
        json=payload(completed_locations=["l2_lang_son"],
                     run={"score": 400, "breakdown": {"questions": 100, "timeline": 300, "speed": 0}}),
    )
    body = client.get("/api/progress").json()
    assert set(body["chapters"]) == {CH1, "ch2_nguyen_mong_3"}
    assert body["totals"] == {"score": 1000, "stars": 3, "chapters_completed": 1}
    assert body["review"] == {"session": 0, "items": []}


def test_review_replace_drops_unknown_and_last_duplicate_wins(client, player):
    state = {
        "session": 4,
        "items": [
            {"question_id": "q1_dai_la_931", "box": 1, "last_seen_session": 3, "wrong_count": 1},
            {"question_id": "q_khong_ton_tai", "box": 1, "last_seen_session": 3, "wrong_count": 1},
            {"question_id": "q1_dai_la_931", "box": 2, "last_seen_session": 4, "wrong_count": 2},
            {"question_id": "q1_ai_chau_938", "box": 3, "last_seen_session": 4, "wrong_count": 5},
        ],
    }
    resp = client.put("/api/progress/review", json=state)
    assert resp.status_code == 200
    assert resp.json() == {
        "session": 4,
        "items": [
            {"question_id": "q1_dai_la_931", "box": 2, "last_seen_session": 4, "wrong_count": 2},
            {"question_id": "q1_ai_chau_938", "box": 3, "last_seen_session": 4, "wrong_count": 5},
        ],
    }
    # replace semantics: a later state removes items
    resp = client.put("/api/progress/review", json={"session": 5, "items": []})
    assert resp.json() == {"session": 5, "items": []}
    assert client.put("/api/progress/review", json={"session": 5, "items": [
        {"question_id": "q1_dai_la_931", "box": 4, "last_seen_session": 1, "wrong_count": 0}]}).status_code == 422


def test_import_guest_merges_with_existing_rows(client, player):
    client.put(
        f"/api/progress/chapters/{CH1}",
        json=payload(completed_locations=["l1_dai_la"],
                     run={"score": 500, "breakdown": {"questions": 200, "timeline": 300, "speed": 0}}),
    )
    client.put("/api/progress/review", json={"session": 6, "items": [
        {"question_id": "q1_dai_la_931", "box": 3, "last_seen_session": 5, "wrong_count": 1},
    ]})
    body = {
        "chapters": {
            CH1: payload(completed_locations=["l1_ai_chau"],
                         run={"score": 300, "breakdown": {"questions": 100, "timeline": 200, "speed": 0}}),
            "ch2_nguyen_mong_3": payload(completed_locations=["l2_lang_son"]),
            "ch9_khong_co": payload(),
        },
        "review": {"session": 2, "items": [
            {"question_id": "q1_dai_la_931", "box": 1, "last_seen_session": 7, "wrong_count": 0},
            {"question_id": "q1_ai_chau_938", "box": 2, "last_seen_session": 1, "wrong_count": 3},
            {"question_id": "q_khong_ton_tai", "box": 1, "last_seen_session": 1, "wrong_count": 1},
        ]},
    }
    resp = client.post("/api/progress/import-guest", json=body)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert set(data["chapters"]) == {CH1, "ch2_nguyen_mong_3"}
    assert data["chapters"][CH1]["completed_locations"] == ["l1_ai_chau", "l1_dai_la"]
    assert data["chapters"][CH1]["best_score"] == 0  # neither run belongs to a completed chapter (L1)
    review = {i["question_id"]: i for i in data["review"]["items"]}
    assert data["review"]["session"] == 6
    assert review["q1_dai_la_931"] == {"question_id": "q1_dai_la_931", "box": 1, "last_seen_session": 7, "wrong_count": 1}
    assert review["q1_ai_chau_938"]["wrong_count"] == 3
    assert "q_khong_ton_tai" not in review


def test_json_columns_get_new_objects(client, player):
    """N12: a second merge must be persisted even though lists are 'modified' (no in-place mutation)."""
    client.put(f"/api/progress/chapters/{CH1}", json=payload(completed_locations=["l1_dai_la"]))
    client.put(f"/api/progress/chapters/{CH1}", json=payload(completed_locations=["l1_co_loa"]))
    with client.app.state.db.SessionLocal() as s:
        user = s.scalar(select(User).where(User.username == "progress"))
        row = s.scalar(select(Progress).where(Progress.user_id == user.id))
        assert row.completed_locations == ["l1_co_loa", "l1_dai_la"]


# ------------------------------------------------------------------ L1: the server recomputes what it can


def _forged(cid_locations=(), answers=None, timeline=None, completed=False):
    return payload(completed_locations=list(cid_locations), answers=answers or {}, timeline_order=timeline,
                   completed=completed, play_time_s=1,
                   run={"score": 1200, "breakdown": {"questions": 700, "timeline": 300, "speed": 200}})


def test_l1_exploit_forged_score_gives_no_points_or_stars(client, player):
    """Audit L1: a fresh account PUTs ch3 with no locations and score 1200 -> nothing on the board."""
    resp = client.put(f"/api/progress/chapters/{CH3}", json=_forged())
    assert resp.status_code == 200
    body = resp.json()
    assert (body["best_score"], body["stars"], body["best_breakdown"], body["completed"]) == (0, 0, None, False)
    lb = client.get("/api/leaderboard").json()
    mine = [i for i in lb["items"] if i["user_id"] == player]
    assert not mine or (mine[0]["total_score"], mine[0]["total_stars"]) == (0, 0)


def test_l1_completed_without_answers_keeps_only_speed(client, player):
    with client.app.state.db.SessionLocal() as s:
        info = chapter_infos(s, client.app.state.bundle_cache)[CH3]
    reverse = sorted(info.timeline_event_ids, key=lambda e: info.sort_keys[e], reverse=True)
    body = client.put(f"/api/progress/chapters/{CH3}",
                      json=_forged(info.location_ids, timeline=reverse, completed=True)).json()
    assert body["completed"] is True
    assert body["best_breakdown"] == {"questions": 0, "timeline": 0, "speed": 200}
    assert (body["best_score"], body["stars"]) == (200, 0)


def test_l1_import_guest_uses_the_same_validation(client, player):
    resp = client.post("/api/progress/import-guest",
                       json={"chapters": {CH3: _forged()}, "review": {"session": 0, "items": []}})
    assert resp.status_code == 200
    data = resp.json()
    assert data["chapters"][CH3]["best_score"] == 0 and data["totals"]["score"] == 0
    bad = _forged()
    bad["run"]["score"] = 5
    resp = client.post("/api/progress/import-guest", json={"chapters": {CH3: bad}, "review": {"session": 0, "items": []}})
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "score_mismatch"


def test_l1_worse_replay_cannot_lower_best_or_its_evidence(client, player):
    best = payload(completed_locations=ALL_L1, answers=ANS1, timeline_order=TL1, completed=True,
                   run={"score": 1000, "breakdown": {"questions": 600, "timeline": 300, "speed": 100}})
    assert client.put(f"/api/progress/chapters/{CH1}", json=best).json()["best_score"] == 1000
    worse = payload(completed_locations=ALL_L1, answers={q: {"correct": False, "attempts": 2, "hint_used": True} for q in Q1},
                    timeline_order=list(reversed(TL1)), completed=True,
                    run={"score": 0, "breakdown": {"questions": 0, "timeline": 0, "speed": 0}})
    body = client.put(f"/api/progress/chapters/{CH1}", json=worse).json()
    assert (body["best_score"], body["stars"]) == (1000, 3)
    assert body["answers"] == ANS1 and body["timeline_order"] == TL1
    # the client re-sends its record (record_to_in): still accepted unchanged
    again = payload(completed_locations=ALL_L1, answers=ANS1, timeline_order=TL1, completed=True,
                    run={"score": 1000, "breakdown": {"questions": 600, "timeline": 300, "speed": 100}})
    assert client.put(f"/api/progress/chapters/{CH1}", json=again).json()["best_score"] == 1000
