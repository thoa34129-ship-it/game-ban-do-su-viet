"""GameApi: typed wrappers used by scenes; each returns a PendingRequest (§B4.2, shapes §B6)."""

from core.config import REQUEST_TIMEOUT_S


class GameApi:
    def __init__(self, client):
        self.client = client

    @property
    def online_capable(self):
        return bool(getattr(self.client, "online_capable", False))

    def pump(self):
        self.client.pump()

    def _start(self, method, path, body=None, timeout=REQUEST_TIMEOUT_S):
        return self.client.start(method, path, body, timeout)

    def me(self):
        return self._start("GET", "/api/auth/me")

    def content_bundle(self):
        return self._start("GET", "/api/content/bundle")

    def get_progress(self):
        return self._start("GET", "/api/progress")

    def put_chapter_progress(self, chapter_id, payload):
        return self._start("PUT", "/api/progress/chapters/" + chapter_id, payload)

    def put_review(self, payload):
        return self._start("PUT", "/api/progress/review", payload)

    def import_guest(self, payload):
        return self._start("POST", "/api/progress/import-guest", payload)

    def leaderboard(self, limit=20):
        return self._start("GET", "/api/leaderboard?limit=%d" % int(limit))

    def send_analytics(self, batch):
        return self._start("POST", "/api/analytics/events", batch)
