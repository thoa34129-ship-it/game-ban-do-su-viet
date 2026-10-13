"""Auth API (§B6.2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.net import client_ip
from app.ratelimit import enforce
from app.schemas.auth import LoginIn, RegisterIn
from app.security import (
    clear_session_cookie,
    create_token,
    get_optional_user,
    rotate_csrf,
    set_session_cookie,
)
from app.services import users

router = APIRouter(prefix="/api/auth")


def _logged_in(request: Request, user: User, status: int) -> JSONResponse:
    settings = request.app.state.settings
    response = JSONResponse({"user": users.me_out(user)}, status_code=status)
    set_session_cookie(response, create_token(user, settings), settings)
    rotate_csrf(response, settings)
    return response


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "register", f"register:ip:{client_ip(request)}")
    user = users.register(db, body.email, body.username, body.display_name, body.password)
    return _logged_in(request, user, 201)


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    enforce(request, "login_ip", f"login:ip:{client_ip(request)}")
    user = users.authenticate(db, body.login, body.password, request)
    return _logged_in(request, user, 200)


@router.post("/logout", status_code=204)
def logout(request: Request):
    settings = request.app.state.settings
    response = Response(status_code=204)
    clear_session_cookie(response, settings)
    rotate_csrf(response, settings)
    return response


@router.get("/me")
def me(request: Request, user: User | None = Depends(get_optional_user)):
    response = JSONResponse({"user": users.me_out(user) if user else None})
    if user is None and getattr(request.state, "invalid_session", False):
        clear_session_cookie(response, request.app.state.settings)
    return response
