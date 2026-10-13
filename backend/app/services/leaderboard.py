"""Leaderboard (§B6.5): active players with >=1 progress row, competition ranking on (score, stars)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Progress, User


def _standings(db: Session) -> list[dict]:
    rows = db.execute(
        select(Progress, User.display_name)
        .join(User, User.id == Progress.user_id)
        .where(User.role == "player", User.is_active.is_(True))
    ).all()
    per_user: dict[int, dict] = {}
    for prog, display_name in rows:
        item = per_user.setdefault(
            prog.user_id,
            {
                "user_id": prog.user_id,
                "display_name": display_name,
                "total_score": 0,
                "total_stars": 0,
                "chapters_completed": 0,
                "_last": None,
            },
        )
        item["total_score"] += prog.best_score or 0
        item["total_stars"] += prog.stars or 0
        item["chapters_completed"] += 1 if prog.completed else 0
        if prog.updated_at is not None and (item["_last"] is None or prog.updated_at > item["_last"]):
            item["_last"] = prog.updated_at
    items = sorted(
        per_user.values(),
        key=lambda i: (-i["total_score"], -i["total_stars"], i["_last"].timestamp() if i["_last"] else 0, i["user_id"]),
    )
    rank, prev = 0, None
    for pos, item in enumerate(items, start=1):
        key = (item["total_score"], item["total_stars"])
        if key != prev:
            rank, prev = pos, key
        item["rank"] = rank
    return items


def _public(item: dict) -> dict:
    return {
        "rank": item["rank"],
        "user_id": item["user_id"],
        "display_name": item["display_name"],
        "total_score": item["total_score"],
        "total_stars": item["total_stars"],
        "chapters_completed": item["chapters_completed"],
    }


def leaderboard(db: Session, limit: int, user: User | None) -> dict:
    items = _standings(db)
    me = None
    if user is not None and user.role == "player" and user.is_active:
        mine = next((i for i in items if i["user_id"] == user.id), None)
        if mine is not None:
            me = _public(mine)
    return {"items": [_public(i) for i in items[:limit]], "me": me}
