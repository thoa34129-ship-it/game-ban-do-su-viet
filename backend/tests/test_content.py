"""Content API (§B6.3, §B15): byte-identical bundle, ETag/304, read routes."""

from __future__ import annotations

import hashlib
import json

from conftest import BUNDLE_FILE


def test_bundle_equals_committed_file(client):
    resp = client.get("/api/content/bundle")
    assert resp.status_code == 200
    committed = BUNDLE_FILE.read_bytes()
    assert resp.content == committed
    assert resp.json()["content_version"] == json.loads(committed)["content_version"]


def test_content_version_excludes_itself(client):
    bundle = client.get("/api/content/bundle").json()
    canonical = json.dumps(
        {k: v for k, v in bundle.items() if k != "content_version"},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16] == bundle["content_version"]


def test_bundle_etag_304(client):
    resp = client.get("/api/content/bundle")
    etag = resp.headers["etag"]
    assert etag == f'"{resp.json()["content_version"]}"'
    assert resp.headers["cache-control"] == "no-cache"
    again = client.get("/api/content/bundle", headers={"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    other = client.get("/api/content/bundle", headers={"If-None-Match": '"stale"'})
    assert other.status_code == 200


def test_three_chapters_and_summary_shape(client):
    resp = client.get("/api/content/chapters")
    assert resp.status_code == 200
    chapters = resp.json()
    assert [c["order"] for c in chapters] == [1, 2, 3]
    assert set(chapters[0]) == {
        "id", "order", "title", "subtitle", "period_label", "start_year", "end_year",
        "location_count", "event_count", "question_count", "max_score",
    }
    full = client.get(f"/api/content/chapters/{chapters[1]['id']}").json()
    assert full["id"] == chapters[1]["id"] and full["locations"] and full["timeline_event_ids"]
    missing = client.get("/api/content/chapters/khong_ton_tai")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_every_event_has_two_non_web_sources(client):
    sources = {s["id"]: s for s in client.get("/api/content/sources").json()}
    events = client.get("/api/content/events").json()
    assert events
    for ev in events:
        non_web = {r["source_id"] for r in ev["sources"] if sources[r["source_id"]]["kind"] != "web"}
        assert len(non_web) >= 2, ev["id"]


def test_filtered_reads(client):
    events = client.get("/api/content/events", params={"chapter_id": "ch2_nguyen_mong_3"}).json()
    assert len(events) == 10
    assert events == sorted(events, key=lambda e: (e["sort_key"], e["id"]))
    questions = client.get("/api/content/questions", params={"chapter_id": "ch3_lam_son"}).json()
    assert len(questions) == 7 and all(q["chapter_id"] == "ch3_lam_son" for q in questions)
    characters = client.get("/api/content/characters").json()
    assert characters == sorted(characters, key=lambda c: c["id"])


NEW_EVENTS = (
    "ev_938_ngo_quyen_ban_ke", "ev_938_luu_cung_rut_quan",
    "ev_1284_hoi_nghi_dien_hong", "ev_1285_nguyen_xam_luoc_lan_hai",
    "ev_1285_chuong_duong_thang_long", "ev_1285_toa_do_tu_tran",
    "ev_1425_tan_binh_thuan_hoa", "ev_1426_ba_dao_ra_bac",
)


def test_thirty_events_keep_timeline_and_scores(client):
    """30 events (10 per chapter); the 8 added ones stay off the timeline, so scores and stars do not move."""
    timeline = {"ch1_bach_dang_938": 6, "ch2_nguyen_mong_3": 5, "ch3_lam_son": 8}
    questions = {"ch1_bach_dang_938": 6, "ch2_nguyen_mong_3": 6, "ch3_lam_son": 7}
    max_score = {"ch1_bach_dang_938": 1100, "ch2_nguyen_mong_3": 1100, "ch3_lam_son": 1200}
    total = 0
    for cid in timeline:
        ch = client.get(f"/api/content/chapters/{cid}").json()
        assert ch["event_count"] == 10, cid
        assert len(ch["timeline_event_ids"]) == timeline[cid], cid
        assert ch["question_count"] == questions[cid], cid
        assert ch["max_score"] == max_score[cid], cid
        total += ch["event_count"]
    assert total == 30
    events = {e["id"]: e for e in client.get("/api/content/events").json()}
    assert len(events) == 30
    for eid in NEW_EVENTS:
        assert events[eid]["in_timeline"] is False, eid


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok" and body["db"] == "ok" and body["version"]
