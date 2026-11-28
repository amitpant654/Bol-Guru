"""Password hashing (argon2id), session tokens (JWT, HS256) and CSRF tokens.

See docs/decisions/0005-auth-and-sessions.md.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import BaseModel, BeforeValidator, StringConstraints

from app.config import settings

Role = Literal["guardian", "student", "reviewer", "admin"]

# Shape check only: the app never sends email, and demo accounts use the reserved .test TLD.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]

# ADR-0012: a child's sign-in name, set by the guardian (also a DB CHECK, migration 0008).
ChildUsername = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{2,31}$"),
]

# argon2-cffi's PasswordHasher defaults to argon2id (RFC 9106 low-memory profile).
_hasher = PasswordHasher()
_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


class TokenClaims(BaseModel):
    sub: str  # user id, or student id for role=student
    role: Role
    fid: str | None = None  # family id (guardian, student)
    jti: str
    exp: int
    ver: int | None = None  # students only: Student.session_epoch at sign-in (ADR-0012)


def issue_token(
    sub: uuid.UUID, role: Role, family_id: uuid.UUID | None, hours: int, ver: int | None = None
) -> TokenClaims:
    claims = TokenClaims(
        sub=str(sub),
        role=role,
        fid=str(family_id) if family_id else None,
        jti=secrets.token_hex(16),
        exp=int((datetime.now(UTC) + timedelta(hours=hours)).timestamp()),
        ver=ver,
    )
    return claims


def encode(claims: TokenClaims) -> str:
    return jwt.encode(
        claims.model_dump(), settings.secret_key.get_secret_value(), algorithm=_ALGORITHM
    )


def decode(token: str) -> TokenClaims | None:
    try:
        raw: dict[str, Any] = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[_ALGORITHM],
            options={"require": ["exp", "sub", "role", "jti"]},
        )
        return TokenClaims.model_validate(raw)
    except jwt.InvalidTokenError, ValueError:
        return None


def csrf_token(jti: str) -> str:
    """Signed double-submit token bound to the session id (jti)."""
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, f"csrf:{jti}".encode(), hashlib.sha256).hexdigest()


def csrf_valid(jti: str, presented: str | None) -> bool:
    return presented is not None and hmac.compare_digest(csrf_token(jti), presented)
