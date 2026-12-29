"""15-minute access tokens signed with Ed25519 (EdDSA JWT) + opaque, rotating refresh tokens."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.security.signing_keys import private_key, public_key

ISSUER = "takrar-mitra"
AUDIENCE = "takrar-mitra-api"
ALGORITHM = "EdDSA"

# typ values: access (staff), mfa (password ok, waiting for 2-step code),
#             enroll (password ok, must set up 2-step), citizen (mobile OTP verified)
TOKEN_TYPES = {"access", "mfa", "enroll", "citizen", "signup"}  # signup: code proved a NEW number, 15 min


class TokenError(ValueError):
    pass


def issue(subject: str, typ: str, minutes: int, claims: dict | None = None) -> str:
    if typ not in TOKEN_TYPES:
        raise ValueError(f"unknown token type {typ}")
    now = datetime.now(UTC)
    payload = {
        "iss": ISSUER, "aud": AUDIENCE, "sub": subject, "typ": typ,
        "iat": now, "nbf": now, "exp": now + timedelta(minutes=minutes), "jti": uuid.uuid4().hex,
        **(claims or {}),
    }
    return jwt.encode(payload, private_key(), algorithm=ALGORITHM,
                      headers={"kid": get_settings().token_key_id})


def decode(token: str, expected_typ: str) -> dict:
    try:
        payload = jwt.decode(
            token, public_key(), algorithms=[ALGORITHM],  # only EdDSA: blocks "alg=none" tricks
            audience=AUDIENCE, issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "typ", "jti"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("invalid or expired token") from exc
    if payload.get("typ") != expected_typ:
        raise TokenError("wrong token type")
    return payload


def access_token(staff_id: str, role: str, department_id: str | None) -> str:
    return issue(staff_id, "access", get_settings().access_token_minutes,
                 {"role": role, "dept": department_id})


def new_refresh_token() -> tuple[str, str]:
    """Return (token for the client, SHA-256 hash for the database)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
