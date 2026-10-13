"""DesktopApiClient: urllib in daemon threads, results drained by pump() (§B4.2). Guest-only: no cookies, no CSRF.

threading/urllib are imported lazily so the web build never imports them (§B3.3).
"""

import json
import os

from net.base import PendingRequest, http_result
from net.types import ApiResult


def map_exception(exc):
    """Exception -> ApiResult, checked in the §B4.2 order."""
    import urllib.error

    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        data = None
        if body:
            try:
                data = json.loads(body)
            except ValueError:
                data = None
        return ApiResult(False, int(exc.code), data, "http_%d" % int(exc.code))
    if isinstance(exc, TimeoutError):
        return ApiResult(False, 0, None, "timeout")
    if isinstance(exc, urllib.error.URLError) and isinstance(getattr(exc, "reason", None), TimeoutError):
        return ApiResult(False, 0, None, "timeout")
    if isinstance(exc, (urllib.error.URLError, OSError)):
        return ApiResult(False, 0, None, "network")
    print("[net] unexpected error:", repr(exc))
    return ApiResult(False, 0, None, "network")


class DesktopApiClient:
    online_capable = True

    def __init__(self, base_url=None):
        import queue

        self.base_url = (base_url or os.environ.get("BANDO_API_URL", "http://127.0.0.1:8000")).rstrip("/")
        self._queue = queue.Queue()

    def _worker(self, req, method, path, body, timeout):
        import urllib.request

        try:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
            request = urllib.request.Request(
                self.base_url + path,
                data=data,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method=method,
            )
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                text = resp.read().decode("utf-8", "replace")
                result = http_result(int(resp.status), text)
        except BaseException as exc:  # noqa: BLE001 - every failure becomes an ApiResult
            result = map_exception(exc)
        self._queue.put((req, result))

    def start(self, method, path, body=None, timeout=8.0):
        import threading

        req = PendingRequest(method, path)
        threading.Thread(target=self._worker, args=(req, method, path, body, timeout), daemon=True).start()
        return req

    def pump(self):
        while True:
            try:
                req, result = self._queue.get_nowait()
            except Exception:
                return
            req.resolve(result)
