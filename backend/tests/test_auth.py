from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import API, EMAILS
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.models import RefreshToken, User

NEW = {"email": "new.person@example.com", "password": "Str0ngPassword!", "full_name": "New Person"}


def test_registration_creates_customer_with_httponly_cookies(make_api, db):
    api = make_api()
    response = api.post("/auth/register", json=NEW)
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "CUSTOMER"
    cookies = response.headers.get_list("set-cookie")
    for name in ("sp_access", "sp_refresh"):
        cookie = next(c for c in cookies if c.startswith(name))
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    stored = db.scalar(select(User).where(User.email == NEW["email"]))
    assert stored.password_hash.startswith("$argon2id$")
    assert api.get("/auth/me").json()["email"] == NEW["email"]


def test_registration_rejects_duplicate_email_case_insensitively(make_api):
    api = make_api()
    response = api.post("/auth/register", json={**NEW, "email": EMAILS["priya"].upper()})
    assert response.status_code == 409


@pytest.mark.parametrize("password", ["short1A", "alllowercase123", "NoNumbersHere", "Priya-Str0ng-pass"])
def test_registration_rejects_weak_password(make_api, password):
    email = "priya.new@example.com" if "Priya" not in password else "priya@example.com"
    response = make_api().post("/auth/register", json={**NEW, "email": email, "password": password})
    assert response.status_code == 422
    assert password not in response.text


def test_role_cannot_be_chosen_at_registration(make_api):
    response = make_api().post("/auth/register", json={**NEW, "role": "ADMIN"})
    assert response.status_code == 422


def test_login_failures_are_indistinguishable(make_api):
    api = make_api()
    wrong = api.post("/auth/login", json={"email": EMAILS["priya"], "password": "nope"})
    missing = api.post("/auth/login", json={"email": "ghost@example.com", "password": "nope"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json()["error"]["message"] == missing.json()["error"]["message"]


def test_unauthenticated_requests_are_rejected(make_api):
    api = make_api()
    for path in ("/auth/me", "/tickets", "/orders", "/conversations", "/approvals", "/analytics/overview"):
        assert api.get(path).status_code == 401, path


@pytest.mark.parametrize(
    ("who", "path", "status"),
    [
        ("priya", "/customers", 403),
        ("priya", "/approvals", 403),
        ("priya", "/knowledge/documents", 403),
        ("priya", "/analytics/overview", 403),
        ("agent", "/customers", 200),
        ("agent", "/knowledge/documents", 200),
        ("agent", "/approvals", 403),
        ("agent", "/analytics/overview", 403),
        ("admin", "/approvals", 200),
        ("admin", "/analytics/overview", 200),
    ],
)
def test_role_restrictions(make_api, who, path, status):
    assert make_api(who).get(path).status_code == status


def test_expired_access_token_is_rejected_then_refresh_restores(make_api):
    api = make_api("priya")
    claims = jwt.decode(api.http.cookies["sp_access"], options={"verify_signature": False})
    claims["exp"] = datetime.now(UTC) - timedelta(seconds=5)
    expired = jwt.encode(claims, get_settings().secret_key.get_secret_value(), algorithm="HS256")
    api.http.cookies.delete("sp_access")
    api.http.cookies.set("sp_access", expired)
    assert api.get("/auth/me").status_code == 401
    api.http.cookies.delete("sp_access")
    assert api.post("/auth/refresh").status_code == 200
    assert api.get("/auth/me").status_code == 200


def test_forged_token_is_rejected(make_api):
    api = make_api()
    forged = jwt.encode({"sub": "x", "sid": "y", "exp": 9999999999}, "wrong-key-" * 5, algorithm="HS256")
    api.http.cookies.set("sp_access", forged)
    assert api.get("/auth/me").status_code == 401


def test_refresh_rotates_and_reuse_revokes_the_session(make_api, db):
    api = make_api("priya")
    old = api.http.cookies["sp_refresh"]
    assert api.post("/auth/refresh").status_code == 200
    new = api.http.cookies["sp_refresh"]
    assert new != old

    thief = make_api()
    thief.http.cookies.set("sp_refresh", old, path="/api/v1/auth")
    thief.http.headers["X-CSRF-Token"] = api.http.headers["X-CSRF-Token"]
    assert thief.post("/auth/refresh").status_code == 401
    # The legitimate holder is signed out too, immediately.
    assert api.get("/auth/me").status_code == 401
    assert api.post("/auth/refresh").status_code == 401
    assert all(t.revoked_at for t in db.scalars(select(RefreshToken)))


def test_logout_ends_the_session_immediately(make_api):
    api = make_api("priya")
    access = api.http.cookies["sp_access"]
    assert api.post("/auth/logout").status_code == 204
    api.http.cookies.set("sp_access", access)
    assert api.get("/auth/me").status_code == 401


def test_state_changes_require_csrf_token_and_allowed_origin(make_api):
    api = make_api("priya")
    token = api.http.headers.pop("X-CSRF-Token")
    assert api.post("/conversations", json={}).status_code == 403
    assert api.post("/conversations", json={}, headers={"X-CSRF-Token": "0" * 64}).status_code == 403
    assert api.post("/auth/logout").status_code == 403
    api.http.headers["X-CSRF-Token"] = token
    assert api.post("/conversations", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert api.post("/conversations", json={}, headers={"Origin": "http://localhost:5173"}).status_code == 201


def test_login_rate_limit(make_api, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    api = make_api()
    body = {"email": EMAILS["priya"], "password": "wrong"}
    # Fixed one-minute windows: 20 attempts always put at least 9 in one window, whatever the clock does.
    codes = [api.post("/auth/login", json=body).status_code for _ in range(20)]
    assert set(codes) == {401, 429}
    assert codes[:5] == [401] * 5


def test_password_reset_flow_is_single_use_and_ends_sessions(make_api):
    signed_in = make_api("priya")
    api = make_api()
    assert api.post("/auth/password-reset/request", json={"email": "ghost@example.com"}).status_code == 202
    assert api.post("/auth/password-reset/request", json={"email": EMAILS["priya"]}).status_code == 202
    mails = list(get_settings().outbox_dir.glob("*.txt"))
    token = max(mails, key=lambda p: p.stat().st_mtime_ns).read_text().split("#token=")[1].strip()
    body = {"token": token, "password": "BrandNewPass99"}
    assert api.post("/auth/password-reset/confirm", json=body).status_code == 204
    assert api.post("/auth/password-reset/confirm", json=body).status_code == 422
    assert signed_in.get("/auth/me").status_code == 401
    make_api().login("priya", "BrandNewPass99")


def test_production_refuses_unsafe_configuration():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(environment="production", cookie_secure=True, _env_file=None)
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings(environment="production", secret_key="x" * 40, cookie_secure=False, _env_file=None)


def test_validation_errors_have_a_consistent_shape(make_api):
    response = make_api().http.post(f"{API}/auth/login", json={"email": "not-an-email"})
    error = response.json()["error"]
    assert error["code"] == "validation_error" and error["request_id"]
    assert {d["field"] for d in error["details"]} == {"email", "password"}
