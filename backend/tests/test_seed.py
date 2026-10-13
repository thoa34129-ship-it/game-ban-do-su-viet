"""Seed / upsert / reseed (§B10, AC 1, AC 24)."""

from __future__ import annotations

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import cli, seed
from app.main import StartupError, create_app
from app.models import Chapter, ContentMeta, Progress, Question, ReviewItem
from app.services.content import load_map
from conftest import DATA_DIR, make_settings, register, sqlite_url

CH1 = "ch1_bach_dang_938"
REMOVED_Q = "q1_bach_dang_thuy_trieu"
KEPT_Q = "q1_dai_la_931"


def _session(client):
    return client.app.state.db.SessionLocal()


def _play(client):
    """A player with chapter-1 progress (answers for two questions) and two review items."""
    assert register(client, "seedplayer").status_code == 201
    payload = {
        "completed_locations": ["l1_dai_la", "l1_bach_dang"],
        "fragments": ["f1_dai_la", "f1_bach_dang"],
        "answers": {
            KEPT_Q: {"correct": True, "attempts": 1, "hint_used": False},
            REMOVED_Q: {"correct": False, "attempts": 2, "hint_used": True},
        },
        "timeline_order": None,
        "completed": False,
        "run": None,
        "play_time_s": 120,
    }
    assert client.put(f"/api/progress/chapters/{CH1}", json=payload).status_code == 200
    review = {
        "session": 3,
        "items": [
            {"question_id": KEPT_Q, "box": 1, "last_seen_session": 2, "wrong_count": 1},
            {"question_id": REMOVED_Q, "box": 2, "last_seen_session": 3, "wrong_count": 2},
        ],
    }
    assert client.put("/api/progress/review", json=review).status_code == 200


def test_if_empty_seeds_exactly_three_chapters_once(tmp_path):
    url = sqlite_url(tmp_path / "fresh.db")
    with TestClient(create_app(make_settings(url, SEED_ON_STARTUP="if_empty"))) as c:
        assert len(c.get("/api/content/chapters").json()) == 3
        with c.app.state.db.SessionLocal() as s:
            s.get(Chapter, CH1).title = "Tiêu đề do quản trị sửa"
            s.commit()
    with TestClient(create_app(make_settings(url, SEED_ON_STARTUP="if_empty"))) as c:
        with c.app.state.db.SessionLocal() as s:
            assert s.get(Chapter, CH1).title == "Tiêu đề do quản trị sửa"
            assert s.scalar(select(func.count()).select_from(Chapter)) == 3


def test_upsert_noop_when_data_hash_unchanged(client):
    with _session(client) as s:
        assert s.get(ContentMeta, "data_hash") is not None
        s.get(Chapter, CH1).title = "Sửa tay"
        s.commit()
        assert seed.run(s, "upsert", DATA_DIR, client.app.state.map_geo) is None
        assert s.get(Chapter, CH1).title == "Sửa tay"


def test_reseed_keeps_progress_and_review(client):
    _play(client)
    settings = client.app.state.settings
    assert cli.main(["reseed-content"], settings=settings) == 0
    with _session(client) as s:
        assert s.scalar(select(func.count()).select_from(Progress)) == 1
        assert s.scalar(select(func.count()).select_from(ReviewItem)) == 2
        row = s.scalar(select(Progress))
        assert set(row.answers) == {KEPT_Q, REMOVED_Q}
    body = client.get("/api/progress").json()
    assert body["chapters"][CH1]["completed_locations"] == ["l1_bach_dang", "l1_dai_la"]


def test_upsert_removed_question_deletes_only_its_review_items(client, tmp_path):
    _play(client)
    data = tmp_path / "data"
    shutil.copytree(DATA_DIR, data)
    path = data / "chapters" / "ch1_bach_dang_938.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["chapter"]["questions"] = [q for q in doc["chapter"]["questions"] if q["id"] != REMOVED_Q]
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    url = client.app.state.settings.DATABASE_URL
    with TestClient(create_app(make_settings(url, SEED_ON_STARTUP="upsert", DATA_DIR=data))) as c2:
        with c2.app.state.db.SessionLocal() as s:
            assert s.get(Question, REMOVED_Q) is None
            assert s.get(Question, KEPT_Q) is not None
            assert [r.question_id for r in s.scalars(select(ReviewItem))] == [KEPT_Q]
            row = s.scalar(select(Progress))
            assert set(row.answers) == {KEPT_Q}  # pruned
            assert row.completed_locations == ["l1_bach_dang", "l1_dai_la"]
            assert s.scalar(select(func.count()).select_from(Chapter)) == 3
        # the API bundle now reflects the new content and differs from the committed one
        bundle = c2.get("/api/content/bundle").json()
        ch1 = next(ch for ch in bundle["chapters"] if ch["id"] == CH1)
        assert REMOVED_Q not in [q["id"] for q in ch1["questions"]]


def test_invalid_data_is_fatal(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA_DIR, data)
    path = data / "chapters" / "ch2_nguyen_mong_3.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["chapter"]["events"][0]["sources"] = doc["chapter"]["events"][0]["sources"][:1]
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    app = create_app(make_settings(sqlite_url(tmp_path / "x.db"), SEED_ON_STARTUP="if_empty", DATA_DIR=data))
    with pytest.raises(StartupError):
        with TestClient(app):
            pass


def test_invalid_map_is_fatal_even_with_never(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA_DIR, data)
    path = data / "map" / "vietnam_map.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["archipelagos"] = [a for a in doc["archipelagos"] if a.get("id") != "hoang_sa"] if isinstance(
        doc["archipelagos"], list
    ) else {k: v for k, v in doc["archipelagos"].items() if k != "hoang_sa"}
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    app = create_app(make_settings(sqlite_url(tmp_path / "y.db"), SEED_ON_STARTUP="never", DATA_DIR=data))
    with pytest.raises(StartupError):
        with TestClient(app):
            pass


def test_load_map_reads_projection():
    geo = load_map(DATA_DIR)
    assert geo["projection"]["K"] in (120, 160)
