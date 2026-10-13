"""Output-escaping and CSP grep rules (§B12 N11, §B5.4, N5) plus the logout contract of api.js."""

from __future__ import annotations

import re

import pytest

from conftest import BACKEND_DIR

JS_DIR = BACKEND_DIR / "static" / "js"
TEMPLATES_DIR = BACKEND_DIR / "templates"
JS_FILES = sorted(JS_DIR.glob("*.js"))
TEMPLATES = sorted(TEMPLATES_DIR.rglob("*.html"))
EXPECTED_JS = {
    "api.js", "auth.js", "play.js", "dashboard.js", "leaderboard.js",
    "admin_overview.js", "admin_users.js", "admin_content.js",
}
FORBIDDEN_JS = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write")


def test_expected_js_files_exist():
    assert EXPECTED_JS <= {p.name for p in JS_FILES}


@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: p.name)
def test_js_never_inserts_html(path):
    text = path.read_text(encoding="utf-8")
    for token in FORBIDDEN_JS:
        assert token not in text, f"{path.name} uses {token}"
    assert "eval(" not in text and "new Function" not in text


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.relative_to(TEMPLATES_DIR).as_posix())
def test_templates_have_no_inline_js_or_css(path):
    text = path.read_text(encoding="utf-8")
    assert "|safe" not in text.replace(" ", ""), "|safe is never used"
    assert not re.search(r"\sstyle\s*=", text, re.I), "no style= attribute"
    assert not re.search(r"<style[\s>]", text, re.I), "no <style> element"
    assert not re.search(r"\son[a-z]+\s*=", text, re.I), "no inline event handlers"
    for tag in re.findall(r"<script\b[^>]*>", text, re.I):
        assert re.search(r'\ssrc="/static/js/[a-z_]+\.js"', tag), f"inline <script> in {path.name}: {tag}"
    assert "javascript:" not in text.lower()


def test_page_scripts_referenced_exist():
    for path in TEMPLATES:
        for name in re.findall(r'src="/static/js/([a-z_]+\.js)"', path.read_text(encoding="utf-8")):
            assert (JS_DIR / name).is_file(), f"{path.name} references missing {name}"


def test_api_logout_clears_last_owner_before_post():
    text = (JS_DIR / "api.js").read_text(encoding="utf-8")
    body = text[text.index("async function logout()"):]
    remove_at = body.index('localStorage.removeItem(LAST_OWNER_KEY)')
    post_at = body.index('request("POST", "/api/auth/logout")')
    assert remove_at < post_at
    assert 'const LAST_OWNER_KEY = "bando:last_owner";' in text
    assert 'window.location.assign("/")' in body
    assert 'credentials: "same-origin"' in text and '"X-CSRF-Token"' in text


def test_admin_content_import_message():
    text = (JS_DIR / "admin_content.js").read_text(encoding="utf-8")
    assert "Tệp JSON không hợp lệ" in text and "FileReader" in text and "dry_run=" in text
