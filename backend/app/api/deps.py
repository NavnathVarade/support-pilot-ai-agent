from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized
from app.db.models import Customer, RefreshToken, Role, User
from app.db.session import get_db

ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE = "sp_access", "sp_refresh", "sp_csrf"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DB = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: DB) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise Unauthorized("Authentication required.")
    user_id, family_id = security.decode_access_token(token)
    if request.method not in SAFE_METHODS and not security.csrf_matches(family_id, request.headers.get("X-CSRF-Token")):
        raise Forbidden("CSRF token missing or invalid.")
    active = db.scalar(
        select(RefreshToken.id).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)).limit(1)
    )
    user = db.get(User, user_id)
    if not active or not user or not user.is_active:
        raise Unauthorized("Session ended. Please sign in again.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: Role) -> Callable[..., User]:
    def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise Forbidden("You do not have permission to do this.")
        return user

    return dependency


Staff = Annotated[User, Depends(require(Role.SUPPORT_AGENT, Role.ADMIN))]
Admin = Annotated[User, Depends(require(Role.ADMIN))]


def customer_of(db: Session, user: User) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.user_id == user.id))
    if not customer:
        raise Forbidden("Only customer accounts can do this.")
    return customer


class Pagination:
    def __init__(
        self,
        page: int = Query(1, ge=1, le=10_000),
        page_size: int = Query(20, ge=1, le=100),
        sort: str = Query("-created_at", max_length=40),
        q: str | None = Query(None, max_length=100),
    ):
        self.page, self.page_size, self.sort, self.q = page, page_size, sort, q


Paging = Annotated[Pagination, Depends()]


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        # Set by our nginx, which overwrites any client-supplied value.
        real = request.headers.get("X-Real-IP")
        if real:
            return real
    return request.client.host if request.client else "unknown"
