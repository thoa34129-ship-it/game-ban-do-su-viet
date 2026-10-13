"""Jinja2 rendering. render() is the only place that adds the Content-Security-Policy (§B5.4)."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-src 'self'; "
    "connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
)


def make_templates(directory) -> Jinja2Templates:
    return Jinja2Templates(directory=str(directory))


OG_IMAGE_PATH = "/static/img/og-image.jpg"


def og_image_url(request: Request) -> str:
    """Absolute URL of the share image (og:image must be absolute). Production is behind TLS on Render and
    uvicorn runs without proxy headers, so the scheme is forced to https there."""
    settings = getattr(request.app.state, "settings", None)
    scheme = "https" if settings is not None and settings.is_production else request.url.scheme
    return f"{scheme}://{request.url.netloc}{OG_IMAGE_PATH}"


def render(request: Request, name: str, ctx: dict | None = None, status: int = 200) -> HTMLResponse:
    templates: Jinja2Templates = request.app.state.templates
    state = request.scope.get("state") or {}
    context = {
        "current_user": state.get("user"),
        "csrf_token": state.get("csrf_token"),
        "og_image_url": og_image_url(request),
        **(ctx or {}),
    }
    response = templates.TemplateResponse(request, name, context, status_code=status)
    response.headers["Content-Security-Policy"] = CSP
    return response
