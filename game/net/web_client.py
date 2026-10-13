"""WebApiClient: fetch through window.BandoBridge, polled once per frame (§B4.2)."""

import json
import time

from net import js
from net.base import PendingRequest, _to_result
from net.types import ApiResult

_reported = set()


def bridge_error(name, exc):
    if name not in _reported:
        _reported.add(name)
        print("[net] bridge_error %s: %s" % (name, exc))
    return ApiResult(False, 0, None, "bridge_error")


class WebApiClient:
    online_capable = True

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._pending = []  # [rid, deadline, PendingRequest]

    def start(self, method, path, body=None, timeout=8.0):
        req = PendingRequest(method, path)
        body_s = json.dumps(body, ensure_ascii=True, separators=(",", ":")) if body is not None else ""
        try:
            rid = js.call("request", method, path, js.send_payload(body_s), str(int(timeout * 1000)))
        except Exception as exc:
            req.resolve(bridge_error("request", exc))
            return req
        self._pending.append([rid, self._clock() + timeout + 2, req])
        return req

    def pump(self):
        if not self._pending:
            return
        now = self._clock()
        keep = []
        for item in self._pending:
            rid, deadline, req = item
            try:
                raw = js.read_result(rid)
            except Exception as exc:
                req.resolve(bridge_error("read_result", exc))
                continue
            if raw is not None:
                req.resolve(_to_result(raw))
            elif now > deadline:
                try:
                    js.call("release", rid)
                except Exception:
                    pass
                req.resolve(ApiResult(False, 0, None, "timeout"))
            else:
                keep.append(item)
        self._pending = keep
