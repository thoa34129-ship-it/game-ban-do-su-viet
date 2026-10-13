"""Leaderboard API (§B6.5) – Public."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import get_optional_user
from app.services.leaderboard import leaderboard

router = APIRouter(prefix="/api/leaderboard")


@router.get("")
def get_leaderboard(
    limit: int = Query(20, ge=1, le=100),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    return leaderboard(db, limit, user)
