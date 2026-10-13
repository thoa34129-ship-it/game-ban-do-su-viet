"""Auth (§B6.2, §B7, AC 4, 5, 9)."""

from __future__ import annotations

import time

import jwt

from app.models import User
from conftest import ADMIN_EMAIL, PASSWORD, SECRET, login, logout, register


def _set_cookie(client, value):
    client.cookies.delete("bando_session")
    client.cookies.set("bando_session", value)


def _user(client, username):
    from sqlalchemy import select

    with client.app.state.db.SessionLocal() as s:
        return s.scalar(select(User).where(User.username == username))


def test_register_sets_cookie_and_me(client):
    resp = register(client, "Minh.Anh", display_name="  Minh Anh  ")
    assert resp.status_code == 201
    user = resp.json()["user"]
    assert user["username"] == "minh.anh" and user["display_name"] == "Minh Anh" and user["role"] == "player"
    assert "bando_session" in client.cookies
    me = client.get("/api/auth/me").json()
    assert me["user"]["id"] == user["id"]


def test_duplicate_email_and_username_409(client):
    assert register(client, "dup1", email="dup@example.com").status_code == 201
    logout(client)
    resp = register(client, "dup2", email="DUP@example.com")
    assert resp.status_code == 409
    assert resp.json()["error"] == {"code": "email_taken", "message": "Email đã được sử dụng", "details": None}
    resp = register(client, "DUP1", email="other@example.com")
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "username_taken"


def test_weak_password_and_bad_fields_422(client):
    resp = register(client, "weak", password="abc123")
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "validation_error"
    assert {"loc": ["body", "password"], "msg": "Mật khẩu cần 8–128 ký tự, gồm chữ và số"} in err["details"]
    assert register(client, "nodigit", password="abcdefghij").status_code == 422
    bad = register(client, "x", email="not-an-email")
    msgs = {tuple(d["loc"]): d["msg"] for d in bad.json()["error"]["details"]}
    assert msgs[("body", "email")] == "Email không hợp lệ"
    assert ("body", "username") in msgs
    ctrl = register(client, "ctrlchar", display_name="Tên\u0007lạ")
    assert ctrl.status_code == 422
    extra = client.post(
        "/api/auth/register",
        json={"email": "e@example.com", "username": "extra", "display_name": "E", "password": PASSWORD, "x": 1},
    )
    assert extra.status_code == 422


def test_display_name_nfc(client):
    decomposed = "Nguye\u0302\u0303n"  # "Nguyễn" in NFD
    resp = register(client, "nfcuser", display_name=decomposed)
    assert resp.status_code == 201
    assert resp.json()["user"]["display_name"] == "Nguyễn"


def test_login_by_email_and_username(client):
    register(client, "loginuser")
    logout(client)
    assert login(client, "loginuser@example.com").status_code == 200
    logout(client)
    resp = login(client, "LoginUser")
    assert resp.status_code == 200 and resp.json()["user"]["username"] == "loginuser"
    with client.app.state.db.SessionLocal() as s:
        assert s.get(User, resp.json()["user"]["id"]).last_login_at is not None


def test_wrong_password_and_unknown_user_same_401(client):
    register(client, "wrongpw")
    logout(client)
    a = login(client, "wrongpw", "sai-mat-khau-1")
    b = login(client, "khongcoai", "sai-mat-khau-1")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert a.json()["error"]["message"] == "Sai tài khoản hoặc mật khẩu"
    # a short login password is 401, not 422
    assert login(client, "wrongpw", "x").status_code == 401


def test_password_whitespace_preserved(client):
    assert register(client, "spaces", password="  abc12345  ").status_code == 201
    logout(client)
    assert login(client, "spaces", "abc12345").status_code == 401
    assert login(client, "spaces", "  abc12345  ").status_code == 200


def test_disabled_account_403_only_with_correct_password(client):
    register(client, "disabled")
    logout(client)
    with client.app.state.db.SessionLocal() as s:
        u = s.get(User, _user(client, "disabled").id)
        u.is_active = False
        s.commit()
    assert login(client, "disabled", "sai-mat-khau-9").status_code == 401
    resp = login(client, "disabled")
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "account_disabled"


def test_me_anonymous_and_logout(client):
    assert client.get("/api/auth/me").json() == {"user": None}
    register(client, "outuser")
    resp = logout(client)
    assert resp.status_code == 204
    assert "bando_session" not in client.cookies
    assert client.get("/api/auth/me").json() == {"user": None}
    assert client.get("/api/progress").status_code == 401


def test_tampered_and_expired_jwt_are_anonymous(client):
    uid = register(client, "jwtuser").json()["user"]["id"]
    token = client.cookies["bando_session"]
    _set_cookie(client, token[:-2] + ("AA" if not token.endswith("AA") else "BB"))
    resp = client.get("/api/auth/me")
    assert resp.json() == {"user": None}
    assert "bando_session=" in resp.headers.get("set-cookie", "")  # invalid cookie cleared
    now = int(time.time())
    expired = jwt.encode({"sub": str(uid), "tv": 0, "iat": now - 100, "exp": now - 10}, SECRET, algorithm="HS256")
    _set_cookie(client, expired)
    assert client.get("/api/auth/me").json() == {"user": None}
    assert client.get("/api/progress").status_code == 401
    forged = jwt.encode({"sub": str(uid), "tv": 0, "iat": now, "exp": now + 100}, "wrong-secret" * 4, algorithm="HS256")
    _set_cookie(client, forged)
    assert client.get("/api/auth/me").json() == {"user": None}


def test_token_version_bump_invalidates_session(client):
    register(client, "tvuser")
    assert client.get("/api/auth/me").json()["user"] is not None
    with client.app.state.db.SessionLocal() as s:
        u = s.get(User, _user(client, "tvuser").id)
        u.token_version += 1
        s.commit()
    assert client.get("/api/auth/me").json() == {"user": None}
    assert client.get("/api/progress").status_code == 401


def test_bootstrap_admin_exists(client):
    resp = login(client, ADMIN_EMAIL, "Admin12345")
    assert resp.status_code == 200 and resp.json()["user"]["role"] == "admin"
