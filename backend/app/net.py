"""Client IP resolution (§B12). Uvicorn runs with --no-proxy-headers; the app trusts exactly
TRUSTED_PROXY_HOPS proxies and takes the X-Forwarded-For entry they appended (rightmost-hops)."""

from __future__ import annotations


def client_ip_from(headers_xff: str, peer: str | None, hops: int) -> str:
    xff = [p.strip() for p in (headers_xff or "").split(",") if p.strip()]
    if hops and len(xff) >= hops:
        return xff[-hops]
    return peer or "unknown"


def client_ip(request) -> str:
    hops = request.app.state.settings.TRUSTED_PROXY_HOPS
    peer = request.client.host if request.client else None
    return client_ip_from(request.headers.get("x-forwarded-for", ""), peer, hops)


def client_ip_scope(scope, hops: int) -> str:
    """Same rule for pure ASGI middlewares (no Request object)."""
    xff = ""
    for name, value in scope.get("headers") or []:
        if name == b"x-forwarded-for":
            xff = value.decode("latin-1")
            break
    client = scope.get("client")
    return client_ip_from(xff, client[0] if client else None, hops)
