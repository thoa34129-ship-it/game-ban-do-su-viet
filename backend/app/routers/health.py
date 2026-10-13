"""GET /api/health (§B6.1)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import APP_VERSION
from app.net import client_ip

router = APIRouter()
log = logging.getLogger("app.health")


@router.get("/api/health")
def health(request: Request):
    log.debug("health client_ip=%s xff=%s", client_ip(request), request.headers.get("x-forwarded-for", ""))
    try:
        with request.app.state.db.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        log.error("health: database error: %s", exc)
        return JSONResponse({"status": "degraded", "db": "error"}, status_code=503)
    return {"status": "ok", "db": "ok", "version": APP_VERSION}
