"""Progress API (§B6.4) – User level."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User
from app.schemas.progress import ChapterProgressIn, ImportGuestIn, ReviewStateIn
from app.security import get_current_user
from app.services import progress as svc
from app.services.content import chapter_infos

router = APIRouter(prefix="/api/progress")
log = logging.getLogger("app.progress")


def _check_run(payload: ChapterProgressIn) -> None:
    run = payload.run
    if run is not None and run.score != run.breakdown.questions + run.breakdown.timeline + run.breakdown.speed:
        log.info("progress.score_mismatch")
        raise AppError(422, "score_mismatch", "Tổng điểm không khớp với các thành phần.")


@router.get("")
def get_progress(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.progress_state(db, user)


@router.put("/chapters/{chapter_id}")
def put_chapter(
    chapter_id: str,
    body: ChapterProgressIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    info = chapter_infos(db, request.app.state.bundle_cache).get(chapter_id)
    if info is None:
        log.info("progress.unknown_chapter %s", chapter_id[:64])
        raise AppError(404, "not_found", "Không tìm thấy chương.")
    _check_run(body)
    row = svc.merge_chapter(db, user.id, info, body.model_dump())
    return svc.progress_out(row)


@router.put("/review")
def put_review(body: ReviewStateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.replace_review(db, user, body.model_dump())


@router.post("/import-guest")
def import_guest(
    body: ImportGuestIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    infos = chapter_infos(db, request.app.state.bundle_cache)
    for chapter_payload in body.chapters.values():
        _check_run(chapter_payload)
    for chapter_id, chapter_payload in body.chapters.items():
        info = infos.get(chapter_id)
        if info is None:
            log.info("progress.unknown_ids chapter=%s skipped", chapter_id)
            continue
        svc.merge_chapter(db, user.id, info, chapter_payload.model_dump(), commit=False)
    svc.merge_review(db, user, body.review.model_dump())
    db.commit()
    return svc.progress_state(db, user)
