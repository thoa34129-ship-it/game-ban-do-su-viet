"""Rate limits (§B14.2, AC 6)."""

from __future__ import annotations

from app.ratelimit import SlidingWindowLimiter
from conftest import ApiClient, login, logout, register


def test_login_ip_limit_11th_is_429(client):
    for i in range(10):
        assert login(client, f"khongcoai{i}", "sai-mat-khau-1").status_code == 401
    resp = login(client, "khongcoai2", "sai-mat-khau-1")
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "rate_limited"
    assert int(resp.headers["retry-after"]) >= 1


def test_account_limit_alternating_email_and_username(make_client):
    client = make_client(RATE_LIMIT_LOGIN_IP="100/60")
    register(client, "acct")
    logout(client)
    for i in range(5):
        login_id = "acct" if i % 2 else "acct@example.com"
        assert login(client, login_id, "sai-mat-khau-1").status_code == 401
    # 6th attempt is refused even with the correct password
    resp = login(client, "acct")
    assert resp.status_code == 429
    assert login(client, "acct@example.com").status_code == 429


def test_forged_xff_does_not_reset_ip_count_hops0(client):
    for i in range(10):
        resp = client.post(
            "/api/auth/login",
            json={"login": f"x{i}", "password": "sai-mat-khau-1"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
        assert resp.status_code == 401
    resp = client.post(
        "/api/auth/login", json={"login": "x", "password": "y"}, headers={"X-Forwarded-For": "10.9.9.9"}
    )
    assert resp.status_code == 429


def test_hops1_uses_rightmost_entry(make_client):
    client = make_client(TRUSTED_PROXY_HOPS=1, RATE_LIMIT_LOGIN_IP="3/60")
    for i in range(3):
        resp = client.post(
            "/api/auth/login",
            json={"login": "x", "password": "y"},
            headers={"X-Forwarded-For": f"6.6.6.{i}, 203.0.113.5"},
        )
        assert resp.status_code == 401
    # client-prepended entries change, the proxy-appended rightmost one does not
    blocked = client.post(
        "/api/auth/login", json={"login": "x", "password": "y"}, headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.5"}
    )
    assert blocked.status_code == 429
    other = client.post(
        "/api/auth/login", json={"login": "x", "password": "y"}, headers={"X-Forwarded-For": "203.0.113.6"}
    )
    assert other.status_code == 401


def test_limits_from_settings_string(make_client):
    client = make_client(RATE_LIMIT_REGISTER="2/60")
    assert register(client, "rl1").status_code == 201
    second = ApiClient(client.app)
    assert register(second, "rl2").status_code == 201
    third = ApiClient(client.app)
    assert register(third, "rl3").status_code == 429


def test_disabled_limiter(make_client):
    client = make_client(RATE_LIMIT_ENABLED=False)
    for _ in range(12):
        assert login(client, "x", "sai-mat-khau-1").status_code == 401


def test_sliding_window_unit():
    now = [0.0]
    lim = SlidingWindowLimiter(clock=lambda: now[0])
    assert lim.hit("k", 2, 10) == (True, 0)
    assert lim.hit("k", 2, 10) == (True, 0)
    allowed, retry = lim.hit("k", 2, 10)
    assert not allowed and retry == 10
    now[0] = 10.5
    assert lim.hit("k", 2, 10)[0]
