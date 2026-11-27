import time
import uuid

import jwt

from app.config import settings
from app.security import (
    csrf_token,
    csrf_valid,
    decode,
    encode,
    hash_password,
    issue_token,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    h = hash_password("a-long-password")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "a-long-password")
    assert not verify_password(h, "wrong-password")
    assert not verify_password("not-a-hash", "a-long-password")


def test_token_round_trip_and_tamper() -> None:
    claims = issue_token(uuid.uuid4(), "guardian", uuid.uuid4(), hours=1)
    token = encode(claims)
    assert decode(token) == claims
    forged = jwt.encode(
        {**claims.model_dump(), "role": "admin"},
        "another-key-that-is-at-least-32-bytes",
        algorithm="HS256",
    )
    assert decode(forged) is None
    assert decode(token[:-2] + "xx") is None


def test_expired_token_rejected() -> None:
    claims = issue_token(uuid.uuid4(), "guardian", None, hours=1)
    claims.exp = int(time.time()) - 5
    assert decode(encode(claims)) is None


def test_none_algorithm_rejected() -> None:
    claims = issue_token(uuid.uuid4(), "admin", None, hours=1)
    unsigned = jwt.encode(claims.model_dump(), key=None, algorithm="none")
    assert decode(unsigned) is None


def test_csrf_bound_to_session() -> None:
    assert csrf_valid("jti-a", csrf_token("jti-a"))
    assert not csrf_valid("jti-b", csrf_token("jti-a"))
    assert not csrf_valid("jti-a", None)
    assert settings.secret_key.get_secret_value() not in csrf_token("jti-a")
