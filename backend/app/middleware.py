"""Pure ASGI middlewares (§B12): security headers + cache policy (M4), body size limit, request log."""

from __future__ import annotations

import json
import logging
import time

from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("app.request")

BODY_LIMIT = 64 * 1024
IMPORT_BODY_LIMIT = 1024 * 1024
IMPORT_PATH = "/api/admin/import"
NO_CACHE_PREFIXES = ("/play/app/", "/static/")
QUIET_PREFIXES = ("/play/app/", "/static/")


def _has_header(headers, name: bytes) -> bool:
    return any(n.lower() == name for n, _ in headers)


class SecurityHeadersMiddleware:
    """nosniff, Referrer-Policy, X-Frame-Options, HSTS (production), and Cache-Control: no-cache on
    /play/app/* and /static/* unless the response already has a Cache-Control (M4). No CSP here: only
    templating.render adds it."""

    def __init__(self, app, settings) -> None:
        self.app = app
        self.production = settings.is_production

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        no_cache = path.startswith(NO_CACHE_PREFIXES)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                hdrs = list(message.get("headers") or [])
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"same-origin"),
                    (b"x-frame-options", b"SAMEORIGIN"),
                ]
                if self.production:
                    extra.append((b"strict-transport-security", b"max-age=31536000"))
                if no_cache:
                    extra.append((b"cache-control", b"no-cache"))
                for name, value in extra:
                    if not _has_header(hdrs, name):
                        hdrs.append((name, value))
                message = {**message, "headers": hdrs}
            await send(message)

        await self.app(scope, receive, send_wrapper)


class _TooLarge(StarletteHTTPException):
    """Must subclass Starlette's HTTPException: FastAPI re-raises those from the body reader but turns any
    other exception into a 400 (fastapi/routing.py)."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail="payload_too_large")


_TOO_LARGE_BODY = json.dumps(
    {"error": {"code": "payload_too_large", "message": "Dữ liệu gửi lên quá lớn.", "details": None}},
    ensure_ascii=False,
).encode("utf-8")


class BodySizeLimitMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = IMPORT_BODY_LIMIT if scope.get("path") == IMPORT_PATH else BODY_LIMIT
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > limit:
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 413,
                            "headers": [
                                (b"content-type", b"application/json"),
                                (b"content-length", str(len(_TOO_LARGE_BODY)).encode()),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": _TOO_LARGE_BODY})
                    return
                break

        total = 0

        async def receive_wrapper():
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    raise _TooLarge()
            return message

        await self.app(scope, receive_wrapper, send)


class RequestLogMiddleware:
    """method, path, status, duration_ms and user_id at INFO; /play/app/* and /static/* are skipped."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path", "").startswith(QUIET_PREFIXES):
            await self.app(scope, receive, send)
            return
        state = scope.setdefault("state", {})
        start = time.perf_counter()
        status = {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            log.info(
                "%s %s %s %.1fms user_id=%s",
                scope.get("method"),
                scope.get("path"),
                status["code"],
                (time.perf_counter() - start) * 1000,
                state.get("user_id"),
            )
