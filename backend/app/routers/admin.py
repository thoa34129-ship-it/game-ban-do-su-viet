"""Admin API (§B6.7) – Admin only. Every content write goes through content_admin.apply_change."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.content.validation import schema_issues
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.schemas.admin import EventIn, ImportFile, QuestionIn, UserPatch
from app.security import require_admin
from app.services import analytics as analytics_svc
from app.services import users as users_svc
from app.services.content import Content, db_to_content_dicts, event_out, question_out
from app.services.content_admin import (
    apply_change,
    find_chapter,
    find_child,
    import_mutation,
    issues_payload,
)

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])
log = logging.getLogger("app.admin")


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ------------------------------------------------------------------ users


@router.get("/users")
def list_users(
    q: str | None = Query(None, max_length=100),
    role: str | None = Query(None, pattern="^(player|admin)$"),
    is_active: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(User)
    if q:
        pattern = f"%{_escape_like(q.strip().lower())}%"
        stmt = stmt.where(
            or_(
                func.lower(User.email).like(pattern, escape="\\"),
                func.lower(User.username).like(pattern, escape="\\"),
                func.lower(User.display_name).like(pattern, escape="\\"),
            )
        )
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(User.id).offset((page - 1) * page_size).limit(page_size))
    return {"items": [users_svc.user_out(u) for u in rows], "total": total, "page": page, "page_size": page_size}


@router.patch("/users/{user_id}")
def patch_user(user_id: int, body: UserPatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        target = users_svc.update_user(db, admin.id, user_id, role=body.role, is_active=body.is_active)
    except AppError as exc:
        if exc.status == 409:
            log.info("admin.patch_user_rejected admin=%s target=%s code=%s", admin.id, user_id, exc.code)
        raise
    log.info("admin.patch_user admin=%s target=%s role=%s is_active=%s", admin.id, user_id, body.role, body.is_active)
    return users_svc.user_out(target)


@router.get("/analytics/summary")
def analytics_summary(days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)):
    return analytics_svc.summary(db, days)


# ------------------------------------------------------------------ content helpers


def _all(content: Content, kind: str, chapter_id: str | None):
    for ch in content.chapters:
        if chapter_id is None or ch["id"] == chapter_id:
            for item in ch[kind]:
                yield ch, item


def _not_found(what: str) -> AppError:
    return AppError(404, "not_found", f"Không tìm thấy {what}.")


def _exists_anywhere(content: Content, kind: str, item_id: str) -> bool:
    return find_child(content, kind, item_id)[1] is not None


def _apply(request: Request, db: Session, mutate) -> Content:
    _, _, target = apply_change(db, request.app.state.map_geo, mutate)
    return target


def _get_event_out(content: Content, event_id: str) -> dict:
    ch, ev = find_child(content, "events", event_id)
    if ev is None:
        raise _not_found("sự kiện")
    return event_out(ev, ch["id"])


def _get_question_out(content: Content, question_id: str) -> dict:
    ch, q = find_child(content, "questions", question_id)
    if q is None:
        raise _not_found("câu hỏi")
    return question_out(q, ch["id"], with_position=True)


# ------------------------------------------------------------------ events


@router.get("/events")
def list_events(chapter_id: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    content = db_to_content_dicts(db)
    items = [event_out(ev, ch["id"]) for ch, ev in _all(content, "events", chapter_id)]
    return sorted(items, key=lambda e: (e["sort_key"], e["id"]))


@router.post("/events", status_code=201)
def create_event(body: EventIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    def mutate(content: Content) -> None:
        ch = find_chapter(content, body.chapter_id)
        if ch is None:
            raise _not_found("chương")
        if _exists_anywhere(content, "events", body.id):
            raise AppError(409, "id_exists", "Mã sự kiện đã tồn tại.")
        ch["events"].append(body.to_file_dict())

    target = _apply(request, db, mutate)
    log.info("admin.create_event admin=%s target=%s", admin.id, body.id)
    return JSONResponse(_get_event_out(target, body.id), status_code=201)


@router.get("/events/{event_id}")
def get_event(event_id: str, db: Session = Depends(get_db)):
    return _get_event_out(db_to_content_dicts(db), event_id)


@router.put("/events/{event_id}")
def update_event(
    event_id: str, body: EventIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    def mutate(content: Content) -> None:
        ch, ev = find_child(content, "events", event_id)
        if ev is None:
            raise _not_found("sự kiện")
        if body.id != event_id:
            raise AppError(422, "id_mismatch", "Mã trong dữ liệu phải trùng với mã trên đường dẫn.")
        if body.chapter_id != ch["id"]:
            raise AppError(422, "chapter_change_forbidden", "Không được chuyển sự kiện sang chương khác.")
        idx = ch["events"].index(ev)
        ch["events"][idx] = body.to_file_dict()

    target = _apply(request, db, mutate)
    log.info("admin.update_event admin=%s target=%s", admin.id, event_id)
    return _get_event_out(target, event_id)


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    def mutate(content: Content) -> None:
        ch, ev = find_child(content, "events", event_id)
        if ev is None:
            raise _not_found("sự kiện")
        refs = sorted(q["id"] for _, q in _all(content, "questions", None) if q["event_id"] == event_id)
        if refs:
            log.info("admin.delete_event_in_use admin=%s target=%s", admin.id, event_id)
            raise AppError(
                409, "event_in_use", "Sự kiện đang được câu hỏi tham chiếu.", {"question_ids": refs}
            )
        ch["events"].remove(ev)

    _apply(request, db, mutate)
    log.info("admin.delete_event admin=%s target=%s", admin.id, event_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ questions


@router.get("/questions")
def list_questions(chapter_id: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    content = db_to_content_dicts(db)
    return [question_out(q, ch["id"], with_position=True) for ch, q in _all(content, "questions", chapter_id)]


@router.post("/questions", status_code=201)
def create_question(
    body: QuestionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    def mutate(content: Content) -> None:
        ch = find_chapter(content, body.chapter_id)
        if ch is None:
            raise _not_found("chương")
        if _exists_anywhere(content, "questions", body.id):
            raise AppError(409, "id_exists", "Mã câu hỏi đã tồn tại.")
        ch["questions"].append(body.to_file_dict())

    target = _apply(request, db, mutate)
    log.info("admin.create_question admin=%s target=%s", admin.id, body.id)
    return JSONResponse(_get_question_out(target, body.id), status_code=201)


@router.get("/questions/{question_id}")
def get_question(question_id: str, db: Session = Depends(get_db)):
    return _get_question_out(db_to_content_dicts(db), question_id)


@router.put("/questions/{question_id}")
def update_question(
    question_id: str,
    body: QuestionIn,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    def mutate(content: Content) -> None:
        ch, q = find_child(content, "questions", question_id)
        if q is None:
            raise _not_found("câu hỏi")
        if body.id != question_id:
            raise AppError(422, "id_mismatch", "Mã trong dữ liệu phải trùng với mã trên đường dẫn.")
        if body.chapter_id != ch["id"]:
            raise AppError(422, "chapter_change_forbidden", "Không được chuyển câu hỏi sang chương khác.")
        idx = ch["questions"].index(q)
        ch["questions"][idx] = body.to_file_dict()

    target = _apply(request, db, mutate)
    log.info("admin.update_question admin=%s target=%s", admin.id, question_id)
    return _get_question_out(target, question_id)


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(
    question_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    def mutate(content: Content) -> None:
        ch, q = find_child(content, "questions", question_id)
        if q is None:
            raise _not_found("câu hỏi")
        ch["questions"].remove(q)

    _apply(request, db, mutate)
    log.info("admin.delete_question admin=%s target=%s", admin.id, question_id)
    return Response(status_code=204)


# ------------------------------------------------------------------ import


@router.post("/import")
def import_chapter(
    body: ImportFile,
    request: Request,
    dry_run: bool = Query(False),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    structural = schema_issues(body.model_dump(), "importFile", "import")
    if structural:
        log.info("admin.import_rejected admin=%s structural=%d", admin.id, len(structural))
        raise AppError(
            422,
            "validation_error",
            "Tệp nhập không đúng cấu trúc.",
            [{"loc": [i.path], "msg": i.message} for i in structural],
        )
    chapter = body.chapter
    counts, warnings, _ = apply_change(
        db,
        request.app.state.map_geo,
        import_mutation(chapter, body.sources, body.characters),
        dry_run=dry_run,
    )
    log.info("admin.import admin=%s target=%s dry_run=%s", admin.id, chapter["id"], dry_run)
    child_kinds = ("locations", "events", "questions")
    return {
        "dry_run": dry_run,
        "chapter_id": chapter["id"],
        "created": dict(counts["created"]),
        "updated": dict(counts["updated"]),
        "deleted": {k: counts["deleted"][k] for k in child_kinds},
        # Warnings of the imported chapter only (the rest of the content is unchanged).
        "issues": issues_payload([w for w in warnings if (w.path + "/").startswith(f"chapters/{chapter['id']}/")]),
    }
