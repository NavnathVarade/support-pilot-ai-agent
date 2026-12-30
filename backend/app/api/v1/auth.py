from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response
from sqlalchemy import select

from app import schemas as s
from app.api import serialize
from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, DB, REFRESH_COOKIE, CurrentUser, client_ip
from app.core import ratelimit, security
from app.core.config import get_settings
from app.core.errors import Forbidden
from app.db.models import RefreshToken, Tenant
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_PATH = "/api/v1/auth"


def _set_cookies(response: Response, session: auth.IssuedSession) -> None:
    cfg = get_settings()
    common: dict[str, Any] = {"secure": cfg.cookie_secure, "samesite": "lax"}
    refresh_age = cfg.refresh_token_days * 86400
    response.set_cookie(
        ACCESS_COOKIE, session.access_token, httponly=True, max_age=cfg.access_token_minutes * 60, **common
    )
    response.set_cookie(
        REFRESH_COOKIE, session.refresh_token, httponly=True, max_age=refresh_age, path=REFRESH_PATH, **common
    )
    response.set_cookie(CSRF_COOKIE, session.csrf_token, httponly=False, max_age=refresh_age, **common)


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)
    response.delete_cookie(CSRF_COOKIE)


def _me(db: DB, user) -> s.MeOut:
    out = serialize.me(user)
    tenant = db.get(Tenant, user.tenant_id)
    out.tenant_name = tenant.name if tenant else ""
    return out


def _session_response(db: DB, response: Response, session: auth.IssuedSession) -> s.SessionOut:
    _set_cookies(response, session)
    return s.SessionOut(user=_me(db, session.user), csrf_token=session.csrf_token)


def _check_refresh_csrf(db: DB, request: Request) -> None:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        return
    family = db.scalar(select(RefreshToken.family_id).where(RefreshToken.token_hash == security.hash_token(raw)))
    if family and not security.csrf_matches(family, request.headers.get("X-CSRF-Token")):
        raise Forbidden("CSRF token missing or invalid.")


@router.post("/register", response_model=s.SessionOut, status_code=201)
def register(body: s.RegisterIn, request: Request, response: Response, db: DB):
    ratelimit.hit(db, "register", client_ip(request), 5)
    session = auth.register(db, body.email, body.password, body.full_name, body.tenant_slug)
    return _session_response(db, response, session)


@router.post("/login", response_model=s.SessionOut)
def login(body: s.LoginIn, request: Request, response: Response, db: DB):
    ratelimit.hit(db, "login-ip", client_ip(request), 30)
    ratelimit.hit(db, "login-account", f"{client_ip(request)}|{body.email.lower()}", 8)
    return _session_response(db, response, auth.login(db, body.email, body.password))


@router.post("/refresh", response_model=s.SessionOut)
def refresh(request: Request, response: Response, db: DB):
    ratelimit.hit(db, "refresh", client_ip(request), 60)
    _check_refresh_csrf(db, request)
    return _session_response(db, response, auth.refresh(db, request.cookies.get(REFRESH_COOKIE)))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB):
    _check_refresh_csrf(db, request)
    auth.logout(db, request.cookies.get(REFRESH_COOKIE))
    _clear_cookies(response)


@router.get("/me", response_model=s.MeOut)
def me(user: CurrentUser, db: DB):
    return _me(db, user)


@router.patch("/me", response_model=s.MeOut)
def update_me(body: s.ProfileIn, user: CurrentUser, db: DB):
    if body.full_name:
        user.full_name = body.full_name
    if user.customer:
        for field in ("phone", "company"):
            if field in body.model_fields_set:
                setattr(user.customer, field, getattr(body, field) or None)
    db.commit()
    return _me(db, user)


@router.post("/password-reset/request", status_code=202)
def reset_request(body: s.ResetRequestIn, request: Request, db: DB, background: BackgroundTasks):
    ratelimit.hit(db, "reset", client_ip(request), 3)
    mail = auth.request_password_reset(db, body.email)
    if mail:
        background.add_task(auth.send_reset_email, *mail)
    return {"message": "If that account exists, a reset link has been sent."}


@router.post("/password-reset/confirm", status_code=204)
def reset_confirm(body: s.ResetConfirmIn, request: Request, db: DB):
    ratelimit.hit(db, "reset-confirm", client_ip(request), 10)
    auth.reset_password(db, body.token, body.password)
