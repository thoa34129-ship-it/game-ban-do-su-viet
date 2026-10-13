"""CSRF double-submit middleware (§B5.3), pure ASGI.

- Issues `bando_csrf` (not HttpOnly) on any response when the request carried none, unless the response
  already sets it (security.rotate_csrf on login/register/logout).
- Every POST/PUT/PATCH/DELETE under /api/ must send `X-CSRF-Token` equal to the cookie, else 403 csrf_failed.
"""

from __future__ import annotations

import hmac
import json
import logging
import secrets
from http.cookies import SimpleCookie

from app.net import client_ip_scope

log = logging.getLogger("app.csrf")

COOKIE = "bando_csrf"
HEADER = b"x-csrf-token"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
_FAILED = json.dumps(
    {
        "error": {
            "code": "csrf_failed",
            "message": "Phiên làm việc không hợp lệ, vui lòng tải lại trang.",
            "details": None,
        }
    },
    ensure_ascii=False,
).encode("utf-8")


def _cookie_value(headers) -> str | None:
    for name, value in headers:
        if name == b"cookie":
            jar = SimpleCookie()
            try:
                jar.load(value.decode("latin-1"))
            except Exception:  # malformed cookie header: treat as absent
                continue
            if COOKIE in jar and jar[COOKIE].value:
                return jar[COOKIE].value
    return None


def _header(headers, wanted: bytes) -> str | None:
    for name, value in headers:
        if name == wanted:
            return value.decode("latin-1")
    return None


class CSRFMiddleware:
    def __init__(self, app, settings) -> None:
        self.app = app
        self.settings = settings

    def _set_cookie_header(self, value: str) -> tuple[bytes, bytes]:
        parts = [f"{COOKIE}={value}", "SameSite=Lax", "Path=/", f"Max-Age={self.settings.session_max_age}"]
        if self.settings.COOKIE_SECURE:
            parts.append("Secure")
        return b"set-cookie", "; ".join(parts).encode("latin-1")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers") or []
        existing = _cookie_value(headers)
        new_value = None
        if existing is None:
            new_value = secrets.token_urlsafe(32)
            scope.setdefault("state", {})["csrf_token"] = new_value
        else:
            scope.setdefault("state", {})["csrf_token"] = existing

        async def send_wrapper(message):
            if new_value is not None and message["type"] == "http.response.start":
                hdrs = list(message.get("headers") or [])
                already = any(
                    n.lower() == b"set-cookie" and v.startswith(COOKIE.encode() + b"=") for n, v in hdrs
                )
                if not already:
                    hdrs.append(self._set_cookie_header(new_value))
                    message = {**message, "headers": hdrs}
            await send(message)

        if scope.get("method") in UNSAFE and scope.get("path", "").startswith("/api/"):
            sent = _header(headers, HEADER)
            if not existing or not sent or not hmac.compare_digest(sent.encode(), existing.encode()):
                log.info(
                    "csrf_failed path=%s ip=%s",
                    scope.get("path"),
                    client_ip_scope(scope, self.settings.TRUSTED_PROXY_HOPS),
                )
                await send_wrapper(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(_FAILED)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": _FAILED})
                return

        await self.app(scope, receive, send_wrapper)
