import json
import platform
import socket
import urllib.error

import pytest

import net
from fakes import FakeBridge, FakeWindow
from net import api as net_api
from net import base, desktop_client, js
from net.offline_client import OfflineApiClient
from net.web_client import WebApiClient


def _env(**kw):
    return json.dumps(kw, ensure_ascii=True)


# ---------------------------------------------------------------- _to_result


def test_to_result_ok():
    r = base._to_result(_env(ok=True, status=200, body='{"user": null}'))
    assert (r.ok, r.status, r.data, r.error) == (True, 200, {"user": None}, None)


def test_to_result_204_empty_body():
    r = base._to_result(_env(ok=True, status=204, body=""))
    assert (r.ok, r.status, r.data, r.error) == (True, 204, None, None)


def test_to_result_bad_json_body():
    r = base._to_result(_env(ok=True, status=200, body="<html>"))
    assert (r.ok, r.status, r.data, r.error) == (False, 200, None, "bad_json")


def test_to_result_bad_outer_json():
    assert base._to_result("not json").error == "bad_json"
    assert base._to_result("[1]").error == "bad_json"


def test_to_result_html_404():
    r = base._to_result(_env(ok=False, status=404, body="<!doctype html><h1>404</h1>"))
    assert (r.ok, r.status, r.data, r.error) == (False, 404, None, "http_404")


def test_to_result_error_envelope_parsed():
    body = json.dumps({"error": {"code": "csrf_failed", "message": "x", "details": None}})
    r = base._to_result(_env(ok=False, status=403, body=body))
    assert r.error == "http_403" and r.error_code == "csrf_failed"


@pytest.mark.parametrize("err", ["timeout", "network", "bad_request"])
def test_to_result_bridge_errors(err):
    r = base._to_result(_env(ok=False, status=0, error=err))
    assert (r.ok, r.status, r.data, r.error) == (False, 0, None, err)


def test_offline_client():
    req = OfflineApiClient().start("GET", "/api/auth/me")
    assert req.done and req.result.error == "offline" and not req.result.ok


# ---------------------------------------------------------------- desktop exception mapping


def test_desktop_exception_mapping():
    m = desktop_client.map_exception
    assert m(TimeoutError()).error == "timeout"
    assert m(socket.timeout()).error == "timeout"
    assert m(urllib.error.URLError(TimeoutError())).error == "timeout"
    assert m(urllib.error.URLError(ConnectionRefusedError())).error == "network"
    assert m(OSError("x")).error == "network"
    assert m(ValueError("x")).error == "network"
    import io

    err = urllib.error.HTTPError("http://x", 422, "u", {}, io.BytesIO(b'{"error": {"code": "validation_error"}}'))
    r = m(err)
    assert (r.status, r.error, r.error_code) == (422, "http_422", "validation_error")
    err = urllib.error.HTTPError("http://x", 500, "u", {}, io.BytesIO(b"<html>"))
    assert (m(err).status, m(err).data) == (500, None)


def test_desktop_client_network_error_drained_by_pump():
    client = desktop_client.DesktopApiClient(base_url="http://127.0.0.1:9")
    req = client.start("GET", "/api/auth/me", timeout=2.0)
    import time

    deadline = time.monotonic() + 10
    while not req.done and time.monotonic() < deadline:
        client.pump()
        time.sleep(0.01)
    assert req.done and req.result.error in ("network", "timeout")


def test_create_client_desktop(monkeypatch):
    monkeypatch.setenv("BANDO_OFFLINE", "1")
    assert isinstance(net.create_client(), OfflineApiClient)
    monkeypatch.setenv("BANDO_OFFLINE", "0")
    assert isinstance(net.create_client(), desktop_client.DesktopApiClient)


def test_create_client_web(monkeypatch):
    monkeypatch.setattr(net, "IS_WEB", True)
    monkeypatch.setattr(platform, "window", FakeWindow(), raising=False)
    assert isinstance(net.create_client(), WebApiClient)
    win = FakeWindow()
    win.BandoBridge.version = "1"
    monkeypatch.setattr(platform, "window", win, raising=False)
    assert isinstance(net.create_client(), OfflineApiClient)
    monkeypatch.setattr(platform, "window", object(), raising=False)  # eval missing -> exception -> offline
    assert isinstance(net.create_client(), OfflineApiClient)


# ---------------------------------------------------------------- js helpers against a fake platform.window


@pytest.fixture(params=["direct", "eval"])
def window(request, monkeypatch):
    win = FakeWindow(FakeBridge())
    monkeypatch.setattr(platform, "window", win, raising=False)
    monkeypatch.setattr(js, "BRIDGE_CALL_MODE", request.param)
    return win


def test_send_payload_small_passthrough(window):
    assert js.send_payload("abc") == "abc"
    assert window.BandoBridge.calls == []


def test_large_payload_staged_and_round_trip(window):
    text = json.dumps({"x": "Hoàng Sa " * 40000}, ensure_ascii=True)
    assert len(text) > 300000
    value = js.send_payload(text)
    assert value == "@staged"
    assert js.call("storageSet", "save:v1:guest", value) == "1"
    back = js.read_result(js.call("storageGet", "save:v1:guest"))
    assert back == text and json.loads(back)["x"].startswith("Hoàng Sa")
    bridge = window.BandoBridge
    assert all(t is str for t in bridge.arg_types)
    assert bridge.max_arg_len <= js.CHUNK + 64
    assert "1" not in bridge.results  # released


def test_read_result_pending_returns_none(window):
    window.BandoBridge.responder = lambda m, p, b: None
    rid = js.call("request", "GET", "/api/auth/me", "", "8000")
    assert js.read_result(rid) is None


def test_web_client_request_flow(window):
    window.BandoBridge.responder = lambda m, p, b: {"ok": True, "status": 200, "body": json.dumps({"echo": json.loads(b)})}
    client = WebApiClient()
    body = {"name": "Quần đảo Trường Sa", "n": 3, "none": None, "big": "x" * 40000}
    req = client.start("POST", "/api/analytics/events", body, 8.0)
    assert not req.done
    client.pump()
    assert req.done and req.result.ok and req.result.data["echo"] == body
    method, path, sent, timeout = window.BandoBridge.requests[0]
    assert (method, path, timeout) == ("POST", "/api/analytics/events", "8000")
    assert sent.isascii()
    assert all(t is str for t in window.BandoBridge.arg_types)


def test_web_client_get_sends_empty_body(window):
    client = WebApiClient()
    req = client.start("GET", "/api/auth/me")
    client.pump()
    assert req.result.ok and window.BandoBridge.requests[0][2] == ""


def test_web_client_deadline_timeout(window):
    window.BandoBridge.responder = lambda m, p, b: None
    now = [100.0]
    client = WebApiClient(clock=lambda: now[0])
    req = client.start("GET", "/api/auth/me", timeout=8.0)
    client.pump()
    assert not req.done
    now[0] += 10.5
    client.pump()
    assert req.done and req.result.error == "timeout"
    assert ("release", ("1",)) in window.BandoBridge.calls


def test_web_client_bridge_error(monkeypatch):
    monkeypatch.setattr(platform, "window", object(), raising=False)
    req = WebApiClient().start("GET", "/api/auth/me")
    assert req.done and req.result.error == "bridge_error"


def test_game_api_paths():
    calls = []

    class C:
        online_capable = True

        def start(self, method, path, body=None, timeout=8.0):
            calls.append((method, path, body))
            return base.PendingRequest(method, path)

        def pump(self):
            pass

    g = net_api.GameApi(C())
    g.me(); g.content_bundle(); g.get_progress(); g.put_chapter_progress("ch1", {"a": 1}); g.put_review({"s": 1})
    g.import_guest({"c": 1}); g.leaderboard(5); g.send_analytics({"e": 1})
    assert [c[:2] for c in calls] == [
        ("GET", "/api/auth/me"), ("GET", "/api/content/bundle"), ("GET", "/api/progress"),
        ("PUT", "/api/progress/chapters/ch1"), ("PUT", "/api/progress/review"),
        ("POST", "/api/progress/import-guest"), ("GET", "/api/leaderboard?limit=5"),
        ("POST", "/api/analytics/events"),
    ]
    assert g.online_capable
