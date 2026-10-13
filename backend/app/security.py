"""Passwords (argon2id), session JWT cookie, CSRF rotation and the auth dependencies (§B5.3)."""

from __future__ import annotations

import logging
import secrets
import time
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User

log = logging.getLogger("app.security")

SESSION_COOKIE = "bando_session"
CSRF_COOKIE = "bando_csrf"
JWT_ALG = "HS256"

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """Fixed hash verified for unknown users so both login paths cost the same."""
    return _hasher.hash("dummy-password-for-timing-0")


# ------------------------------------------------------------------ JWT


def create_token(user: User, settings, now: int | None = None) -> str:
    iat = int(time.time()) if now is None else now
    claims = {"sub": str(user.id), "tv": user.token_version, "iat": iat, "exp": iat + settings.session_max_age}
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=JWT_ALG)


def decode_token(token: str, settings) -> dict | None:
    try:
        claims = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[JWT_ALG], options={"require": ["sub", "exp", "iat"]}
        )
    except jwt.PyJWTError as exc:
        log.debug("jwt rejected: %s", exc)
        return None
    if not isinstance(claims.get("tv"), int):
        return None
    return claims


# ------------------------------------------------------------------ cookies


def set_session_cookie(response: Response, token: str, settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_max_age,
        path="/",
        secure=bool(settings.COOKIE_SECURE),
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", secure=bool(settings.COOKIE_SECURE), httponly=True, samesite="lax"
    )


def rotate_csrf(response: Response, settings) -> str:
    """Issue a fresh bando_csrf value (login, register, logout). The CSRF middleware then adds no second one."""
    value = secrets.token_urlsafe(32)
    response.set_cookie(
        CSRF_COOKIE,
        value,
        max_age=settings.session_max_age,
        path="/",
        secure=bool(settings.COOKIE_SECURE),
        httponly=False,
        samesite="lax",
    )
    return value


# ------------------------------------------------------------------ dependencies


def _resolve_user(request: Request, db: Session) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    settings = request.app.state.settings
    claims = decode_token(token, settings)
    user = None
    if claims is not None:
        try:
            user = db.get(User, int(claims["sub"]))
        except (TypeError, ValueError):
            user = None
        if user is not None and (not user.is_active or user.token_version != claims["tv"]):
            log.debug("session rejected for user %s", user.id)
            user = None
    if user is None:
        request.state.invalid_session = True
        return None
    request.state.user_id = user.id
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    return _resolve_user(request, db)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _resolve_user(request, db)
    if user is None:
        raise AppError(401, "not_authenticated", "Bạn cần đăng nhập.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Bạn không có quyền truy cập.")
    return user
