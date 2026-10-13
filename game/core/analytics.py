"""Analytics batcher (§B8, web only).

- payload capped at 512 B serialized (else {"truncated": true});
- flush every 30 s or at 20 buffered events; requests of <= 20 events, one in flight;
- 202 -> drop; network / timeout / http_429 / http_5xx -> back to the front of the persisted queue (cap 200,
  oldest dropped) and stop until the next trigger; anything else -> drop and print.
"""

import json
import time
import uuid

PAYLOAD_CAP = 512
MAX_BATCH = 20
FLUSH_COUNT = 20
FLUSH_INTERVAL_S = 30.0
QUEUE_CAP = 200


def _cap_payload(payload):
    payload = dict(payload or {})
    size = len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return payload if size <= PAYLOAD_CAP else {"truncated": True}


def retryable(result):
    if result.error in ("network", "timeout", "http_429"):
        return True
    return 500 <= int(result.status or 0) <= 599


class AnalyticsBatcher:
    def __init__(self, api, save=None, enabled=True, online=True, session_id=None, now_ms=None):
        self.api = api
        self.save = save
        self.enabled = bool(enabled)   # False on desktop: nothing is collected or sent
        self.online = bool(online)     # False in Offline mode: events are only queued locally
        self.session_id = session_id or str(uuid.uuid4())
        self.now_ms = now_ms or (lambda: int(time.time() * 1000))
        self.buffer = []
        self._own_queue = []
        self._timer = 0.0
        self._inflight = None  # (PendingRequest, events)

    @property
    def queue(self):
        return self.save.analytics_queue if self.save is not None else self._own_queue

    def _set_queue(self, events):
        if len(events) > QUEUE_CAP:  # drop the oldest events (by ts), keep the order of the rest
            ranked = sorted(range(len(events)), key=lambda i: (events[i].get("ts", 0), i))
            drop = set(ranked[: len(events) - QUEUE_CAP])
            events = [e for i, e in enumerate(events) if i not in drop]
        if self.save is not None:
            self.save.data["analytics_queue"] = events
            self.save.write()
        else:
            self._own_queue = events

    def track(self, name, chapter_id=None, payload=None):
        if not self.enabled:
            return
        self.buffer.append({"name": name, "ts": int(self.now_ms()), "chapter_id": chapter_id, "payload": _cap_payload(payload)})

    def update(self, dt):
        if not self.enabled:
            return
        self.pump()
        self._timer += dt
        if self._timer >= FLUSH_INTERVAL_S or len(self.buffer) >= FLUSH_COUNT:
            self.flush()

    def flush(self):
        """A flush trigger: send pending events (online) or persist the buffer (offline)."""
        if not self.enabled:
            return
        self._timer = 0.0
        if not self.online:
            if self.buffer:
                self._set_queue(list(self.queue) + self.buffer)
                self.buffer = []
            return
        if self._inflight is None:
            self._send_next()

    def _send_next(self):
        pending = self.buffer + list(self.queue)
        if not pending:
            return
        batch = pending[:MAX_BATCH]
        from_buffer = min(len(self.buffer), len(batch))
        self.buffer = self.buffer[from_buffer:]
        rest = len(batch) - from_buffer
        if rest:
            self._set_queue(list(self.queue)[rest:])
        req = self.api.send_analytics({"session_id": self.session_id, "events": batch})
        self._inflight = (req, batch)

    def pump(self):
        if self._inflight is None or not self._inflight[0].done:
            return
        req, batch = self._inflight
        self._inflight = None
        res = req.result
        if res.ok:
            self._send_next()  # keep draining, one request at a time
        elif retryable(res):
            self._set_queue(batch + list(self.queue))
        else:
            print("[analytics] dropped %d: %s" % (len(batch), res.error))

    @property
    def idle(self):
        return self._inflight is None
