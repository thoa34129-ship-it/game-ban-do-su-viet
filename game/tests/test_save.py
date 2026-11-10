import json

import pytest

from core.save import SaveManager, save_key
from core.session import BootFlow
from fakes import FakeClient, FakeServer, MemStorage, http
from logic import unlocks
from logic.progress_merge import record_to_in
from net.api import GameApi
from net.types import ApiResult

CH1 = "ch1_bach_dang_938"
CH2 = "ch2_nguyen_mong_3"
RESULT = {"score": 1000, "breakdown": {"questions": 500, "timeline": 300, "speed": 200}}
NETWORK = ApiResult(False, 0, None, "network")


def _ids():
    n = [0]

    def new_id():
        n[0] += 1
        return "run%d" % n[0]

    return new_id


def make_save(content, storage=None, owner="guest", server=None, sync=False, toasts=None):
    storage = storage if storage is not None else MemStorage()
    api = GameApi(FakeClient(server or (lambda m, p, b: NETWORK)))
    sm = SaveManager(storage, content, owner=owner, display_name="Người chơi" if owner != "guest" else None,
                     api=api, toast=(toasts.append if toasts is not None else None),
                     now_ms=lambda: 1_700_000_000_000, new_id=_ids()).load()
    sm.sync_enabled = sync
    return sm


def drain(sm, frames=20):
    for _ in range(frames):
        sm.api.pump()
        sm.pump()


def play_full_chapter(sm, chapter, result=RESULT, seconds=100.0):
    sm.ensure_run(chapter.id)
    for loc in chapter.locations:
        answers = {q: {"correct": True, "attempts": 1, "hint_used": False} for q in loc.question_ids}
        sm.add_active_time(chapter.id, seconds / len(chapter.locations))
        sm.complete_location(chapter.id, loc.id, answers)
    sm.submit_timeline(chapter.id, chapter.timeline_event_ids, result)


# ---------------------------------------------------------------- format

def test_round_trip(content):
    storage = MemStorage()
    sm = make_save(content, storage)
    ch = content.chapter(CH1)
    sm.ensure_run(CH1)
    sm.complete_location(CH1, "l1_dai_la", {"q1_dai_la_931": {"correct": True, "attempts": 1, "hint_used": False}})
    raw = storage.data[save_key("guest")]
    assert raw.isascii()
    again = make_save(content, storage)
    assert again.data == sm.data
    assert again.record(CH1)["completed_locations"] == ["l1_dai_la"]
    assert again.run(CH1)["fragments"] == [ch.location_by_id["l1_dai_la"].fragment.id]
    doc = json.loads(raw)
    assert doc["version"] == 1 and doc["owner"] == "guest" and doc["content_version"] == content.content_version


@pytest.mark.parametrize("raw", ["{not json", json.dumps({"version": 2, "chapters": {}}), "[1,2]"])
def test_corrupt_save_recovery(content, raw):
    storage = MemStorage({"save:v1:guest": raw})
    toasts = []
    sm = make_save(content, storage, toasts=toasts)
    assert toasts == ["Dữ liệu lưu bị lỗi, đã tạo bản mới"]
    assert storage.data["save:v1:guest:corrupt-1700000000"] == raw
    assert "save:v1:guest" not in storage.data
    assert sm.data["chapters"] == {} and sm.data["version"] == 1


def test_old_save_without_seq_keys_loads(content):
    doc = {"version": 1, "owner": "u7", "display_name": "A", "content_version": "x", "chapters": {},
           "review": {"session": 0, "items": []}, "dirty_chapters": [], "dirty_review": False, "analytics_queue": []}
    sm = make_save(content, MemStorage({"save:v1:u7": json.dumps(doc)}), owner="u7")
    assert sm.data["dirty_seq"] == {} and sm.data["review_seq"] == 0


def test_file_storage_atomic_and_names(tmp_path):
    from core.storage import FileStorage, file_name

    assert file_name("save:v1:guest") == "save_v1.json"
    assert file_name("save:v1:guest:corrupt-123") == "save_v1.corrupt-123.json"
    assert file_name("settings") == "settings.json"
    toasts = []
    fs = FileStorage(tmp_path / "bando", on_error=toasts.append)
    assert fs.get("save:v1:guest") == ""
    assert fs.set("save:v1:guest", '{"a":1}') and fs.get("save:v1:guest") == '{"a":1}'
    assert sorted(p.name for p in (tmp_path / "bando").iterdir()) == ["save_v1.json"]
    assert fs.remove("save:v1:guest") and fs.get("save:v1:guest") == ""
    blocked = FileStorage(tmp_path / "file_not_dir" / "x", on_error=toasts.append)
    (tmp_path / "file_not_dir").write_text("x")
    assert not blocked.set("k", "v") and not blocked.set("k", "v")
    assert toasts == ["Không lưu được dữ liệu trên thiết bị này"]


def test_web_storage_through_fake_bridge(monkeypatch):
    import platform

    from core.storage import WebStorage
    from fakes import FakeWindow

    win = FakeWindow()
    monkeypatch.setattr(platform, "window", win, raising=False)
    ws = WebStorage()
    big = json.dumps({"x": "Hoàng Sa" * 10000}, ensure_ascii=True)
    assert ws.set("save:v1:guest", big) and ws.get("save:v1:guest") == big
    assert "bando:save:v1:guest" in win.BandoBridge.local
    assert ws.remove("save:v1:guest") and ws.get("save:v1:guest") == ""


# ---------------------------------------------------------------- run rules

def test_run_initialization_rule(content):
    sm = make_save(content)
    ch = content.chapter(CH1)
    sm.set_record(CH1, {"chapter_id": CH1, "completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"],
                        "answers": {}, "timeline_order": None, "completed": False, "best_score": 0, "stars": 0,
                        "best_breakdown": None, "play_time_s": 77})
    sm.set_record(CH2, {"chapter_id": CH2, "completed_locations": list(content.chapter(CH2).location_ids),
                        "fragments": [], "answers": {}, "timeline_order": None, "completed": True, "best_score": 900,
                        "stars": 2, "best_breakdown": RESULT["breakdown"], "play_time_s": 500})
    sm.init_runs()
    run = sm.run(CH1)
    assert run["completed_locations"] == ["l1_dai_la"] and run["timeline_order"] is None
    assert run["submitted"] is False and run["active_time_s"] == 0 and run["base_play_time_s"] == 77
    assert sm.run(CH2) is None
    assert sm.ensure_run(CH2) is None
    assert sm.ensure_run("ch3_lam_son")["completed_locations"] == []
    assert ch.id == CH1


def test_replay_not_overwritten_by_sync(content):
    ch = content.chapter(CH1)
    server = FakeServer(content, user={"id": 7, "display_name": "A"})
    sm = make_save(content, owner="u7", server=server, sync=True)
    play_full_chapter(sm, ch)
    drain(sm)
    assert server.records[CH1]["completed"] is True
    sm.replay(CH1)
    sm.add_active_time(CH1, 12.0)
    sm.complete_location(CH1, "l1_dai_la")
    drain(sm)
    run = sm.run(CH1)
    assert run["completed_locations"] == ["l1_dai_la"]
    assert run["timeline_order"] is None and not run["submitted"]
    assert run["active_time_s"] == 12.0
    assert not unlocks.timeline_available(ch, run["completed_locations"])
    rec = sm.record(CH1)
    assert rec["completed"] is True and rec["best_score"] == 1000 and set(rec["completed_locations"]) == set(ch.location_ids)


def test_replay_touches_only_run(content):
    sm = make_save(content, owner="u7")
    play_full_chapter(sm, content.chapter(CH1))
    sm.set_review({"session": 1, "items": [{"question_id": "q1_dai_la_931", "box": 1, "last_seen_session": 1, "wrong_count": 1}]})
    before = {k: json.dumps(sm.data[k], sort_keys=True) for k in ("dirty_chapters", "dirty_seq", "review", "review_seq", "dirty_review")}
    rec_before = json.dumps(sm.record(CH1), sort_keys=True)
    old_run = sm.run(CH1)["run_id"]
    sm.replay(CH1)
    assert sm.run(CH1)["run_id"] != old_run and sm.run(CH1)["base_play_time_s"] == sm.record(CH1)["play_time_s"]
    assert json.dumps(sm.record(CH1), sort_keys=True) == rec_before
    assert before == {k: json.dumps(sm.data[k], sort_keys=True) for k in before}


# ---------------------------------------------------------------- H1

def test_replay_before_sync_keeps_best(content):
    """Offline account: complete chapter 1, replay, then boot online -> the PUT body is the completed best record."""
    ch = content.chapter(CH1)
    storage = MemStorage({"last_owner": "u7"})
    offline = make_save(content, storage, owner="u7")
    play_full_chapter(offline, ch)
    offline.replay(CH1)
    offline.complete_location(CH1, "l1_dai_la")
    assert CH1 in offline.dirty_chapters

    server = FakeServer(content, user={"id": 7, "display_name": "A"})
    client = FakeClient(server)
    flow = BootFlow(GameApi(client), storage, content, is_web=True, clock=lambda: 0.0)
    for _ in range(30):
        flow.update(0.016)
    assert flow.done and flow.mode == "account"
    puts = [(p, b) for m, p, b in client.calls if m == "PUT" and p.endswith(CH1)]
    assert puts, client.calls
    body = puts[0][1]
    assert body["completed"] is True and body["run"] == RESULT
    assert set(body["completed_locations"]) == set(ch.location_ids)
    assert server.records[CH1]["best_score"] == 1000
    assert flow.save.run(CH1)["completed_locations"] == ["l1_dai_la"]
    assert flow.save.dirty_chapters == []


def test_account_unlock_without_server(content):
    sm = make_save(content, owner="u7", sync=True)  # every request fails with "network"
    play_full_chapter(sm, content.chapter(CH1))
    drain(sm)
    assert sm.record(CH1)["completed"] is True
    assert CH2 in unlocks.unlocked_chapters(content.chapters, sm.records())
    assert CH1 in sm.dirty_chapters and sm.show_unsynced


def test_guest_mode_record_evolves_locally(content):
    sm = make_save(content)
    play_full_chapter(sm, content.chapter(CH1))
    assert sm.record(CH1)["completed"] and sm.dirty_chapters == []
    assert CH2 in unlocks.unlocked_chapters(content.chapters, sm.records())


def test_review_kept_when_put_failed(content):
    server = FakeServer(content)
    server.fail["/api/progress/review"] = NETWORK
    sm = make_save(content, owner="u7", server=server, sync=True)
    local = {"session": 2, "items": [{"question_id": "q1_dai_la_931", "box": 2, "last_seen_session": 2, "wrong_count": 1}]}
    sm.set_review(local)
    sm.end_review()
    drain(sm)
    assert sm.review == local and sm.dirty_review
    sm.apply_server_progress({"chapters": {}, "review": {"session": 0, "items": []}})
    assert sm.review == local and sm.dirty_review
    del server.fail["/api/progress/review"]
    sm.end_review()
    drain(sm)
    assert not sm.dirty_review and server.review == local


def test_review_seq_race(content):
    client = FakeClient(lambda m, p, b: None)
    sm = make_save(content, owner="u7", sync=True)
    sm.api = GameApi(client)
    sm.set_review({"session": 1, "items": []})
    sm.end_review()
    sm.set_review({"session": 2, "items": []})
    req = sm._inflight[2]
    req.resolve(ApiResult(True, 200, {"session": 1, "items": []}, None))
    sm.pump()
    assert sm.review["session"] == 2 and sm.dirty_review


def test_sync_seq_race(content):
    """A 200 for an older body arrives after a newer local change: merged, still dirty."""
    client = FakeClient(lambda m, p, b: None)  # requests stay pending; resolved by hand
    sm = make_save(content, owner="u7", sync=True)
    sm.api = GameApi(client)
    sm.ensure_run(CH1)
    sm.complete_location(CH1, "l1_dai_la")
    job, seq, req = sm._inflight
    assert job == ("chapter", CH1) and seq == 1
    sm.complete_location(CH1, "l1_ai_chau")  # newer change while the PUT is in flight
    server_rec = dict(sm.record(CH1))
    server_rec.update({"completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"], "play_time_s": 999})
    req.resolve(ApiResult(True, 200, server_rec, None))
    sm.pump()
    rec = sm.record(CH1)
    assert rec["completed_locations"] == ["l1_ai_chau", "l1_dai_la"] and rec["play_time_s"] == 999
    assert CH1 in sm.dirty_chapters and sm.data["dirty_seq"][CH1] == 2
    # the next request carries the merged record
    assert client.calls[-1][2]["completed_locations"] == ["l1_ai_chau", "l1_dai_la"]


def test_sync_200_clears_dirty(content):
    server = FakeServer(content)
    sm = make_save(content, owner="u7", server=server, sync=True)
    sm.ensure_run(CH1)
    sm.complete_location(CH1, "l1_dai_la")
    drain(sm)
    assert sm.dirty_chapters == [] and sm.record(CH1)["updated_at"]


def _single_failure(content, result, toasts):
    server = FakeServer(content)
    server.fail["/api/progress/chapters/"] = result
    sm = make_save(content, owner="u7", server=server, sync=True, toasts=toasts)
    sm.ensure_run(CH1)
    sm.complete_location(CH1, "l1_dai_la")
    drain(sm)
    return sm, server


def test_sync_404_and_4xx(content):
    toasts = []
    sm, _ = _single_failure(content, http(404, "not_found"), toasts)
    assert sm.dirty_chapters == [] and toasts == []

    toasts = []
    sm, _ = _single_failure(content, http(422, "validation_error"), toasts)
    assert sm.dirty_chapters == []
    assert toasts == ["Không đồng bộ được chương " + content.chapter(CH1).title]

    toasts = []
    sm, server = _single_failure(content, http(403, "csrf_failed"), toasts)
    assert CH1 in sm.dirty_chapters and toasts == []
    assert sm.api.client.paths("GET").count("/api/auth/me") == 1
    sm.menu_return(CH1)  # retry once at the next trigger; still 403 -> treated like other 4xx
    drain(sm)
    assert sm.dirty_chapters == [] and len(toasts) == 1

    toasts = []
    sm, _ = _single_failure(content, http(401, "not_authenticated"), toasts)
    assert CH1 in sm.dirty_chapters and sm.session_expired
    assert toasts == ["Phiên đăng nhập hết hạn – đăng nhập lại để đồng bộ"]

    for res in (http(500, "internal_error"), ApiResult(False, 0, None, "timeout"), ApiResult(False, 0, None, "bad_json"),
                ApiResult(False, 0, None, "bridge_error")):
        toasts = []
        sm, _ = _single_failure(content, res, toasts)
        assert CH1 in sm.dirty_chapters and sm.show_unsynced and toasts == []


def test_offline_account_marks_dirty_without_requests(content):
    sm = make_save(content, owner="u7", sync=False)
    sm.ensure_run(CH1)
    sm.complete_location(CH1, "l1_dai_la")
    assert sm.dirty_chapters == [CH1] and sm.api.client.calls == []


# ---------------------------------------------------------------- guest merge, N10

def test_guest_merge_payload_from_record(content):
    guest = make_save(content)
    guest.ensure_run(CH1)
    guest.complete_location(CH1, "l1_dai_la", {"q1_dai_la_931": {"correct": False, "attempts": 2, "hint_used": True}})
    guest.set_review({"session": 0, "items": [{"question_id": "q1_dai_la_931", "box": 1, "last_seen_session": 0, "wrong_count": 1}]})
    payload = guest.import_payload()
    assert payload["chapters"] == {CH1: record_to_in(guest.record(CH1))}
    assert payload["review"] == guest.review
    assert set(payload["chapters"][CH1]) == {"completed_locations", "fragments", "answers", "timeline_order", "completed", "run", "play_time_s"}


def test_apply_import_response_copies_unsubmitted_guest_run(content):
    storage = MemStorage()
    guest = make_save(content, storage)
    guest.ensure_run(CH1)
    guest.complete_location(CH1, "l1_dai_la")
    server = FakeServer(content)
    acct = make_save(content, storage, owner="u7", server=server, sync=True)
    resp = server("POST", "/api/progress/import-guest", guest.import_payload()).data
    acct.apply_import_response(resp, guest)
    assert acct.record(CH1)["completed_locations"] == ["l1_dai_la"]
    assert acct.run(CH1)["completed_locations"] == ["l1_dai_la"]
    assert "save:v1:guest" not in storage.data


# ---------------------------------------------------------------- rule "phải đủ chứng cứ"

WRONG = {"correct": False, "attempts": 2, "hint_used": False}
RIGHT = {"correct": True, "attempts": 1, "hint_used": False}
SYNC_KEYS = {"completed_locations", "fragments", "answers", "timeline_order", "completed", "run", "play_time_s"}


def test_failed_attempt_persists_syncs_and_keeps_first_answers(content):
    storage = MemStorage()
    server = FakeServer(content, user={"id": 7, "display_name": "A"})
    sm = make_save(content, storage, owner="u7", server=server, sync=True)
    sm.ensure_run(CH1)
    sm.attempt_location(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG})
    drain(sm)
    run = sm.run(CH1)
    assert run["location_attempts"] == {"l1_dai_la": 1} and sm.location_attempts(CH1, "l1_dai_la") == 1
    assert run["completed_locations"] == [] and run["fragments"] == []
    assert sm.view(CH1)["run"]["location_attempts"] == {"l1_dai_la": 1}
    # synced through record.answers only; the sync body keeps the ChapterProgressIn keys
    put = [b for m, p, b in sm.api.client.calls if m == "PUT" and p.endswith(CH1)][-1]
    assert set(put) == SYNC_KEYS and put["answers"] == {"q1_dai_la_931": WRONG} and put["completed_locations"] == []
    assert server.records[CH1]["answers"] == {"q1_dai_la_931": WRONG} and not server.records[CH1]["fragments"]
    # retry passes: location completed, the first answer is kept for scoring (not farmable)
    sm.attempt_location(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG})
    assert sm.location_attempts(CH1, "l1_dai_la") == 2
    sm.complete_location(CH1, "l1_dai_la", {"q1_dai_la_931": RIGHT})
    drain(sm)
    run = sm.run(CH1)
    assert run["completed_locations"] == ["l1_dai_la"] and run["fragments"] == ["f1_dai_la"]
    assert run["answers"]["q1_dai_la_931"] == WRONG
    assert sm.view(CH1)["run"]["location_attempts"] == {}  # completed: no "!" state any more
    assert server.records[CH1]["answers"]["q1_dai_la_931"] == WRONG
    assert server.records[CH1]["completed_locations"] == ["l1_dai_la"]
    # survives a reload (offline)
    again = make_save(content, storage, owner="u7")
    assert again.run(CH1) == sm.run(CH1)
    # attempt on a completed location is ignored
    again.attempt_location(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG})
    assert again.location_attempts(CH1, "l1_dai_la") == 2


def test_pending_attempt_is_local_and_settles_as_failed(content):
    """A quest left early: stash_attempt writes the answers locally (no sync); settle_attempt counts them as a
    failed attempt once (retry + 1, first answers kept, review entry), or completes when every answer is right."""
    storage = MemStorage()
    server = FakeServer(content, user={"id": 7, "display_name": "A"})
    sm = make_save(content, storage, owner="u7", server=server, sync=True)
    sm.ensure_run(CH1)
    drain(sm)
    calls = len(sm.api.client.calls)
    sm.stash_attempt(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG}, ["q1_dai_la_931"])
    assert len(sm.api.client.calls) == calls and sm.dirty_chapters == []  # local only
    assert json.loads(storage.data[save_key("u7")])["chapters"][CH1]["run"]["pending_attempt"]["location_id"] == "l1_dai_la"
    assert sm.settle_attempt(CH1) == "l1_dai_la"
    drain(sm)
    assert sm.settle_attempt(CH1) is None  # settled once
    run = sm.run(CH1)
    assert "pending_attempt" not in run and run["location_attempts"] == {"l1_dai_la": 1}
    assert run["answers"]["q1_dai_la_931"] == WRONG and run["completed_locations"] == []
    assert [it["question_id"] for it in sm.review["items"]] == ["q1_dai_la_931"]
    assert server.records[CH1]["answers"]["q1_dai_la_931"] == WRONG
    # every question right: settling completes the location (the first answer stays the scored one)
    sm.stash_attempt(CH1, "l1_dai_la", {"q1_dai_la_931": RIGHT}, [])
    assert sm.settle_attempt(CH1) == "l1_dai_la"
    run = sm.run(CH1)
    assert run["completed_locations"] == ["l1_dai_la"] and run["answers"]["q1_dai_la_931"] == WRONG
    # a stash for a completed location is ignored
    sm.stash_attempt(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG}, [])
    assert "pending_attempt" not in sm.run(CH1)


def test_old_run_without_location_attempts_loads(content):
    old_run = {"run_id": "old", "started_at": 0, "active_time_s": 3.0, "base_play_time_s": 0,
               "completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"],
               "answers": {"q1_dai_la_931": RIGHT}, "timeline_order": None, "submitted": False, "result": None}
    doc = {"version": 1, "owner": "guest", "display_name": None, "content_version": "x",
           "chapters": {CH1: {"record": None, "run": old_run}}, "review": {"session": 0, "items": []},
           "dirty_chapters": [], "dirty_review": False, "analytics_queue": []}
    sm = make_save(content, MemStorage({"save:v1:guest": json.dumps(doc)}))
    assert sm.location_attempts(CH1, "l1_ai_chau") == 0
    assert sm.view(CH1)["run"]["location_attempts"] == {}
    sm.attempt_location(CH1, "l1_ai_chau", {"q1_ai_chau_938": WRONG})
    assert sm.run(CH1)["location_attempts"] == {"l1_ai_chau": 1}
    assert sm.run(CH1)["answers"]["q1_dai_la_931"] == RIGHT


def test_resume_run_restores_attempted_from_record(content):
    """Another device / a lost run: a location that is not completed but has answers in the record was attempted."""
    sm = make_save(content)
    sm.set_record(CH1, {"chapter_id": CH1, "completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"],
                        "answers": {"q1_dai_la_931": RIGHT, "q1_ai_chau_938": WRONG}, "timeline_order": None,
                        "completed": False, "best_score": 0, "stars": 0, "best_breakdown": None, "play_time_s": 10})
    sm.init_runs()
    assert sm.run(CH1)["location_attempts"] == {"l1_ai_chau": 1}
    assert sm.run(CH1)["answers"]["q1_ai_chau_938"] == WRONG


def test_failed_attempt_after_replay_never_lowers_best(content):
    ch = content.chapter(CH1)
    server = FakeServer(content, user={"id": 7, "display_name": "A"})
    sm = make_save(content, owner="u7", server=server, sync=True)
    play_full_chapter(sm, ch)
    drain(sm)
    best = dict(server.records[CH1])
    sm.replay(CH1)
    sm.attempt_location(CH1, "l1_dai_la", {"q1_dai_la_931": WRONG})
    drain(sm)
    rec = server.records[CH1]
    for key in ("best_score", "stars", "completed", "completed_locations", "fragments", "best_breakdown"):
        assert rec[key] == best[key], key
    assert sm.record(CH1)["best_score"] == 1000


def test_view_filters_ids_without_mutating(content):
    sm = make_save(content)
    sm.ensure_run(CH1)
    run = sm.run(CH1)
    run["completed_locations"] = ["l1_dai_la", "l1_removed"]
    run["answers"] = {"q_gone": {"correct": True, "attempts": 1, "hint_used": False}}
    run["timeline_order"] = ["ev_gone"]
    v = sm.view(CH1)
    assert v["run"]["completed_locations"] == ["l1_dai_la"] and v["run"]["answers"] == {}
    assert v["run"]["timeline_order"] is None and v["record"] is None
    assert run["completed_locations"] == ["l1_dai_la", "l1_removed"]
    sm.data["review"] = {"session": 1, "items": [{"question_id": "q_gone", "box": 1, "last_seen_session": 0, "wrong_count": 1}]}
    assert sm.review_view() == {"session": 1, "items": []}
    assert len(sm.review["items"]) == 1


def test_active_time_written_every_30_s_without_trigger(content):
    """L3: a browser refresh loses at most ACTIVE_TIME_WRITE_S of play time (no write on every frame)."""
    from core.save import ACTIVE_TIME_WRITE_S

    storage = MemStorage()
    sm = make_save(content, storage)
    sm.ensure_run(CH1)
    writes = []
    real = storage.set
    storage.set = lambda k, v: writes.append(k) or real(k, v)
    for _ in range(int(ACTIVE_TIME_WRITE_S * 60) - 60):   # 29 s at 60 fps: nothing written yet
        sm.add_active_time(CH1, 1 / 60.0)
    assert writes == []
    for _ in range(120):
        sm.add_active_time(CH1, 1 / 60.0)
    assert len(writes) == 1
    again = make_save(content, storage)   # reload without any trigger (browser refresh)
    assert again.run(CH1)["active_time_s"] >= ACTIVE_TIME_WRITE_S - 0.1


# ---------------------------------------------------------------- mission briefing ("Nhận nhiệm vụ")

def test_briefing_flag_persists(content):
    storage = MemStorage()
    sm = make_save(content, storage)
    assert sm.needs_briefing(CH1) and sm.needs_briefing(CH2)
    sm.mark_briefed(CH1)
    sm.mark_briefed(CH1)
    assert sm.data["briefed_chapters"] == [CH1]
    assert not sm.needs_briefing(CH1) and sm.needs_briefing(CH2)
    again = make_save(content, storage)
    assert not again.needs_briefing(CH1) and again.needs_briefing(CH2)


def test_briefing_old_save_without_key(content):
    doc = {"version": 1, "owner": "guest", "chapters": {}, "review": {"session": 0, "items": []},
           "dirty_chapters": []}
    sm = make_save(content, MemStorage({save_key("guest"): json.dumps(doc)}))
    assert sm.data["briefed_chapters"] == []
    assert sm.needs_briefing(CH1)


def test_briefing_skipped_once_chapter_has_progress(content):
    sm = make_save(content)
    sm.ensure_run(CH1)
    assert sm.needs_briefing(CH1)  # an empty run alone is not progress
    sm.complete_location(CH1, "l1_dai_la", {"q1_dai_la_931": {"correct": True, "attempts": 1, "hint_used": False}})
    assert sm.record(CH1) is not None
    assert not sm.needs_briefing(CH1)
