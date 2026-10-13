"""Backend test fixtures (§B15).

- A session-scoped template DB is built once (create_all + seed from the real /data + bootstrap admin
  admin@example.com / ADMIN_PASSWORD). Every test copies it to its own file and gets a fresh app from
  create_app(Settings(...)), so each test has its own engine, DB file and rate limiter.
- If TEST_DATABASE_URL is set, each test instead runs on that database after drop_all (slower, optional).
- `client` is an ApiClient: a TestClient that copies the bando_csrf cookie into X-CSRF-Token on every
  mutation (set `client.auto_csrf = False` to test CSRF failures).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789-abcdefghijklmnop")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DATA_DIR = REPO_DIR / "data"
BUNDLE_FILE = REPO_DIR / "game" / "assets" / "data" / "content_bundle.json"
PROGRESS_CASES = REPO_DIR / "game" / "tests" / "progress_cases.json"

SECRET = "test-secret-key-0123456789-abcdefghijklmnop"
ADMIN_EMAIL = "admin@example.com"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin12345"
PASSWORD = "matkhau123"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class ApiClient(TestClient):
    auto_csrf = True

    def request(self, method, url, *args, **kwargs):
        if self.auto_csrf and method.upper() in UNSAFE:
            if "bando_csrf" not in self.cookies:
                super().request("GET", "/api/auth/me")
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("X-CSRF-Token", self.cookies.get("bando_csrf", ""))
            kwargs["headers"] = headers
        return super().request(method, url, *args, **kwargs)

    def csrf(self) -> str:
        """GET /api/auth/me (issues the cookie if missing) and return the current token."""
        if "bando_csrf" not in self.cookies:
            self.get("/api/auth/me")
        return self.cookies["bando_csrf"]


def make_settings(db_url: str, **overrides) -> Settings:
    values = dict(
        APP_ENV="test",
        SECRET_KEY=SECRET,
        DATABASE_URL=db_url,
        SEED_ON_STARTUP="never",
        DATA_DIR=DATA_DIR,
        ADMIN_EMAIL=ADMIN_EMAIL,
        ADMIN_USERNAME=ADMIN_USERNAME,
        ADMIN_PASSWORD=ADMIN_PASSWORD,
        LOG_LEVEL="WARNING",
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


def sqlite_url(path: Path) -> str:
    return "sqlite:///" + path.resolve().as_posix()


@pytest.fixture(scope="session")
def template_db(tmp_path_factory) -> Path | None:
    if TEST_DATABASE_URL:
        return None
    path = tmp_path_factory.mktemp("template") / "template.db"
    app = create_app(make_settings(sqlite_url(path), SEED_ON_STARTUP="if_empty"))
    with TestClient(app):
        pass
    return path


@pytest.fixture
def make_client(template_db, tmp_path):
    """Factory: make_client(**settings_overrides) -> ApiClient with lifespan started on a fresh DB copy."""
    clients = []

    def factory(**overrides) -> ApiClient:
        if TEST_DATABASE_URL:
            url = TEST_DATABASE_URL
            db = Database(url)
            Base.metadata.drop_all(db.engine)
            db.dispose()
            overrides.setdefault("SEED_ON_STARTUP", "if_empty")
        else:
            target = tmp_path / f"test{len(clients)}.db"
            shutil.copyfile(template_db, target)
            url = sqlite_url(target)
        app = create_app(make_settings(url, **overrides))
        client = ApiClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client) -> ApiClient:
    return make_client()


# ------------------------------------------------------------------ helpers


def register(client: ApiClient, username: str = "player1", password: str = PASSWORD, **extra):
    body = {
        "email": extra.pop("email", f"{username}@example.com"),
        "username": username,
        "display_name": extra.pop("display_name", f"Người chơi {username}"),
        "password": password,
    }
    return client.post("/api/auth/register", json=body)


def login(client: ApiClient, login_id: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"login": login_id, "password": password})


def login_admin(client: ApiClient):
    resp = login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert resp.status_code == 200, resp.text
    return resp


def logout(client: ApiClient):
    return client.post("/api/auth/logout")


def player_on(client: ApiClient, username: str) -> ApiClient:
    """Second browser on the same app: registers `username` and returns its own ApiClient."""
    other = ApiClient(client.app)
    resp = register(other, username)
    assert resp.status_code == 201, resp.text
    return other
