import json

import pytest

from core.save import SaveManager
from core.session import MODE_ACCOUNT, MODE_GUEST, MODE_OFFLINE, BootFlow, badge_text, decide_mode
from fakes import FakeClient, FakeServer, MemStorage, ok
from net.api import GameApi
from net.base import http_result
from net.offline_client import OfflineApiClient
from net.types import ApiResult

CH1 = "ch1_bach_dang_938"
USER = {"id": 7, "username": "an", "display_name": "Nguyễn An", "role": "player"}


def boot(content, storage, handler, is_web=True, clock=None, frames=40, bundle=None):
    client = FakeClient(handler)
    flow = BootFlow(GameApi(client), storage, content, is_web=is_web, clock=clock or (lambda: 0.0))
    for _ in range(frames):
        flow.update(0.016)
        if flow.done or flow.needs_merge_prompt:
            break
    return flow, client


@pytest.mark.parametrize(
    "result,mode",
    [
        (ok({"user": USER}), MODE_ACCOUNT),
        (ok({"user": None}), MODE_GUEST),
        (http_result(404, "<!doctype html><title>404</title>"), MODE_OFFLINE),
        (ok({"status": "ok"}), MODE_OFFLINE),
        (ok(["user"]), MODE_OFFLINE),
        (ok({"user": "x"}), MODE_OFFLINE),
        (ApiResult(False, 200, None, "bad_json"), MODE_OFFLINE),
        (ApiResult(False, 0, None, "timeout"), MODE_OFFLINE),
        (ApiResult(False, 0, None, "bridge_error"), MODE_OFFLINE),
        (ApiResult(False, 0, None, "offline"), MODE_OFFLINE),
        (ApiResult(False, 500, None, "http_500"), MODE_OFFLINE),
        (None, MODE_OFFLINE),
    ],
)
def test_mode_rule(result, mode):
    assert decide_mode(result)[0] == mode


def test_badge_text():
    assert badge_text(MODE_ACCOUNT, "An") == "Trực tuyến · An"
    assert badge_text(MODE_GUEST) == "Khách"
    assert badge_text(MODE_OFFLINE) == "Ngoại tuyến"
    assert badge_text(MODE_OFFLINE, "An") == "Ngoại tuyến · An"


def test_account_boot_sets_last_owner_and_uses_api_bundle(content, bundle_dict):
    server = FakeServer(content, user=USER, bundle=bundle_dict)
    storage = MemStorage()
    flow, _ = boot(content, storage, server)
    assert flow.done and flow.mode == MODE_ACCOUNT
    assert storage.data["last_owner"] == "u7"
    assert flow.session.badge == "Trực tuyến · Nguyễn An"
    assert flow.session.content is not content and flow.session.content.content_version == content.content_version
    assert flow.session.save.key == "save:v1:u7" and flow.session.save.sync_enabled


def test_bad_bundle_falls_back_to_bundled(content):
    server = FakeServer(content, user=None, bundle={"schema_version": 2, "chapters": []})
    flow, _ = boot(content, MemStorage(), server)
    assert flow.mode == MODE_GUEST and flow.session.content is content


def test_html_404_me_is_offline_with_bundled_content(content):
    flow, _ = boot(content, MemStorage(), lambda m, p, b: http_result(404, "<html>"))
    assert flow.done and flow.mode == MODE_OFFLINE and flow.session.content is content
    assert flow.session.badge == "Ngoại tuyến"


def test_overall_timeout_means_offline(content):
    now = [0.0]
    client = FakeClient(lambda m, p, b: None)  # never resolves
    flow = BootFlow(GameApi(client), MemStorage(), content, is_web=True, clock=lambda: now[0])
    flow.update()
    flow.update()
    assert flow.state == "wait"
    now[0] = 10.0
    flow.update()
    assert flow.done and flow.mode == MODE_OFFLINE


def test_offline_with_last_owner_uses_account_key_with_dirty_flags(content):
    cached = SaveManager(MemStorage(), content, owner="u7", display_name="Nguyễn An")
    storage = MemStorage({"last_owner": "u7", "save:v1:u7": json.dumps(cached.data)})
    flow, _ = boot(content, storage, lambda m, p, b: ApiResult(False, 0, None, "network"))
    assert flow.mode == MODE_OFFLINE and flow.session.save.key == "save:v1:u7"
    assert flow.session.badge == "Ngoại tuyến · Nguyễn An"
    save = flow.session.save
    save.ensure_run(CH1)
    save.complete_location(CH1, "l1_dai_la")
    assert save.dirty_chapters == [CH1]
    assert json.loads(storage.data["save:v1:u7"])["dirty_chapters"] == [CH1]
    assert "save:v1:guest" not in storage.data


def test_offline_desktop_ignores_last_owner(content):
    storage = MemStorage({"last_owner": "u7"})
    flow, _ = boot(content, storage, lambda m, p, b: ApiResult(False, 0, None, "offline"), is_web=False)
    assert flow.mode == MODE_OFFLINE and flow.session.save.key == "save:v1:guest"


def test_guest_boot_removes_last_owner_and_keeps_dirty_account_save(content):
    dirty = SaveManager(MemStorage(), content, owner="u7")
    dirty.data["dirty_chapters"] = [CH1]
    raw = json.dumps(dirty.data)
    storage = MemStorage({"last_owner": "u7", "save:v1:u7": raw})
    flow, _ = boot(content, storage, FakeServer(content, user=None))
    assert flow.mode == MODE_GUEST
    assert "last_owner" not in storage.data
    assert storage.data["save:v1:u7"] == raw
    assert flow.session.save.key == "save:v1:guest" and flow.session.badge == "Khách"


def test_offline_after_logout_writes_guest(content):
    """M3 / AC 26: storage has save:v1:u7 and no last_owner; me -> network."""
    account = SaveManager(MemStorage(), content, owner="u7", display_name="Nguyễn An")
    raw = json.dumps(account.data)
    storage = MemStorage({"save:v1:u7": raw})
    flow, _ = boot(content, storage, lambda m, p, b: ApiResult(False, 0, None, "network"))
    assert flow.mode == MODE_OFFLINE
    save = flow.session.save
    save.ensure_run(CH1)
    save.complete_location(CH1, "l1_dai_la")
    assert save.key == "save:v1:guest"
    assert json.loads(storage.data["save:v1:guest"])["chapters"][CH1]["record"]["completed_locations"] == ["l1_dai_la"]
    assert storage.data["save:v1:u7"] == raw


def test_account_boot_replaces_record_but_keeps_run(content):
    local = SaveManager(MemStorage(), content, owner="u7")
    local.ensure_run(CH1)
    local.run(CH1)["completed_locations"] = ["l1_dai_la"]
    local.set_record(CH1, None)
    storage = MemStorage({"save:v1:u7": json.dumps(local.data), "last_owner": "u7"})
    server = FakeServer(content, user=USER)
    ch = content.chapter(CH1)
    server.records[CH1] = {"chapter_id": CH1, "completed_locations": list(ch.location_ids), "fragments": list(ch.fragment_ids),
                           "answers": {}, "timeline_order": list(ch.timeline_event_ids), "completed": True,
                           "best_score": 900, "stars": 2, "best_breakdown": {"questions": 400, "timeline": 300, "speed": 200},
                           "play_time_s": 300, "updated_at": "2025-01-01T00:00:00Z"}
    server.review = {"session": 4, "items": []}
    flow, _ = boot(content, storage, server)
    save = flow.session.save
    assert save.record(CH1)["best_score"] == 900 and save.record(CH1)["completed"]
    assert save.run(CH1)["completed_locations"] == ["l1_dai_la"]
    assert save.review == {"session": 4, "items": []}


def test_account_boot_resumes_incomplete_server_record(content):
    server = FakeServer(content, user=USER)
    server.records[CH1] = {"chapter_id": CH1, "completed_locations": ["l1_dai_la"], "fragments": ["f1_dai_la"], "answers": {},
                           "timeline_order": None, "completed": False, "best_score": 0, "stars": 0, "best_breakdown": None,
                           "play_time_s": 40, "updated_at": "2025-01-01T00:00:00Z"}
    flow, _ = boot(content, MemStorage(), server)
    run = flow.session.save.run(CH1)
    assert run["completed_locations"] == ["l1_dai_la"] and run["base_play_time_s"] == 40


def test_account_boot_pushes_dirty_before_get(content):
    local = SaveManager(MemStorage(), content, owner="u7")
    local.ensure_run(CH1)
    local.complete_location(CH1, "l1_dai_la")
    storage = MemStorage({"save:v1:u7": json.dumps(local.data)})
    flow, client = boot(content, storage, FakeServer(content, user=USER))
    paths = [p for m, p, _ in client.calls if p.startswith("/api/progress")]
    assert paths == ["/api/progress/chapters/" + CH1, "/api/progress"]
    assert flow.session.save.dirty_chapters == []


def test_guest_merge_offer_accept(content):
    guest = SaveManager(MemStorage(), content, owner="guest")
    guest.ensure_run(CH1)
    guest.complete_location(CH1, "l1_dai_la")
    storage = MemStorage({"save:v1:guest": json.dumps(guest.data)})
    server = FakeServer(content, user=USER)
    flow, client = boot(content, storage, server)
    assert flow.needs_merge_prompt
    flow.accept_merge()
    for _ in range(5):
        flow.update()
    assert flow.done
    assert server.imports and CH1 in server.imports[0]["chapters"]
    assert flow.session.save.record(CH1)["completed_locations"] == ["l1_dai_la"]
    assert flow.session.save.run(CH1)["completed_locations"] == ["l1_dai_la"]
    assert "save:v1:guest" not in storage.data


def test_guest_merge_offer_skip_keeps_guest(content):
    guest = SaveManager(MemStorage(), content, owner="guest")
    guest.ensure_run(CH1)
    guest.complete_location(CH1, "l1_dai_la")
    raw = json.dumps(guest.data)
    storage = MemStorage({"save:v1:guest": raw})
    flow, _ = boot(content, storage, FakeServer(content, user=USER))
    flow.skip_merge()
    assert flow.done and storage.data["save:v1:guest"] == raw


def test_session_logout_clears_last_owner(content):
    storage = MemStorage({"last_owner": "u7"})
    flow, _ = boot(content, storage, FakeServer(content, user=USER))
    flow.session.clear_last_owner()
    assert "last_owner" not in storage.data


def test_real_offline_client_boot(content):
    flow = BootFlow(GameApi(OfflineApiClient()), MemStorage(), content, is_web=False, clock=lambda: 0.0)
    for _ in range(3):
        flow.update()
    assert flow.done and flow.mode == MODE_OFFLINE
    flow.session.update(0.016)
