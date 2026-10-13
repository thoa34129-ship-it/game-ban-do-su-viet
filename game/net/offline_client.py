"""OfflineApiClient: every request resolves immediately as "offline" (§B4.2)."""

from net.base import PendingRequest
from net.types import ApiResult


class OfflineApiClient:
    online_capable = False

    def start(self, method, path, body=None, timeout=8.0):
        req = PendingRequest(method, path)
        req.resolve(ApiResult(False, 0, None, "offline"))
        return req

    def pump(self):
        return None
