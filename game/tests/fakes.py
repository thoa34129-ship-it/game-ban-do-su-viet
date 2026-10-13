"""Test doubles: a Python model of window.BandoBridge v2 (fake platform.window), a scripted ApiClient, and an
in-memory Storage. Shared by test_net_parse/test_save/test_boot_mode/test_analytics_batcher."""

import json
import re

from net.base import PendingRequest, http_result
from net.types import ApiResult

PART = 32768


class FakeBridge:
    """Mirrors the JS bridge of §B4.1 and records the Python type of every argument."""

    version = "2"

    def __init__(self, responder=None):
        self.calls = []          # (name, args)
        self.arg_types = []      # every argument's type
        self.results = {}
        self.staged = ""
        self.seq = 0
        self.local = {}
        self.requests = []       # (method, path, body, timeout)
        self.responder = responder or (lambda m, p, b: {"ok": True, "status": 200, "body": "{}"})
        self.max_arg_len = 0

    def _record(self, name, args):
        self.calls.append((name, args))
        for a in args:
            self.arg_types.append(type(a))
            assert type(a) is str, (name, a)
            assert a.isascii(), (name, a[:40])
            self.max_arg_len = max(self.max_arg_len, len(a))

    def _store(self, rid, s):
        parts = [s[i:i + PART] for i in range(0, len(s), PART)] or [""]
        self.results[rid] = parts

    def _new_id(self):
        self.seq += 1
        return str(self.seq)

    def _take(self, v):
        if v == "@staged":
            s, self.staged = self.staged, ""
            return s
        return v

    def stage(self, chunk):
        self._record("stage", (chunk,))
        self.staged += chunk
        return str(len(self.staged))

    def request(self, method, path, body, timeout):
        self._record("request", (method, path, body, timeout))
        body = self._take(body)
        rid = self._new_id()
        self.requests.append((method, path, body, timeout))
        env = self.responder(method, path, body)
        if env is None:
            self.results[rid] = None  # pending forever
        else:
            self._store(rid, json.dumps(env, ensure_ascii=True))
        return rid

    def poll(self, rid):
        self._record("poll", (rid,))
        v = self.results.get(rid)
        return str(len(v)) if isinstance(v, list) else ""

    def part(self, rid, i):
        self._record("part", (rid, i))
        v = self.results.get(rid)
        return v[int(i)] if isinstance(v, list) and int(i) < len(v) else ""

    def release(self, rid):
        self._record("release", (rid,))
        self.results.pop(rid, None)
        return "1"

    def storageGet(self, key):  # noqa: N802 - JS name
        self._record("storageGet", (key,))
        rid = self._new_id()
        self._store(rid, self.local.get("bando:" + key, ""))
        return rid

    def storageSet(self, key, value):  # noqa: N802
        self._record("storageSet", (key, value))
        self.local["bando:" + key] = self._take(value)
        return "1"

    def storageRemove(self, key):  # noqa: N802
        self._record("storageRemove", (key,))
        self.local.pop("bando:" + key, None)
        return "1"


class FakeWindow:
    def __init__(self, bridge=None):
        self.BandoBridge = bridge or FakeBridge()
        self.evals = []

    def eval(self, code):
        self.evals.append(code)
        assert type(code) is str and code.isascii()
        if code.startswith("typeof window.BandoBridge"):
            return self.BandoBridge.version
        m = re.match(r"^BandoBridge\.(\w+)\((.*)\)$", code, re.S)
        assert m, code
        args = json.loads("[" + m.group(2) + "]")
        return getattr(self.BandoBridge, m.group(1))(*args)


class FakeClient:
    """Scripted ApiClient. handler(method, path, body) -> ApiResult | None (None = stays pending until
    resolve_pending). Requests resolve on pump() unless immediate=True."""

    online_capable = True

    def __init__(self, handler=None, immediate=False):
        self.handler = handler or (lambda m, p, b: ApiResult(False, 0, None, "network"))
        self.immediate = immediate
        self.calls = []
        self._queue = []

    def start(self, method, path, body=None, timeout=8.0):
        req = PendingRequest(method, path)
        self.calls.append((method, path, json.loads(json.dumps(body)) if body is not None else None))
        result = self.handler(method, path, body)
        if result is not None and self.immediate:
            req.resolve(result)
        else:
            self._queue.append((req, result))
        return req

    def pump(self):
        keep = []
        for req, result in self._queue:
            if result is None:
                keep.append((req, result))
            else:
                req.resolve(result)
        self._queue = keep

    def paths(self, method=None):
        return [p for m, p, _ in self.calls if method is None or m == method]


def ok(data, status=200):
    return ApiResult(True, status, data, None)


def http(status, code="x", message="m"):
    return http_result(status, json.dumps({"error": {"code": code, "message": message, "details": None}}))


class FakeServer:
    """Minimal in-memory model of the progress API (monotonic merge via merge_chapter_local).

    `fail` maps a path prefix to an ApiResult (or None = pending forever) returned instead of the normal answer."""

    def __init__(self, content, user=None, bundle=None):
        self.content = content
        self.user = user
        self.bundle = bundle
        self.records = {}
        self.review = {"session": 0, "items": []}
        self.fail = {}
        self.imports = []

    def __call__(self, method, path, body):
        from logic.progress_merge import merge_chapter_local

        for prefix, result in self.fail.items():
            if path.startswith(prefix):
                return result
        if path == "/api/auth/me":
            return ok({"user": self.user})
        if path == "/api/content/bundle":
            return ok(self.bundle) if self.bundle is not None else ApiResult(False, 0, None, "network")
        if path.startswith("/api/progress/chapters/"):
            cid = path.rsplit("/", 1)[1]
            chapter = self.content.chapter(cid)
            if chapter is None:
                return http(404, "not_found")
            rec = merge_chapter_local(self.records.get(cid), body, chapter)
            rec["updated_at"] = "2025-01-01T00:00:00Z"
            self.records[cid] = rec
            return ok(json.loads(json.dumps(rec)))
        if path == "/api/progress/review":
            self.review = json.loads(json.dumps(body))
            return ok(json.loads(json.dumps(self.review)))
        if path == "/api/progress":
            return ok(self.state())
        if path == "/api/progress/import-guest":
            self.imports.append(json.loads(json.dumps(body)))
            for cid, payload in body["chapters"].items():
                chapter = self.content.chapter(cid)
                if chapter is not None:
                    self.records[cid] = merge_chapter_local(self.records.get(cid), payload, chapter)
            return ok(self.state())
        if path == "/api/analytics/events":
            return ok({"accepted": len(body["events"])}, 202)
        return http(404, "not_found")

    def state(self):
        return json.loads(json.dumps({"chapters": self.records, "review": self.review,
                                      "totals": {"score": 0, "stars": 0, "chapters_completed": 0}}))


class MemStorage:
    def __init__(self, data=None):
        self.data = dict(data or {})
        self.toasts = []

    def get(self, key):
        return self.data.get(key, "")

    def set(self, key, value):
        assert isinstance(value, str)
        self.data[key] = value
        return True

    def remove(self, key):
        self.data.pop(key, None)
        return True
