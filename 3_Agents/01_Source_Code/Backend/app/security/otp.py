"""Citizen mobile OTP: 6 digits, 5-minute expiry, stored hashed, 5 tries then lock."""
from __future__ import annotations

import hashlib
import hmac
import secrets

from app.config import get_settings


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str, mobile_lookup: str) -> str:
    """Bind the code to the mobile, keyed with the server secret (a leaked table reveals nothing)."""
    key = get_settings().lookup_hash_key.encode()
    return hmac.new(key, f"{mobile_lookup}:{code}".encode(), hashlib.sha256).hexdigest()


def codes_match(stored_hash: str, code: str, mobile_lookup: str) -> bool:
    return hmac.compare_digest(stored_hash, hash_code(code, mobile_lookup))
