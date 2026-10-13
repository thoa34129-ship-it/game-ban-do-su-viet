"""Analytics API (§B6.6) – Public, user attached when logged in."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.ratelimit import ip_limit
from app.schemas.analytics import AnalyticsBatchIn
from app.security import get_optional_user
from app.services.analytics import record_batch

router = APIRouter(prefix="/api/analytics")


@router.post("/events", status_code=202, dependencies=[Depends(ip_limit("analytics", "analytics"))])
def post_events(
    body: AnalyticsBatchIn,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    events = [e.model_dump() for e in body.events]
    accepted = record_batch(db, body.session_id, events, user.id if user else None)
    return JSONResponse({"accepted": accepted}, status_code=202)
