"""Users: register, login (§B6.2 order of checks), admin updates with the self/last-admin invariants."""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import iso_z, utcnow
from app.errors import AppError
from app.models import User
from app.ratelimit import rate_limited
from app.security import dummy_hash, hash_password, verify_password

log = logging.getLogger("app.users")

EMAIL_TAKEN = AppError(409, "email_taken", "Email đã được sử dụng")
USERNAME_TAKEN = AppError(409, "username_taken", "Tên đăng nhập đã được sử dụng")
INVALID_CREDENTIALS = ("invalid_credentials", "Sai tài khoản hoặc mật khẩu")


def me_out(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role}


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": iso_z(user.created_at),
        "last_login_at": iso_z(user.last_login_at),
    }


def _conflict(db: Session, email: str, username: str) -> AppError | None:
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        return EMAIL_TAKEN
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        return USERNAME_TAKEN
    return None


def register(db: Session, email: str, username: str, display_name: str, password: str) -> User:
    conflict = _conflict(db, email, username)
    if conflict is not None:
        log.info("auth.register_conflict code=%s", conflict.code)
        raise AppError(conflict.status, conflict.code, conflict.message)
    user = User(
        email=email,
        username=username,
        display_name=display_name,
        password_hash=hash_password(password),
        role="player",
        is_active=True,
        token_version=0,
        review_session=0,
        created_at=utcnow(),
        last_login_at=utcnow(),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # lost a race with a concurrent register
        conflict = _conflict(db, email, username) or EMAIL_TAKEN
        log.info("auth.register_conflict code=%s (race)", conflict.code)
        raise AppError(conflict.status, conflict.code, conflict.message) from None
    return user


def _login_hash(login: str) -> str:
    return hashlib.sha256(login.encode("utf-8")).hexdigest()[:12]


def authenticate(db: Session, login: str, password: str, request) -> User:
    """§B6.2 steps 2-5; step 1 (login:ip limit) runs in the router before this call."""
    settings = request.app.state.settings
    limiter = request.app.state.limiter
    key_login = login.strip().lower()
    column = User.email if "@" in key_login else User.username
    user = db.scalar(select(User).where(column == key_login))
    account_key = f"login_fail:user:{user.id}" if user is not None else f"login_fail:acct:{key_login}"

    if settings.RATE_LIMIT_ENABLED:
        limit, window = settings.rate("login_account")
        allowed, retry = limiter.check(account_key, limit, window)
        if not allowed:
            log.warning("auth.login_failed reason=account_limit login=%s", _login_hash(key_login))
            raise rate_limited(retry)

    ok = verify_password(user.password_hash if user is not None else dummy_hash(), password)
    if not ok or user is None:
        if settings.RATE_LIMIT_ENABLED:
            limiter.record(account_key)
        log.info("auth.login_failed reason=credentials login=%s", _login_hash(key_login))
        raise AppError(401, *INVALID_CREDENTIALS)
    if not user.is_active:
        log.info("auth.login_failed reason=disabled login=%s", _login_hash(key_login))
        raise AppError(403, "account_disabled", "Tài khoản đã bị khóa")
    user.last_login_at = utcnow()
    db.commit()
    return user


def count_active_admins(db: Session, exclude_id: int | None = None) -> int:
    q = select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))
    if exclude_id is not None:
        q = q.where(User.id != exclude_id)
    return db.scalar(q) or 0


def update_user(
    db: Session, actor_id: int | None, target_id: int, role: str | None = None, is_active: bool | None = None
) -> User:
    """Owner of 'at least one active admin' and 'no self-modification' (§B17). actor_id None = system/CLI."""
    target = db.get(User, target_id)
    if target is None:
        raise AppError(404, "not_found", "Không tìm thấy người dùng.")
    if actor_id is not None and target.id == actor_id:
        raise AppError(409, "cannot_modify_self", "Không thể tự thay đổi vai trò hoặc trạng thái của chính mình.")
    new_role = target.role if role is None else role
    new_active = target.is_active if is_active is None else is_active
    was_active_admin = target.role == "admin" and target.is_active
    stays_active_admin = new_role == "admin" and new_active
    if was_active_admin and not stays_active_admin and count_active_admins(db, exclude_id=target.id) == 0:
        raise AppError(409, "last_admin", "Phải còn ít nhất một quản trị viên đang hoạt động.")
    if target.is_active and not new_active:
        target.token_version = (target.token_version or 0) + 1
    target.role, target.is_active = new_role, new_active
    db.commit()
    return target


def set_password(db: Session, user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    user.token_version = (user.token_version or 0) + 1
    db.commit()
