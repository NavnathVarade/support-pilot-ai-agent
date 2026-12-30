import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.core.errors import Conflict, Invalid, NotFound, Unauthorized
from app.db.models import Customer, PasswordResetToken, RefreshToken, Role, Tenant, User
from app.repositories import users as user_repo
from app.services import audit
from app.services.email import send_email

log = logging.getLogger(__name__)


@dataclass
class IssuedSession:
    user: User
    access_token: str
    refresh_token: str
    csrf_token: str


def create_user(db: Session, tenant: Tenant, email: str, password: str, full_name: str, role: Role) -> User:
    email = email.strip().lower()
    security.check_password_strength(password, email)
    if user_repo.by_email(db, email):
        raise Conflict("An account with this email already exists.")
    user = User(
        tenant_id=tenant.id,
        email=email,
        full_name=full_name.strip(),
        password_hash=security.hash_password(password),
        role=role,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:  # lost a race on the unique email
        db.rollback()
        raise Conflict("An account with this email already exists.") from exc
    if role == Role.CUSTOMER:
        db.add(Customer(tenant_id=tenant.id, user_id=user.id))
        db.flush()
    audit.record(db, tenant.id, user.id, "user.created", "user", user.id, {"role": role.value})
    return user


def register(db: Session, email: str, password: str, full_name: str, tenant_slug: str | None) -> IssuedSession:
    slug = tenant_slug or get_settings().default_tenant_slug
    tenant = db.scalar(select(Tenant).where(Tenant.slug == slug))
    if not tenant:
        raise NotFound("Organization not found.")
    user = create_user(db, tenant, email, password, full_name, Role.CUSTOMER)
    session = _issue(db, user, uuid.uuid4())
    db.commit()
    return session


def login(db: Session, email: str, password: str) -> IssuedSession:
    user = user_repo.by_email(db, email.strip().lower())
    valid = security.verify_password(password, user.password_hash if user else None)
    if not user or not valid or not user.is_active:
        if user:
            audit.record(db, user.tenant_id, user.id, "auth.login_failed", "user", user.id)
            db.commit()
        raise Unauthorized("Incorrect email or password.")
    session = _issue(db, user, uuid.uuid4())
    audit.record(db, user.tenant_id, user.id, "auth.login", "user", user.id)
    db.commit()
    return session


def _issue(db: Session, user: User, family_id: uuid.UUID) -> IssuedSession:
    raw = security.new_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id,
            token_hash=security.hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
        )
    )
    return IssuedSession(
        user, security.create_access_token(user.id, family_id), raw, security.csrf_token_for(family_id)
    )


def refresh(db: Session, raw: str | None) -> IssuedSession:
    if not raw:
        raise Unauthorized("No session.")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(raw)).with_for_update())
    now = datetime.now(UTC)
    if not token or token.revoked_at or token.expires_at <= now:
        raise Unauthorized("Session expired. Please sign in again.")
    user = db.get(User, token.user_id)
    if not user or not user.is_active:
        raise Unauthorized("Account disabled.")
    if token.used_at:
        # A rotated token came back: assume theft and end the whole session family.
        revoke_family(db, token.family_id)
        audit.record(db, user.tenant_id, user.id, "auth.refresh_reuse_detected", "user", user.id)
        db.commit()
        log.warning("refresh token reuse detected", extra={"data": {"user_id": str(user.id)}})
        raise Unauthorized("Session revoked. Please sign in again.")
    token.used_at = now
    session = _issue(db, user, token.family_id)
    db.commit()
    return session


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def revoke_all(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def logout(db: Session, raw_refresh: str | None) -> None:
    if raw_refresh:
        token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_token(raw_refresh)))
        if token:
            revoke_family(db, token.family_id)
            db.commit()


def request_password_reset(db: Session, email: str) -> tuple[str, str] | None:
    """Returns (recipient, link) for the caller to send, or None. Callers must not reveal which."""
    user = user_repo.by_email(db, email.strip().lower())
    if not user or not user.is_active:
        return None
    raw = security.new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=security.hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    audit.record(db, user.tenant_id, user.id, "auth.password_reset_requested", "user", user.id)
    db.commit()
    # The token travels in the URL fragment so it never reaches server logs.
    return user.email, f"{get_settings().frontend_url}/reset-password#token={raw}"


def send_reset_email(recipient: str, link: str) -> None:
    send_email(recipient, "Reset your SupportPilot password", f"Reset your password:\n{link}\n")


def reset_password(db: Session, raw: str, password: str) -> None:
    token = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == security.hash_token(raw)).with_for_update()
    )
    if not token or token.used_at or token.expires_at <= datetime.now(UTC):
        raise Invalid("This reset link is invalid or has expired.")
    user = db.get(User, token.user_id)
    if not user:
        raise Invalid("This reset link is invalid or has expired.")
    security.check_password_strength(password, user.email)
    user.password_hash = security.hash_password(password)
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )
    revoke_all(db, user.id)
    audit.record(db, user.tenant_id, user.id, "auth.password_reset", "user", user.id)
    db.commit()
