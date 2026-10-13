"""FastAPI application factory (§B12).

Middleware order (outermost first): RequestLog -> SecurityHeaders -> BodySizeLimit -> CSRF -> routing.
The /play/app static mount is registered last (§B5.2).
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from app.config import APP_VERSION, Settings
from app.content.validation import validate_map
from app.csrf import CSRFMiddleware
from app.db import Database
from app.errors import install_handlers
from app.middleware import BodySizeLimitMiddleware, RequestLogMiddleware, SecurityHeadersMiddleware
from app.models import Base
from app.ratelimit import SlidingWindowLimiter
from app.routers import admin, analytics, auth, content, health, leaderboard, pages, progress
from app.seed import SeedError, bootstrap_admin
from app.seed import run as run_seed
from app.services.content import BundleCache, load_map
from app.templating import make_templates

log = logging.getLogger("app.main")

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


class StartupError(RuntimeError):
    """Fatal startup problem (invalid map or /data); logged at CRITICAL."""


class OptionalStaticFiles(StaticFiles):
    """StaticFiles whose directory may appear after startup (game build): 404 instead of a RuntimeError."""

    async def __call__(self, scope, receive, send):
        if not os.path.isdir(self.directory):
            raise StarletteHTTPException(status_code=404)
        await super().__call__(scope, receive, send)


def _configure_logging(level: str) -> None:
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(format=LOG_FORMAT)
    logging.getLogger("app").setLevel(level.upper())


def _startup(app: FastAPI) -> None:
    settings = app.state.settings
    db: Database = app.state.db
    Base.metadata.create_all(db.engine)

    # Step 0 (every mode): the map is needed at runtime for E-MAP in admin writes.
    try:
        map_geo = load_map(settings.DATA_DIR)
    except (OSError, ValueError) as exc:
        log.critical("không đọc được bản đồ %s/map/vietnam_map.json: %s", settings.DATA_DIR, exc)
        raise StartupError(str(exc)) from exc
    map_errors = [i for i in validate_map(map_geo) if i.level == "error"]
    if map_errors:
        for i in map_errors:
            log.critical("map %s: %s", i.path, i.message)
        raise StartupError(f"vietnam_map.json không hợp lệ ({len(map_errors)} lỗi)")
    app.state.map_geo = map_geo

    with db.SessionLocal() as session:
        try:
            run_seed(session, settings.SEED_ON_STARTUP, settings.DATA_DIR, map_geo)
        except SeedError as exc:
            log.critical("%s", exc)
            raise StartupError(str(exc)) from exc
        except Exception as exc:
            log.critical("seed failed, content unchanged: %s", exc)
            raise StartupError(str(exc)) from exc
        bootstrap_admin(session, settings)

    if not (settings.GAME_BUILD_DIR / "index.html").is_file():
        log.warning("bản web của trò chơi chưa được build (%s): chạy python game/build_web.py", settings.GAME_BUILD_DIR)
    if settings.is_production and db.url.startswith("sqlite"):
        log.warning("APP_ENV=production đang dùng SQLite: dữ liệu sẽ mất khi container khởi động lại")


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        try:
            settings = Settings()
        except ValidationError as exc:
            logging.basicConfig(format=LOG_FORMAT)
            for err in exc.errors():
                log.critical("cấu hình không hợp lệ: %s", err.get("msg"))
            raise SystemExit(1) from None
    _configure_logging(settings.LOG_LEVEL)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _startup(app)
        try:
            yield
        finally:
            app.state.db.dispose()

    app = FastAPI(title="Bản đồ Sử Việt", version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings.DATABASE_URL)
    app.state.limiter = SlidingWindowLimiter()
    app.state.templates = make_templates(settings.TEMPLATES_DIR)
    app.state.bundle_cache = BundleCache()
    app.state.map_geo = None

    install_handlers(app)

    # add_middleware wraps outward: the last one added is the outermost.
    app.add_middleware(CSRFMiddleware, settings=settings)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(RequestLogMiddleware)

    for module in (health, auth, content, progress, leaderboard, analytics, admin, pages):
        app.include_router(module.router)

    app.mount("/static", OptionalStaticFiles(directory=str(settings.STATIC_DIR), check_dir=False), name="static")
    # Registered after every route, including the HTML pages router.
    app.mount(
        "/play/app",
        OptionalStaticFiles(directory=str(settings.GAME_BUILD_DIR), html=True, check_dir=False),
        name="game",
    )
    return app


app = create_app()
