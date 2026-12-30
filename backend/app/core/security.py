import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import Invalid, Unauthorized

_hasher = PasswordHasher()
# Verified against when the account does not exist, so response time does not reveal it.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return ok and password_hash is not None


def check_password_strength(password: str, email: str) -> None:
    problems = []
    if len(password) < 10:
        problems.append("at least 10 characters")
    if len(password) > 128:
        problems.append("at most 128 characters")
    if not any(c.islower() for c in password) or not any(c.isupper() for c in password):
        problems.append("upper and lower case letters")
    if not any(c.isdigit() for c in password):
        problems.append("a number")
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in password.lower():
        problems.append("no part of your email address")
    if problems:
        raise Invalid("Password needs " + ", ".join(problems) + ".")


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _secret() -> str:
    return get_settings().secret_key.get_secret_value()


def create_access_token(user_id: uuid.UUID, family_id: uuid.UUID) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "sid": str(family_id),
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().access_token_minutes),
        "typ": "access",
    }
    return jwt.encode(claims, _secret(), algorithm="HS256")


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    try:
        claims = jwt.decode(token, _secret(), algorithms=["HS256"], options={"require": ["exp", "sub", "sid"]})
        if claims.get("typ") != "access":
            raise Unauthorized("Invalid session")
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise Unauthorized("Session expired or invalid") from exc


def csrf_token_for(family_id: uuid.UUID) -> str:
    return hmac.new(_secret().encode(), f"csrf:{family_id}".encode(), hashlib.sha256).hexdigest()


def csrf_matches(family_id: uuid.UUID, header: str | None) -> bool:
    return bool(header) and hmac.compare_digest(csrf_token_for(family_id).encode(), str(header).encode())
