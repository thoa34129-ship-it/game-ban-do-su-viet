"""Auth input/output models (§B7, §B6.0)."""

from __future__ import annotations

import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, EmailStr, StringConstraints

from app.schemas.common import StrictModel

PASSWORD_MESSAGE = "Mật khẩu cần 8–128 ký tự, gồm chữ và số"


def _password_policy(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError(PASSWORD_MESSAGE)
    return value


def _nfc_strip(value):
    return unicodedata.normalize("NFC", value).strip() if isinstance(value, str) else value


def _no_control_chars(value: str) -> str:
    if any(unicodedata.category(c)[0] == "C" for c in value):
        raise ValueError("Tên hiển thị không được chứa ký tự điều khiển")
    return value


def _lower(value: str) -> str:
    return value.strip().lower()


# Field-level constraints override the model-level str_strip_whitespace: passwords are never altered (N6).
Password = Annotated[
    str, StringConstraints(strip_whitespace=False, min_length=8, max_length=128), AfterValidator(_password_policy)
]
LoginPassword = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.]+$"),
    AfterValidator(_lower),
]
DisplayName = Annotated[
    str,
    BeforeValidator(_nfc_strip),
    StringConstraints(min_length=1, max_length=50),
    AfterValidator(_no_control_chars),
]
def _email_post(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254:
        raise ValueError("Email không hợp lệ")
    return value


Email = Annotated[EmailStr, AfterValidator(_email_post)]


class RegisterIn(StrictModel):
    email: Email
    username: Username
    display_name: DisplayName
    password: Password


class LoginIn(StrictModel):
    login: Annotated[str, StringConstraints(min_length=1, max_length=254)]
    password: LoginPassword


class MeOut(BaseModel):
    id: int
    username: str
    display_name: str
    role: Literal["player", "admin"]


class UserOut(BaseModel):
    id: int
    email: str
    username: str
    display_name: str
    role: Literal["player", "admin"]
    is_active: bool
    created_at: str
    last_login_at: str | None
