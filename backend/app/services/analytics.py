"""Analytics ingest (N8 bounded ts) and the admin summary (§B6.7, computed in Python for portability)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import AnalyticsEvent, Chapter, Progress, Question, ReviewItem, User

TS_WINDOW_MS = 7 * 86400 * 1000


def client_time(ts_ms: int, now: datetime) -> datetime:
    """Client ts if within ±7 days of server time (numeric check first, N8), else server time."""
    now_ms = int(now.timestamp() * 1000)
    if abs(ts_ms - now_ms) <= TS_WINDOW_MS:
        return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    return now


def record_batch(db: Session, session_id: str, events: list[dict], user_id: int | None) -> int:
    now = utcnow()
    for ev in events:
        db.add(
            AnalyticsEvent(
                user_id=user_id,
                session_id=session_id,
                name=ev["name"],
                chapter_id=ev.get("chapter_id"),
                payload=dict(ev.get("payload") or {}),
                client_ts=client_time(ev["ts"], now),
                created_at=now,
            )
        )
    db.commit()
    return len(events)


def summary(db: Session, days: int, now: datetime | None = None) -> dict:
    now = now or utcnow()
    since = now - timedelta(days=days)

    users = list(db.scalars(select(User)))
    active_players = {u.id for u in users if u.role == "player" and u.is_active}
    user_stats = {
        "total": len(users),
        "active": sum(1 for u in users if u.is_active),
        "disabled": sum(1 for u in users if not u.is_active),
        "admins": sum(1 for u in users if u.role == "admin"),
        "new_in_period": sum(1 for u in users if u.created_at is not None and u.created_at >= since),
    }

    events = list(db.scalars(select(AnalyticsEvent).where(AnalyticsEvent.created_at >= since)))
    events_by_name: dict[str, int] = {}
    for ev in events:
        events_by_name[ev.name] = events_by_name.get(ev.name, 0) + 1
    active_in_period = len({ev.user_id for ev in events if ev.user_id is not None})

    sessions_per_day: dict[str, set] = {}
    for ev in events:
        if ev.name == "session_start":
            sessions_per_day.setdefault(ev.created_at.strftime("%Y-%m-%d"), set()).add(ev.session_id)
    first_day = since.date()
    span = (now.date() - first_day).days
    daily = []
    for i in range(span + 1):
        day = (first_day + timedelta(days=i)).isoformat()
        daily.append({"date": day, "sessions": len(sessions_per_day.get(day, ()))})
    if len(daily) > days:  # exactly `days` entries, ending today
        daily = daily[-days:]

    progress_rows = [p for p in db.scalars(select(Progress)) if p.user_id in active_players]
    chapters = []
    for ch in db.scalars(select(Chapter).order_by(Chapter.order_index)):
        rows = [p for p in progress_rows if p.chapter_id == ch.id]
        chapters.append(
            {
                "chapter_id": ch.id,
                "title": ch.title,
                "players_started": sum(1 for p in rows if p.completed_locations),
                "players_completed": sum(1 for p in rows if p.completed),
                "avg_best_score": float(sum(p.best_score for p in rows) / len(rows)) if rows else 0.0,
                "avg_stars": float(sum(p.stars for p in rows) / len(rows)) if rows else 0.0,
            }
        )

    prompts = dict(db.execute(select(Question.id, Question.prompt)).all())
    missed: dict[str, dict] = {}
    for item in db.scalars(select(ReviewItem)):
        entry = missed.setdefault(
            item.question_id,
            {"question_id": item.question_id, "prompt": prompts.get(item.question_id, ""), "total_wrong": 0, "players": 0},
        )
        entry["total_wrong"] += item.wrong_count
        entry["players"] += 1
    most_missed = sorted(missed.values(), key=lambda m: (-m["total_wrong"], m["question_id"]))[:10]

    return {
        "period_days": days,
        "users": user_stats,
        "active_players_in_period": active_in_period,
        "events_by_name": events_by_name,
        "daily_sessions": daily,
        "chapters": chapters,
        "most_missed_questions": most_missed,
    }
