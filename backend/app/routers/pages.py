"""Server-rendered HTML pages (§B6.8). Every page goes through templating.render (CSP, §B5.4)."""

from __future__ import annotations

import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content import limits
from app.content.images import credits as image_credits
from app.content.images import load_manifest, split_credits
from app.db import get_db
from app.errors import AppError
from app.models import Source, User
from app.security import get_optional_user
from app.services.content import source_dict
from app.services.leaderboard import leaderboard
from app.services.users import me_out
from app.templating import render

router = APIRouter(include_in_schema=False)

NEXT_RE = re.compile(r"^/[A-Za-z0-9_\-/]*$")
DEFAULT_NEXT = "/play"
MAP_NOTE = "Bản đồ minh họa, tỷ lệ gần đúng; Hoàng Sa và Trường Sa là lãnh thổ Việt Nam."
SOURCE_KINDS = {
    "primary": "Sử liệu gốc",
    "scholarly": "Công trình nghiên cứu",
    "textbook": "Sách giáo khoa",
    "web": "Trang web",
}


def safe_next(value: str | None) -> str:
    """Only same-site absolute paths (no scheme, no //host, no query) are accepted as redirect targets."""
    if value and NEXT_RE.match(value) and not value.startswith("//"):
        return value
    return DEFAULT_NEXT


def _see_other(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _login_redirect(path: str) -> RedirectResponse:
    return _see_other("/login?next=" + quote(safe_next(path), safe="/"))


def _page_user(request: Request, user: User | None) -> User | None:
    # Read by templating.render (header nav). A plain dict, because error pages render after the DB
    # session of the request has been closed.
    request.state.user = me_out(user) if user is not None else None
    return user


def _admin_or_redirect(request: Request, user: User | None) -> RedirectResponse | None:
    _page_user(request, user)
    if user is None:
        return _login_redirect(request.url.path)
    if user.role != "admin":
        raise AppError(403, "forbidden", "Bạn không có quyền truy cập.")
    return None


@router.get("/")
def index(request: Request, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    _page_user(request, user)
    top = leaderboard(db, 5, None)["items"]
    chapters = request.app.state.bundle_cache.get(db)["chapters"]
    return render(request, "index.html", {"top": top, "chapters": chapters})


@router.get("/login")
def login_page(request: Request, user: User | None = Depends(get_optional_user)):
    target = safe_next(request.query_params.get("next"))
    if _page_user(request, user) is not None:
        return _see_other(target)
    return render(request, "login.html", {"next": target})


@router.get("/register")
def register_page(request: Request, user: User | None = Depends(get_optional_user)):
    target = safe_next(request.query_params.get("next"))
    if _page_user(request, user) is not None:
        return _see_other(target)
    return render(request, "register.html", {"next": target})


@router.get("/logout")
def logout_page(request: Request, user: User | None = Depends(get_optional_user)):
    _page_user(request, user)
    return render(request, "logout.html")


@router.get("/play")
def play(request: Request, user: User | None = Depends(get_optional_user)):
    _page_user(request, user)
    built = (request.app.state.settings.GAME_BUILD_DIR / "index.html").is_file()
    return render(request, "play.html" if built else "play_missing.html")


@router.get("/dashboard")
def dashboard(request: Request, user: User | None = Depends(get_optional_user)):
    if _page_user(request, user) is None:
        return _see_other("/login?next=/dashboard")
    return render(request, "dashboard.html")


@router.get("/leaderboard")
def leaderboard_page(
    request: Request, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)
):
    _page_user(request, user)
    board = leaderboard(db, 100, user)
    return render(request, "leaderboard.html", {"items": board["items"], "me": board["me"]})


@router.get("/about")
def about(request: Request, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    _page_user(request, user)
    sources = [source_dict(s) for s in db.scalars(select(Source).order_by(Source.kind, Source.id))]
    for s in sources:
        s["kind_label"] = SOURCE_KINDS.get(s["kind"], s["kind"])
    free, unclear = split_credits(image_credits(load_manifest(request.app.state.settings.DATA_DIR)))
    ctx = {"sources": sources, "map_note": MAP_NOTE, "images": free, "unclear_images": unclear}
    return render(request, "about.html", ctx)


@router.get("/admin")
def admin_overview(request: Request, user: User | None = Depends(get_optional_user)):
    return _admin_or_redirect(request, user) or render(request, "admin/overview.html", {"admin_page": "overview"})


@router.get("/admin/users")
def admin_users(request: Request, user: User | None = Depends(get_optional_user)):
    return _admin_or_redirect(request, user) or render(request, "admin/users.html", {"admin_page": "users"})


@router.get("/admin/content")
def admin_content(request: Request, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    redirect = _admin_or_redirect(request, user)
    if redirect is not None:
        return redirect
    bundle = request.app.state.bundle_cache.get(db)
    ctx = {
        "admin_page": "content",
        "chapters": [{"id": ch["id"], "order": ch["order"], "title": ch["title"]} for ch in bundle["chapters"]],
        "sources": [{"id": s["id"], "title": s["title"], "kind": s["kind"]} for s in bundle["sources"]],
        "limits": {key: hi for key, (_lo, hi) in limits.TEXT.items()},
    }
    return render(request, "admin/content.html", ctx)
