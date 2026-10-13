"""PendingRequest, the ApiClient protocol, and the shared raw-response parser (§B4.2)."""

import json
from typing import Protocol

from net.types import ApiResult


class PendingRequest:
    __slots__ = ("method", "path", "done", "result")

    def __init__(self, method="", path=""):
        self.method = method
        self.path = path
        self.done = False
        self.result = None

    def resolve(self, result):
        if not self.done:
            self.result = result
            self.done = True


class ApiClient(Protocol):
    online_capable: bool

    def start(self, method: str, path: str, body: dict = None, timeout: float = 8.0) -> PendingRequest: ...

    def pump(self) -> None: ...


def http_result(status, body_text):
    """Result for an HTTP status + body text (shared by the bridge envelope and the desktop client)."""
    data, parse_failed = None, False
    if body_text:
        try:
            data = json.loads(body_text)
        except (ValueError, TypeError):
            data, parse_failed = None, True
    if not 200 <= status < 300:
        return ApiResult(False, status, data, "http_%d" % status)
    if parse_failed:
        return ApiResult(False, status, None, "bad_json")
    return ApiResult(True, status, data, None)


def _to_result(raw):
    """Parse the bridge's ASCII JSON envelope {ok, status, body} | {ok:false, status:0, error}."""
    try:
        outer = json.loads(raw)
    except (ValueError, TypeError):
        return ApiResult(False, 0, None, "bad_json")
    if not isinstance(outer, dict):
        return ApiResult(False, 0, None, "bad_json")
    if "error" in outer:
        return ApiResult(False, 0, None, str(outer["error"]))
    try:
        status = int(outer["status"])
    except (KeyError, ValueError, TypeError):
        return ApiResult(False, 0, None, "bad_json")
    body = outer.get("body")
    return http_result(status, body if isinstance(body, str) else "")
