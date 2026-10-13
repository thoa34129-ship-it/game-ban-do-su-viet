"""Startup seed (§B10): SEED_ON_STARTUP = never | if_empty | upsert, plus the bootstrap admin."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import EXAMPLE_ADMIN_PASSWORD
from app.content.bundle import build_bundle
from app.content.validation import validate_content, validate_files
from app.models import Chapter, User
from app.security import hash_password
from app.services.content import Content, get_meta
from app.services.content_admin import apply_data_dir

log = logging.getLogger("app.seed")


class SeedError(RuntimeError):
    """/data is missing or invalid (fatal at startup)."""

    def __init__(self, issues: list) -> None:
        self.issues = issues
        lines = "\n".join(f"  {i.level.upper()} {i.path}: {i.message}" for i in issues)
        super().__init__(f"/data không hợp lệ ({len(issues)} lỗi):\n{lines}")


def load_data_dir(data_dir, map_geo: dict) -> Content:
    """Schema first, then the semantic rules (mode='cli'); any error -> SeedError."""
    files = validate_files(data_dir)
    errors = [i for i in files.issues if i.level == "error"]
    if not errors:
        errors = [
            i
            for i in validate_content(files.sources, files.characters, files.chapters, map_geo, mode="cli")
            if i.level == "error"
        ]
    if errors:
        raise SeedError(errors)
    return Content(sources=files.sources, characters=files.characters, chapters=files.chapters)


def run(session: Session, mode: str, data_dir, map_geo: dict) -> dict | None:
    """Apply /data according to `mode`. Returns the counts when content was written, else None."""
    if mode == "never":
        return None
    empty = session.scalar(select(func.count()).select_from(Chapter)) == 0
    if mode == "if_empty":
        if not empty:
            return None
        data = load_data_dir(data_dir, map_geo)
    elif mode == "upsert":
        data = load_data_dir(data_dir, map_geo)
        data_hash = build_bundle(data.chapters, data.sources, data.characters)["content_version"]
        if not empty and get_meta(session, "data_hash") == data_hash:
            log.info("seed: /data unchanged (data_hash %s)", data_hash)
            return None
    else:
        raise ValueError(f"unknown SEED_ON_STARTUP {mode!r}")
    counts = apply_data_dir(session, data)
    log.info("seed: applied /data (%s) created=%s updated=%s deleted=%s", mode, counts["created"],
             counts["updated"], counts["deleted"])
    return counts


def bootstrap_admin(session: Session, settings) -> User | None:
    """Create ADMIN_EMAIL/ADMIN_PASSWORD as admin if no user has that email."""
    email = (settings.ADMIN_EMAIL or "").strip().lower()
    password = settings.ADMIN_PASSWORD
    if not email or not password:
        return None
    if session.scalar(select(User).where(User.email == email)) is not None:
        return None
    username = (settings.ADMIN_USERNAME or "admin").strip().lower()
    if session.scalar(select(User).where(User.username == username)) is not None:
        log.warning("bootstrap admin skipped: username %s already exists", username)
        return None
    if password == EXAMPLE_ADMIN_PASSWORD:
        log.warning("ADMIN_PASSWORD đang dùng giá trị mẫu trong .env.example – hãy đổi ngay")
    user = User(
        email=email,
        username=username,
        display_name=(settings.ADMIN_DISPLAY_NAME or "Quản trị viên").strip()[:50] or "Quản trị viên",
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
    )
    session.add(user)
    session.commit()
    log.info("bootstrap admin created: %s", email)
    return user
