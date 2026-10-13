"""Admin user management (§B6.7, AC 9, AC 10)."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.errors import AppError
from app.models import User
from app.services.users import update_user
from conftest import ApiClient, login, login_admin, register


@pytest.fixture
def admin(client):
    login_admin(client)
    return client


def _player(admin, name, **kw):
    c = ApiClient(admin.app)
    assert register(c, name, **kw).status_code == 201
    return c


def _id(admin, username):
    with admin.app.state.db.SessionLocal() as s:
        return s.scalar(select(User.id).where(User.username == username))


def test_list_search_paginate(admin):
    for i in range(5):
        _player(admin, f"hocsinh{i}", display_name=f"Học sinh {i}")
    _player(admin, "khac_ten", display_name="Tên 100%")
    data = admin.get("/api/admin/users", params={"page_size": 2}).json()
    assert data["total"] == 7 and data["page"] == 1 and data["page_size"] == 2 and len(data["items"]) == 2
    assert [u["id"] for u in data["items"]] == sorted(u["id"] for u in data["items"])
    page4 = admin.get("/api/admin/users", params={"page_size": 2, "page": 4}).json()
    assert len(page4["items"]) == 1
    found = admin.get("/api/admin/users", params={"q": "HỌC SINH"}).json()
    assert found["total"] == 5
    assert admin.get("/api/admin/users", params={"q": "hocsinh3@"}).json()["total"] == 1
    # LIKE wildcards are escaped: "%" and "_" match literally
    assert admin.get("/api/admin/users", params={"q": "100%"}).json()["total"] == 1
    assert admin.get("/api/admin/users", params={"q": "%"}).json()["total"] == 1
    assert admin.get("/api/admin/users", params={"q": "c_t"}).json()["total"] == 1
    assert admin.get("/api/admin/users", params={"role": "admin"}).json()["total"] == 1
    assert admin.get("/api/admin/users", params={"is_active": "false"}).json()["total"] == 0
    assert admin.get("/api/admin/users", params={"q": "x" * 101}).status_code == 422
    assert admin.get("/api/admin/users", params={"page_size": 101}).status_code == 422
    item = found["items"][0]
    assert set(item) == {"id", "email", "username", "display_name", "role", "is_active", "created_at", "last_login_at"}


def test_cannot_modify_self(admin):
    me = admin.get("/api/auth/me").json()["user"]["id"]
    for body in ({"role": "player"}, {"is_active": False}):
        resp = admin.patch(f"/api/admin/users/{me}", json=body)
        assert resp.status_code == 409 and resp.json()["error"]["code"] == "cannot_modify_self"


def test_last_admin_invariant(admin):
    admin_id = admin.get("/api/auth/me").json()["user"]["id"]
    with admin.app.state.db.SessionLocal() as s:
        for kwargs in ({"role": "player"}, {"is_active": False}):
            with pytest.raises(AppError) as exc:
                update_user(s, None, admin_id, **kwargs)
            assert exc.value.code == "last_admin" and exc.value.status == 409
    # with a second active admin the first may be demoted (by the second)
    v = _player(admin, "second_admin")
    vid = _id(admin, "second_admin")
    assert admin.patch(f"/api/admin/users/{vid}", json={"role": "admin"}).status_code == 200
    resp = v.patch(f"/api/admin/users/{admin_id}", json={"role": "player"})
    assert resp.status_code == 200 and resp.json()["role"] == "player"
    with admin.app.state.db.SessionLocal() as s:
        with pytest.raises(AppError) as exc:
            update_user(s, None, vid, is_active=False)
        assert exc.value.code == "last_admin"


def test_disable_user_effective_immediately(admin):
    u = _player(admin, "bi_khoa")
    assert u.get("/api/progress").status_code == 200
    uid = _id(admin, "bi_khoa")
    resp = admin.patch(f"/api/admin/users/{uid}", json={"is_active": False})
    assert resp.status_code == 200 and resp.json()["is_active"] is False
    assert u.get("/api/progress").status_code == 401
    assert u.get("/api/auth/me").json() == {"user": None}
    fresh = ApiClient(admin.app)
    assert login(fresh, "bi_khoa").status_code == 403
    # re-enabling does not resurrect the old session (token_version was bumped)
    admin.patch(f"/api/admin/users/{uid}", json={"is_active": True})
    assert u.get("/api/progress").status_code == 401
    assert login(fresh, "bi_khoa").status_code == 200


def test_promote_takes_effect_without_relogin(admin):
    v = _player(admin, "len_chuc")
    assert v.get("/api/admin/users").status_code == 403
    vid = _id(admin, "len_chuc")
    assert admin.patch(f"/api/admin/users/{vid}", json={"role": "admin"}).status_code == 200
    assert v.get("/api/admin/users").status_code == 200
    assert admin.patch(f"/api/admin/users/{vid}", json={"role": "player"}).status_code == 200
    assert v.get("/api/admin/users").status_code == 403


def test_patch_validation(admin):
    uid = _id(admin, "admin")
    other = _player(admin, "validate_me")
    oid = _id(admin, "validate_me")
    assert admin.patch(f"/api/admin/users/{oid}", json={}).status_code == 422
    assert admin.patch(f"/api/admin/users/{oid}", json={"role": "boss"}).status_code == 422
    assert admin.patch("/api/admin/users/99999", json={"role": "player"}).status_code == 404
    assert other is not None and uid is not None
