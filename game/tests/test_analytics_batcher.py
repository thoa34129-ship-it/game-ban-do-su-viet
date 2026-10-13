import json

from core.analytics import AnalyticsBatcher
from core.save import SaveManager
from fakes import FakeClient, MemStorage, http, ok
from net.api import GameApi
from net.types import ApiResult


def make(content, handler, online=True, enabled=True):
    client = FakeClient(handler)
    save = SaveManager(MemStorage(), content).load()
    b = AnalyticsBatcher(GameApi(client), save, enabled=enabled, online=online, now_ms=lambda: 1_700_000_000_000)
    return b, client, save


def run(b, frames=10, dt=0.0):
    for _ in range(frames):
        b.api.pump()
        b.update(dt)


def posts(client):
    return [body for m, p, body in client.calls if p == "/api/analytics/events"]


def test_at_most_20_per_request_one_in_flight(content):
    b, client, _ = make(content, lambda m, p, body: ok({"accepted": len(body["events"])}, 202))
    for i in range(45):
        b.track("question_answer", "ch1_bach_dang_938", {"i": i})
    b.flush()
    assert len(posts(client)) == 1  # one request in flight
    run(b)
    sizes = [len(x["events"]) for x in posts(client)]
    assert sizes == [20, 20, 5]
    assert [e["payload"]["i"] for x in posts(client) for e in x["events"]] == list(range(45))
    assert b.buffer == [] and b.queue == []
    first = posts(client)[0]
    assert set(first) == {"session_id", "events"} and len(first["session_id"]) == 36
    assert set(first["events"][0]) == {"name", "ts", "chapter_id", "payload"}


def test_payload_capped_at_512_bytes(content):
    b, _, _ = make(content, lambda m, p, body: None)
    b.track("chapter_start", None, {"x": "a" * 400})
    b.track("chapter_start", None, {"x": "ạ" * 200})  # 600 UTF-8 bytes
    assert b.buffer[0]["payload"] == {"x": "a" * 400}
    assert b.buffer[1]["payload"] == {"truncated": True}


def test_flush_on_interval_and_count(content):
    b, client, _ = make(content, lambda m, p, body: ok({}, 202))
    b.track("session_start")
    b.update(29.0)
    assert posts(client) == []
    b.update(1.5)
    assert len(posts(client)) == 1
    run(b)
    for _ in range(20):
        b.track("hint_used")
    b.update(0.0)
    assert len(posts(client)) == 2


def test_requeue_on_retryable(content):
    for res in (ApiResult(False, 0, None, "network"), ApiResult(False, 0, None, "timeout"), http(429, "rate_limited"),
                http(503, "x")):
        b, client, save = make(content, lambda m, p, body, r=res: r)
        for i in range(25):
            b.track("question_answer", None, {"i": i})
        b.flush()
        run(b)
        assert len(posts(client)) == 1  # stopped until the next trigger
        assert len(save.analytics_queue) + len(b.buffer) == 25
        assert [e["payload"]["i"] for e in save.analytics_queue][:20] == list(range(20))
        assert json.loads(save.storage.data["save:v1:guest"])["analytics_queue"][:1] == save.analytics_queue[:1]


def test_drop_on_422_and_other_errors(content):
    for res in (http(422, "validation_error"), ApiResult(False, 0, None, "bad_json"), ApiResult(False, 0, None, "bridge_error"),
                ApiResult(False, 0, None, "bad_request")):
        b, client, save = make(content, lambda m, p, body, r=res: r)
        b.track("session_start")
        b.flush()
        run(b)
        assert save.analytics_queue == [] and b.buffer == []


def test_queue_cap_200_oldest_dropped(content):
    b, client, save = make(content, lambda m, p, body: ApiResult(False, 0, None, "network"))
    save.data["analytics_queue"] = [{"name": "hint_used", "ts": 1, "chapter_id": None, "payload": {"i": i}} for i in range(195)]
    for i in range(10):
        b.track("hint_used", None, {"i": 1000 + i})
    b.flush()
    run(b)
    q = save.analytics_queue
    assert len(q) == 200
    assert q[0]["payload"]["i"] == 1000  # re-queued batch at the front
    assert q[-1]["payload"]["i"] == 194


def test_offline_queues_locally_without_requests(content):
    b, client, save = make(content, lambda m, p, body: ok({}, 202), online=False)
    b.track("offline_mode")
    b.update(31.0)
    assert client.calls == [] and len(save.analytics_queue) == 1


def test_disabled_on_desktop(content):
    b, client, save = make(content, lambda m, p, body: ok({}, 202), enabled=False)
    b.track("session_start")
    b.update(60.0)
    b.flush()
    assert b.buffer == [] and client.calls == [] and save.analytics_queue == []
