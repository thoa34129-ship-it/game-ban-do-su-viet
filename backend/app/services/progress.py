"""Progress merge (§B6.4, H1): monotonic union/OR/max merge, review replace, guest import."""

from __future__ import annotations

import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import iso_z, utcnow
from app.models import Progress, Question, ReviewItem, User
from app.services import scoring
from app.services.content import ChapterInfo

log = logging.getLogger("app.progress")

MAX_PLAY_TIME_S = 604800


def empty_record(chapter_id: str) -> dict:
    return {
        "chapter_id": chapter_id,
        "completed_locations": [],
        "fragments": [],
        "answers": {},
        "timeline_order": None,
        "completed": False,
        "best_score": 0,
        "stars": 0,
        "best_breakdown": None,
        "play_time_s": 0,
    }


def merge_record(record: dict | None, payload: dict, info: ChapterInfo) -> dict:
    """Pure §B6.4 merge of a ChapterProgressIn dict into a ChapterProgress dict (without updated_at).

    Never lowers best_score, stars (for the same content), completed, completed_locations, fragments or
    play_time_s. Always returns new lists/dicts (N12)."""
    rec = empty_record(info.id) if record is None else record
    loc_set, frag_set = set(info.location_ids), set(info.fragment_ids)

    incoming_locs = list(payload.get("completed_locations") or [])
    incoming_frags = list(payload.get("fragments") or [])
    incoming_answers = dict(payload.get("answers") or {})
    unknown = (
        [x for x in incoming_locs if x not in loc_set]
        + [x for x in incoming_frags if x not in frag_set]
        + [k for k in incoming_answers if k not in info.question_ids]
    )
    if unknown:
        log.info("progress.unknown_ids chapter=%s count=%d", info.id, len(unknown))

    locations = sorted((set(rec["completed_locations"]) & loc_set) | {x for x in incoming_locs if x in loc_set})
    fragments = sorted((set(rec["fragments"]) & frag_set) | {x for x in incoming_frags if x in frag_set})
    # Per question the better answer is kept (equal points: the incoming one), so a worse replay cannot erase the
    # answers that justify best_score; the run check below recomputes from them (L1).
    answers = {k: dict(v) for k, v in (rec["answers"] or {}).items()}
    for key, value in incoming_answers.items():
        if key in info.question_ids:
            new = {
                "correct": bool(value["correct"]),
                "attempts": int(value["attempts"]),
                "hint_used": bool(value["hint_used"]),
            }
            if scoring.answer_points(new) >= scoring.answer_points(answers.get(key)):
                answers[key] = new

    # Same for the timeline: a valid full order replaces the stored one unless it scores fewer points.
    timeline = list(rec["timeline_order"]) if rec["timeline_order"] is not None else None
    incoming_tl = payload.get("timeline_order")
    if incoming_tl is not None:
        n = len(info.timeline_event_ids)
        if len(incoming_tl) == n and len(set(incoming_tl)) == n and set(incoming_tl) == info.timeline_event_ids:
            if timeline is None or (scoring.timeline_points(incoming_tl, info.sort_keys)
                                    >= scoring.timeline_points(timeline, info.sort_keys)):
                timeline = list(incoming_tl)
        else:
            log.info("progress.timeline_rejected chapter=%s", info.id)

    all_done = loc_set.issubset(locations) and timeline is not None
    completed = bool(rec["completed"]) or (bool(payload.get("completed")) and all_done)

    best_score = int(rec["best_score"] or 0)
    best_breakdown = dict(rec["best_breakdown"]) if rec["best_breakdown"] else None
    run = payload.get("run")
    if run is not None and not completed:
        log.info("progress.run_ignored chapter=%s (chapter not completed)", info.id)
    elif run is not None:
        # L1: the client's question and timeline points count only up to what the stored answers and timeline
        # order are worth; the speed points stay client-side (clamped to 0..SPEED_MAX).
        claimed = scoring.clamp_breakdown(run["breakdown"], info.scored_questions)
        clamped = {
            "questions": min(claimed["questions"], scoring.questions_points(answers, info.scored_question_ids)),
            "timeline": min(claimed["timeline"], scoring.timeline_points(timeline, info.sort_keys)),
            "speed": claimed["speed"],
        }
        if clamped != claimed:
            log.info("progress.run_clamped chapter=%s", info.id)
        score = sum(clamped.values())
        if score > best_score:
            best_score, best_breakdown = score, clamped

    play_time = max(int(rec["play_time_s"] or 0), max(0, min(int(payload.get("play_time_s") or 0), MAX_PLAY_TIME_S)))
    return {
        "chapter_id": info.id,
        "completed_locations": locations,
        "fragments": fragments,
        "answers": answers,
        "timeline_order": timeline,
        "completed": completed,
        "best_score": best_score,
        "stars": scoring.stars(best_score, info.max_score),
        "best_breakdown": best_breakdown,
        "play_time_s": play_time,
    }


# ------------------------------------------------------------------ DB layer


def progress_out(row: Progress) -> dict:
    return {
        "chapter_id": row.chapter_id,
        "completed_locations": list(row.completed_locations or []),
        "fragments": list(row.fragments or []),
        "answers": {k: dict(v) for k, v in (row.answers or {}).items()},
        "timeline_order": list(row.timeline_order) if row.timeline_order is not None else None,
        "completed": bool(row.completed),
        "best_score": row.best_score or 0,
        "stars": row.stars or 0,
        "best_breakdown": dict(row.best_breakdown) if row.best_breakdown else None,
        "play_time_s": row.play_time_s or 0,
        "updated_at": iso_z(row.updated_at),
    }


def _record_of(row: Progress | None) -> dict | None:
    if row is None:
        return None
    rec = progress_out(row)
    rec.pop("updated_at")
    return rec


def merge_chapter(db: Session, user_id: int, info: ChapterInfo, payload: dict, commit: bool = True) -> Progress:
    row = db.scalar(select(Progress).where(Progress.user_id == user_id, Progress.chapter_id == info.id))
    merged = merge_record(_record_of(row), payload, info)
    if row is None:
        row = Progress(user_id=user_id, chapter_id=info.id)
        db.add(row)
    # Always assign new objects (N12).
    row.completed_locations = merged["completed_locations"]
    row.fragments = merged["fragments"]
    row.answers = merged["answers"]
    row.timeline_order = merged["timeline_order"]
    row.completed = merged["completed"]
    row.best_score = merged["best_score"]
    row.stars = merged["stars"]
    row.best_breakdown = merged["best_breakdown"]
    row.play_time_s = merged["play_time_s"]
    row.updated_at = utcnow()
    if commit:
        db.commit()
    return row


def _known_question_ids(db: Session, ids) -> set:
    ids = list(set(ids))
    if not ids:
        return set()
    return set(db.scalars(select(Question.id).where(Question.id.in_(ids))))


def review_out(db: Session, user: User) -> dict:
    items = db.scalars(select(ReviewItem).where(ReviewItem.user_id == user.id).order_by(ReviewItem.id))
    return {
        "session": user.review_session or 0,
        "items": [
            {
                "question_id": it.question_id,
                "box": it.box,
                "last_seen_session": it.last_seen_session,
                "wrong_count": it.wrong_count,
            }
            for it in items
        ],
    }


def replace_review(db: Session, user: User, state: dict) -> dict:
    """Replace semantics (last writer wins); unknown question ids dropped; duplicate ids: last one wins."""
    by_id: dict[str, dict] = {}
    for item in state["items"]:
        by_id.pop(item["question_id"], None)
        by_id[item["question_id"]] = item
    known = _known_question_ids(db, by_id)
    dropped = [q for q in by_id if q not in known]
    if dropped:
        log.info("progress.unknown_ids review count=%d", len(dropped))
    db.execute(delete(ReviewItem).where(ReviewItem.user_id == user.id))
    for qid, item in by_id.items():
        if qid in known:
            db.add(
                ReviewItem(
                    user_id=user.id,
                    question_id=qid,
                    box=item["box"],
                    last_seen_session=item["last_seen_session"],
                    wrong_count=item["wrong_count"],
                )
            )
    user.review_session = state["session"]
    db.commit()
    return review_out(db, user)


def merge_review(db: Session, user: User, state: dict) -> None:
    """Guest import: per question_id box=min, wrong_count=max, last_seen_session=max; session=max."""
    incoming: dict[str, dict] = {}
    for item in state["items"]:
        incoming[item["question_id"]] = item
    known = _known_question_ids(db, incoming)
    dropped = [q for q in incoming if q not in known]
    if dropped:
        log.info("progress.unknown_ids review count=%d", len(dropped))
    existing = {
        it.question_id: it for it in db.scalars(select(ReviewItem).where(ReviewItem.user_id == user.id))
    }
    for qid, item in incoming.items():
        if qid not in known:
            continue
        row = existing.get(qid)
        if row is None:
            db.add(
                ReviewItem(
                    user_id=user.id,
                    question_id=qid,
                    box=item["box"],
                    last_seen_session=item["last_seen_session"],
                    wrong_count=item["wrong_count"],
                )
            )
        else:
            row.box = min(row.box, item["box"])
            row.wrong_count = max(row.wrong_count, item["wrong_count"])
            row.last_seen_session = max(row.last_seen_session, item["last_seen_session"])
    user.review_session = max(user.review_session or 0, state["session"])


def progress_state(db: Session, user: User) -> dict:
    rows = list(db.scalars(select(Progress).where(Progress.user_id == user.id).order_by(Progress.chapter_id)))
    chapters = {row.chapter_id: progress_out(row) for row in rows}
    return {
        "chapters": chapters,
        "review": review_out(db, user),
        "totals": {
            "score": sum(c["best_score"] for c in chapters.values()),
            "stars": sum(c["stars"] for c in chapters.values()),
            "chapters_completed": sum(1 for c in chapters.values() if c["completed"]),
        },
    }
