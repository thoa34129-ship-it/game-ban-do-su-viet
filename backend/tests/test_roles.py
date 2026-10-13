"""Role checks on every /api/admin route (§B15, AC 8, AC 9). The /admin HTML part is added in FEAT-003."""

from __future__ import annotations

import pytest

from conftest import ApiClient, login_admin, register

ADMIN_ROUTES = [
    ("GET", "/api/admin/users", None),
    ("PATCH", "/api/admin/users/1", {"role": "player"}),
    ("GET", "/api/admin/analytics/summary", None),
    ("GET", "/api/admin/events", None),
    ("POST", "/api/admin/events", {}),
    ("GET", "/api/admin/events/ev_1287_van_don", None),
    ("PUT", "/api/admin/events/ev_1287_van_don", {}),
    ("DELETE", "/api/admin/events/ev_1287_van_don", None),
    ("GET", "/api/admin/questions", None),
    ("POST", "/api/admin/questions", {}),
    ("GET", "/api/admin/questions/q2_lang_son_chu_tuong", None),
    ("PUT", "/api/admin/questions/q2_lang_son_chu_tuong", {}),
    ("DELETE", "/api/admin/questions/q2_lang_son_chu_tuong", None),
    ("POST", "/api/admin/import?dry_run=true", {}),
]


def test_route_table_is_complete(client):
    actual = set()
    for route in client.app.router.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/admin"):
            actual |= {(m, path) for m in route.methods}
    if not actual:  # FastAPI may wrap included routers; fall back to the OpenAPI document
        for path, ops in client.get("/openapi.json").json()["paths"].items():
            if path.startswith("/api/admin"):
                actual |= {(m.upper(), path) for m in ops}
    listed = {(m, p.split("?")[0]) for m, p, _ in ADMIN_ROUTES}
    normalized = {
        (m, p.replace("/1", "/{user_id}").replace("/ev_1287_van_don", "/{event_id}")
         .replace("/q2_lang_son_chu_tuong", "/{question_id}"))
        for m, p in listed
    }
    assert normalized == actual


@pytest.mark.parametrize("method, path, body", ADMIN_ROUTES)
def test_anonymous_401(client, method, path, body):
    resp = client.request(method, path, json=body)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize("method, path, body", ADMIN_ROUTES)
def test_player_403(client, method, path, body):
    register(client, "nguoichoi")
    resp = client.request(method, path, json=body)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


def test_role_change_effective_immediately(client):
    player = ApiClient(client.app)
    uid = register(player, "thangchuc").json()["user"]["id"]
    assert player.get("/api/admin/users").status_code == 403
    login_admin(client)
    assert client.patch(f"/api/admin/users/{uid}", json={"role": "admin"}).status_code == 200
    assert player.get("/api/admin/users").status_code == 200
