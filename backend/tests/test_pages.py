"""HTML pages (§B6.8, §B5.2, §B5.4, M5, N5, NFR-3)."""

from __future__ import annotations

import pytest

from conftest import ApiClient, login_admin, register

PUBLIC_PAGES = ["/", "/login", "/register", "/logout", "/play", "/leaderboard", "/about"]


def _game_build(tmp_path):
    build = tmp_path / "web"
    build.mkdir()
    (build / "index.html").write_text("<!doctype html><title>game</title>", encoding="utf-8")
    return build


def _assert_page(resp):
    assert resp.status_code == 200, resp.text
    assert "text/html" in resp.headers["content-type"]
    assert "default-src 'self'" in resp.headers["content-security-policy"]
    assert '<html lang="vi">' in resp.text
    assert 'href="#noi-dung"' in resp.text and '<main id="noi-dung"' in resp.text
    assert "/static/js/api.js" in resp.text


@pytest.mark.parametrize("path", PUBLIC_PAGES)
def test_public_pages_render(client, path):
    _assert_page(client.get(path, follow_redirects=False))


def test_index_lists_chapters_and_top5(client):
    resp = client.get("/")
    assert "Chơi ngay" in resp.text and 'href="/play"' in resp.text
    assert resp.text.count('class="card"') == 3
    assert "Top 5 người chơi" in resp.text


def test_logged_in_login_and_register_redirect(client):
    register(client, "dadangnhap")
    for path in ("/login", "/register"):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/play"
    resp = client.get("/login?next=/dashboard", follow_redirects=False)
    assert resp.headers["location"] == "/dashboard"


@pytest.mark.parametrize(
    "bad", ["//evil.example", "https://evil.example/", "/a?b=c", "javascript:alert(1)", "/%2F%2Fevil", "/a b"]
)
def test_bad_next_falls_back_to_play(client, bad):
    page = client.get("/login", params={"next": bad})
    assert 'data-next="/play"' in page.text
    register(client, "nextuser")
    resp = client.get("/login", params={"next": bad}, follow_redirects=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/play"


def test_good_next_kept_in_form(client):
    resp = client.get("/login?next=/admin/content")
    assert 'data-next="/admin/content"' in resp.text


def test_dashboard_requires_login(client):
    resp = client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?next=/dashboard"
    register(client, "xemtaikhoan", display_name="Trần Hưng")
    page = client.get("/dashboard")
    _assert_page(page)
    assert "Tài khoản của Trần Hưng" in page.text
    assert "/static/js/dashboard.js" in page.text


@pytest.mark.parametrize("path", ["/admin", "/admin/users", "/admin/content"])
def test_admin_pages_anonymous_redirect(client, path):
    resp = client.get(path, follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?next=" + path


@pytest.mark.parametrize("path", ["/admin", "/admin/users", "/admin/content"])
def test_admin_pages_player_403_html(client, path):
    register(client, "khongphaiadmin")
    resp = client.get(path, follow_redirects=False)
    assert resp.status_code == 403
    assert "text/html" in resp.headers["content-type"]
    assert "403" in resp.text and '<html lang="vi">' in resp.text
    assert "default-src 'self'" in resp.headers["content-security-policy"]


@pytest.mark.parametrize("path", ["/admin", "/admin/users", "/admin/content"])
def test_admin_pages_render_for_admin(client, path):
    login_admin(client)
    _assert_page(client.get(path))


def test_admin_overview_has_m5_note(client):
    login_admin(client)
    page = client.get("/admin")
    assert "Quản trị viên nên dùng một tài khoản người chơi riêng để chơi game." in page.text
    assert "/static/js/admin_overview.js" in page.text


def test_admin_content_page_tabs_and_warning(client):
    login_admin(client)
    page = client.get("/admin/content").text
    for label in ("Sự kiện", "Câu hỏi", "Nhập JSON"):
        assert f">{label}</button>" in page
    assert "Lưu ý: nội dung có cùng mã trong thư mục /data sẽ bị ghi đè khi đồng bộ lại dữ liệu gốc." in page
    assert page.count("<option value=\"ch") >= 3


def test_header_shows_admin_link_only_for_admins(client):
    register(client, "nguoichoithuong")
    assert 'href="/admin"' not in client.get("/play").text
    admin = ApiClient(client.app)
    login_admin(admin)
    page = admin.get("/play").text
    assert 'href="/admin"' in page and 'data-action="logout"' in page


def test_role_change_effective_on_admin_page(client):
    player = ApiClient(client.app)
    uid = register(player, "lenadmin").json()["user"]["id"]
    assert player.get("/admin", follow_redirects=False).status_code == 403
    login_admin(client)
    assert client.patch(f"/api/admin/users/{uid}", json={"role": "admin"}).status_code == 200
    assert player.get("/admin", follow_redirects=False).status_code == 200


def test_play_missing_when_build_absent(make_client, tmp_path):
    client = make_client(GAME_BUILD_DIR=tmp_path / "chua-build")
    page = client.get("/play")
    _assert_page(page)
    assert "Bản web của trò chơi chưa được build. Chạy: <code>python game/build_web.py</code>" in page.text
    assert "<iframe" not in page.text


def test_play_iframe_when_built(make_client, tmp_path):
    client = make_client(GAME_BUILD_DIR=_game_build(tmp_path))
    page = client.get("/play")
    _assert_page(page)
    assert (
        '<iframe id="game-frame" class="game-frame" src="/play/app/index.html" '
        'title="Trò chơi Bản đồ Sử Việt" allow="autoplay; fullscreen"></iframe>'
    ) in page.text
    assert "Toàn màn hình" in page.text and "/static/js/play.js" in page.text
    assert "style=" not in page.text


def test_about_has_map_note_and_sources(client):
    page = client.get("/about").text
    assert "Bản đồ minh họa, tỷ lệ gần đúng; Hoàng Sa và Trường Sa là lãnh thổ Việt Nam." in page
    sources = client.get("/api/content/sources").json()
    assert sources
    for s in sources:
        assert s["title"].replace("&", "&amp;") in page


def test_leaderboard_page_lists_players(client):
    register(client, "xephang", display_name="Người <b>xếp hạng</b>")
    client.put(
        "/api/progress/chapters/ch1_bach_dang_938",
        json={
            "completed_locations": [],
            "fragments": [],
            "answers": {},
            "timeline_order": None,
            "completed": False,
            "run": {"score": 100, "breakdown": {"questions": 100, "timeline": 0, "speed": 0}},
            "play_time_s": 10,
        },
    )
    page = client.get("/leaderboard").text
    assert "Người &lt;b&gt;xếp hạng&lt;/b&gt;" in page  # autoescaped, never raw HTML
    assert "Hạng của bạn" in page
    home = client.get("/").text
    assert "Người &lt;b&gt;xếp hạng&lt;/b&gt;" in home


def test_static_css_no_cache_and_game_frame_rule(client):
    resp = client.get("/static/css/app.css")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-cache"
    assert ".game-frame { aspect-ratio: 16/9; width: 100%; border: 0; }" in resp.text


def test_static_assets_served(client):
    for path in (
        "/static/js/api.js",
        "/static/js/auth.js",
        "/static/js/play.js",
        "/static/js/dashboard.js",
        "/static/js/leaderboard.js",
        "/static/js/admin_overview.js",
        "/static/js/admin_users.js",
        "/static/js/admin_content.js",
        "/static/img/logo.svg",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert "content-security-policy" not in resp.headers


def test_pages_not_in_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert not [p for p in paths if not p.startswith("/api")]
