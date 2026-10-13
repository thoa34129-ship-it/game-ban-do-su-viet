"""Public read-only content API (§B6.3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.schemas.content import SUMMARY_KEYS

router = APIRouter(prefix="/api/content")


def _bundle(request: Request, db: Session) -> dict:
    return request.app.state.bundle_cache.get(db)


def _etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    if header.strip() == "*":
        return True
    return any(part.strip().removeprefix("W/") == etag for part in header.split(","))


@router.get("/bundle")
def bundle(request: Request, db: Session = Depends(get_db)):
    body, version = request.app.state.bundle_cache.get_body(db)
    etag = f'"{version}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if _etag_matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/chapters")
def chapters(request: Request, db: Session = Depends(get_db)):
    return [{k: ch[k] for k in SUMMARY_KEYS} for ch in _bundle(request, db)["chapters"]]


@router.get("/chapters/{chapter_id}")
def chapter(chapter_id: str, request: Request, db: Session = Depends(get_db)):
    for ch in _bundle(request, db)["chapters"]:
        if ch["id"] == chapter_id:
            return ch
    raise AppError(404, "not_found", "Không tìm thấy chương.")


def _chapters_filtered(request: Request, db: Session, chapter_id: str | None) -> list:
    return [ch for ch in _bundle(request, db)["chapters"] if chapter_id is None or ch["id"] == chapter_id]


@router.get("/events")
def events(request: Request, chapter_id: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    items = [ev for ch in _chapters_filtered(request, db, chapter_id) for ev in ch["events"]]
    return sorted(items, key=lambda e: (e["sort_key"], e["id"]))


@router.get("/questions")
def questions(request: Request, chapter_id: str | None = Query(None, max_length=64), db: Session = Depends(get_db)):
    return [q for ch in _chapters_filtered(request, db, chapter_id) for q in ch["questions"]]


@router.get("/sources")
def sources(request: Request, db: Session = Depends(get_db)):
    return _bundle(request, db)["sources"]


@router.get("/characters")
def characters(request: Request, db: Session = Depends(get_db)):
    return _bundle(request, db)["characters"]
