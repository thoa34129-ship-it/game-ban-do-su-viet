"""CSRF double submit (§B5.3, AC 7)."""

from __future__ import annotations

import pytest

from conftest import PASSWORD

MUTATIONS = [
    ("POST", "/api/auth/login", {"login": "x", "password": "y"}),
    ("POST", "/api/auth/register", {"email": "a@example.com", "username": "abc", "display_name": "A", "password": PASSWORD}),
    ("POST", "/api/auth/logout", None),
    ("POST", "/api/analytics/events", {"session_id": "00000000-0000-4000-8000-000000000000", "events": []}),
    ("PUT", "/api/progress/review", {"session": 0, "items": []}),
    ("PATCH", "/api/admin/users/1", {"role": "player"}),
    ("DELETE", "/api/admin/events/ev_938_dong_coc", None),
]


def test_cookie_issued_on_first_get(client):
    client.auto_csrf = False
    resp = client.get("/api/health")
    cookie = resp.headers.get("set-cookie", "")
    assert cookie.startswith("bando_csrf=")
    assert "SameSite=Lax" in cookie and "Path=/" in cookie and "HttpOnly" not in cookie
    assert "bando_csrf" in client.cookies
    # no second cookie once the browser has one
    assert "bando_csrf" not in client.get("/api/health").headers.get("set-cookie", "")


@pytest.mark.parametrize("method, path, body", MUTATIONS)
def test_missing_header_403(client, method, path, body):
    client.auto_csrf = False
    client.get("/api/auth/me")
    resp = client.request(method, path, json=body)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "csrf_failed"
    assert resp.json()["error"]["message"] == "Phiên làm việc không hợp lệ, vui lòng tải lại trang."


def test_mismatched_header_and_no_cookie_403(client):
    client.auto_csrf = False
    client.get("/api/auth/me")
    resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": "khac"})
    assert resp.status_code == 403
    client.cookies.clear()
    resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": "abc"})
    assert resp.status_code == 403


def test_correct_header_passes(client):
    client.auto_csrf = False
    token = client.csrf()
    resp = client.post("/api/auth/logout", headers={"X-CSRF-Token": token})
    assert resp.status_code == 204


def test_get_needs_no_token(client):
    client.auto_csrf = False
    assert client.get("/api/content/chapters").status_code == 200
