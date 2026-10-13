"""In-memory sliding-window rate limiter (§B14.2). One instance per app; single process only."""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from fastapi import Request

from app.errors import AppError
from app.net import client_ip


class SlidingWindowLimiter:
    PRUNE_EVERY = 1000

    def __init__(self, clock=time.monotonic) -> None:
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._ops = 0
        self._max_window = 0.0

    def _window(self, key: str, window_s: float, now: float) -> deque:
        dq = self._hits.get(key)
        if dq is None:
            dq = self._hits[key] = deque()
        while dq and dq[0] <= now - window_s:
            dq.popleft()
        return dq

    def _maybe_prune(self, now: float, window_s: float) -> None:
        # Keys use different windows, so a deque is stale only when older than the largest window seen.
        self._max_window = max(self._max_window, window_s)
        self._ops += 1
        if self._ops % self.PRUNE_EVERY:
            return
        horizon = now - self._max_window
        for key in [k for k, dq in self._hits.items() if not dq or dq[-1] <= horizon]:
            del self._hits[key]

    def _retry_after(self, dq: deque, window_s: float, now: float) -> int:
        return max(1, math.ceil(dq[0] + window_s - now))

    def hit(self, key: str, limit: int, window_s: float) -> tuple[bool, int]:
        """Record one hit if allowed. Returns (allowed, retry_after_seconds)."""
        with self._lock:
            now = self._clock()
            dq = self._window(key, window_s, now)
            if len(dq) >= limit:
                return False, self._retry_after(dq, window_s, now)
            dq.append(now)
            self._maybe_prune(now, window_s)
            return True, 0

    def check(self, key: str, limit: int, window_s: float) -> tuple[bool, int]:
        """Like hit() but records nothing (login account-failure check)."""
        with self._lock:
            now = self._clock()
            dq = self._window(key, window_s, now)
            if len(dq) >= limit:
                return False, self._retry_after(dq, window_s, now)
            return True, 0

    def record(self, key: str) -> None:
        with self._lock:
            self._hits.setdefault(key, deque()).append(self._clock())


def rate_limited(retry_after: int) -> AppError:
    return AppError(
        429,
        "rate_limited",
        "Bạn thao tác quá nhanh, vui lòng thử lại sau.",
        {"retry_after": retry_after},
        headers={"Retry-After": str(retry_after)},
    )


def enforce(request: Request, name: str, key: str) -> None:
    """Count one hit for limit `name` (settings.rate(name)) on `key`; 429 when exceeded."""
    settings = request.app.state.settings
    if not settings.RATE_LIMIT_ENABLED:
        return
    limit, window = settings.rate(name)
    allowed, retry = request.app.state.limiter.hit(key, limit, window)
    if not allowed:
        raise rate_limited(retry)


def ip_limit(name: str, prefix: str):
    """FastAPI dependency factory: per-client-IP limit, key '<prefix>:ip:<ip>'."""

    def dependency(request: Request) -> None:
        enforce(request, name, f"{prefix}:ip:{client_ip(request)}")

    return dependency
