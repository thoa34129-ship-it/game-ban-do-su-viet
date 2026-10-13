"""Middlewares (§B5.4, §B6.0, M4): body limit, CSP placement, cache policy, CSRF rotation, cookies."""

from __future__ import annotations

import json

import jwt

from conftest import DATA_DIR, SECRET, login, login_admin, logout, register


def _set_cookies(resp) -> list[str]:
    return resp.headers.get_list("set-cookie")


def _cookie_attr(header: str, name: str) -> str | None:
    for part in header.split(";"):
        key, _, value = part.strip().partition("=")
        if key.lower() == name.lower():
            return value
    return None


def test_413_on_content_length(client):
    register(client, "big")
    body = json.dumps({"session": 0, "items": [], "pad": "x" * (65 * 1024)})
    resp = client.put("/api/progress/review", content=body, headers={"Content-Type": "application/json"})
    assert resp.status_code == 413
    assert resp.json() == {"error": {"code": "payload_too_large", "message": "Dữ liệu gửi lên quá lớn.", "details": None}}


def test_413_on_chunked_body_without_content_length(client):
    register(client, "chunky")

    def gen():
        yield b'{"session": 0, "items": [], "pad": "'
        for _ in range(70):
            yield b"x" * 1024
        yield b'"}'

    resp = client.put("/api/progress/review", content=gen(), headers={"Content-Type": "application/json"})
    assert "content-length" not in resp.request.headers  # exercises the streaming counter, not the pre-check
    assert resp.status_code == 413  # not 400 "error parsing the body"
    assert resp.json()["error"]["code"] == "payload_too_large"


def test_import_accepts_900_kb(client):
    login_admin(client)
    doc = json.loads((DATA_DIR / "chapters" / "ch1_bach_dang_938.json").read_text(encoding="utf-8"))
    body = {"schema_version": 1, "chapter": doc["chapter"], "sources": [], "characters": []}
    raw = json.dumps(body, ensure_ascii=False)
    raw = raw[:-1] + " " * (900 * 1024 - len(raw.encode("utf-8"))) + "}"
    assert 890 * 1024 < len(raw.encode("utf-8")) <= 1024 * 1024
    resp = client.post(
        "/api/admin/import?dry_run=true", content=raw.encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["dry_run"] is True


def test_security_headers_everywhere(client):
    for path in ("/api/health", "/static/css/app.css", "/khong-ton-tai"):
        resp = client.get(path)
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["referrer-policy"] == "same-origin"
        assert resp.headers["x-frame-options"] == "SAMEORIGIN"
        assert "strict-transport-security" not in resp.headers


def test_csp_only_on_rendered_pages(make_client, tmp_path):
    build = tmp_path / "web"
    build.mkdir()
    (build / "index.html").write_text("<!doctype html><title>game</title>", encoding="utf-8")
    client = make_client(GAME_BUILD_DIR=build)
    login_page = client.get("/login")
    assert "default-src 'self'" in login_page.headers["content-security-policy"]
    not_found = client.get("/khong-ton-tai")
    assert not_found.status_code == 404
    assert "text/html" in not_found.headers["content-type"]
    assert 'lang="vi"' in not_found.text
    assert "frame-ancestors 'self'" in not_found.headers["content-security-policy"]
    assert "content-security-policy" not in client.get("/static/css/app.css").headers
    game = client.get("/play/app/index.html")
    assert game.status_code == 200
    assert "content-security-policy" not in game.headers
    api_404 = client.get("/api/khong-ton-tai")
    assert api_404.json()["error"]["code"] == "not_found"
    assert "content-security-policy" not in api_404.headers


def test_cache_control_static(make_client, tmp_path):
    build = tmp_path / "web"
    build.mkdir()
    (build / "index.html").write_text("<!doctype html><title>game</title>", encoding="utf-8")
    client = make_client(GAME_BUILD_DIR=build)
    for path in ("/play/app/index.html", "/static/css/app.css"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "no-cache"
        etag = resp.headers["etag"]
        again = client.get(path, headers={"If-None-Match": etag})
        assert again.status_code == 304
        assert again.headers["cache-control"] == "no-cache"
    # the API bundle keeps its own Cache-Control (never overridden, never duplicated)
    assert client.get("/api/content/bundle").headers.get_list("cache-control") == ["no-cache"]
    assert "cache-control" not in client.get("/api/health").headers


def test_game_build_missing_is_404_not_500(make_client, tmp_path):
    client = make_client(GAME_BUILD_DIR=tmp_path / "chua-build")
    resp = client.get("/play/app/index.html")
    assert resp.status_code == 404


def test_csrf_rotates_on_register_login_logout(client):
    first = client.csrf()
    register(client, "rotate")
    after_register = client.cookies["bando_csrf"]
    assert after_register != first
    resp = logout(client)
    assert sum(1 for c in _set_cookies(resp) if c.startswith("bando_csrf=")) == 1
    after_logout = client.cookies["bando_csrf"]
    assert after_logout != after_register
    resp = login(client, "rotate")
    assert sum(1 for c in _set_cookies(resp) if c.startswith("bando_csrf=")) == 1
    assert client.cookies["bando_csrf"] != after_logout


def test_session_cookie_max_age_matches_jwt(make_client):
    client = make_client(SESSION_DAYS=3)
    resp = register(client, "cookieage")
    session = next(c for c in _set_cookies(resp) if c.startswith("bando_session="))
    assert int(_cookie_attr(session, "Max-Age")) == 3 * 86400
    assert "httponly" in session.lower() and "samesite=lax" in session.lower()
    csrf = next(c for c in _set_cookies(resp) if c.startswith("bando_csrf="))
    assert int(_cookie_attr(csrf, "Max-Age")) == 3 * 86400
    token = session.split(";")[0].split("=", 1)[1]
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 3 * 86400
    assert claims["sub"] == str(resp.json()["user"]["id"]) and claims["tv"] == 0


def test_production_adds_hsts_and_secure_cookies(make_client):
    client = make_client(APP_ENV="production", SECRET_KEY="p" * 40)
    resp = client.get("/api/health")
    assert resp.headers["strict-transport-security"] == "max-age=31536000"
    assert "Secure" in resp.headers["set-cookie"]
