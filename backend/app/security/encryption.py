"""Field encryption for phone, identity and voice; keyed hash for lookups.

Fernet = AES-128-CBC + HMAC-SHA256 (authenticated). MultiFernet allows key rotation.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.config import get_settings
from app.security.signing_keys import MissingSecretError


@lru_cache
def _fernet() -> MultiFernet:
    keys = [k.strip() for k in get_settings().field_encryption_keys.split(",") if k.strip()]
    if not keys:
        raise MissingSecretError("FIELD_ENCRYPTION_KEYS is not set")
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("encrypted field could not be decrypted (wrong key or tampered)") from exc


def normalize_mobile(mobile: str) -> str:
    """Indian mobile to 10 digits: '+91 98765-43210' -> '9876543210'. Raises on anything else."""
    digits = re.sub(r"\D", "", mobile)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("not a valid Indian mobile number")
    return digits


def lookup_hash(value: str) -> str:
    """Keyed hash (HMAC-SHA256) so we can find a citizen by mobile without storing it in clear."""
    key = get_settings().lookup_hash_key
    if not key:
        raise MissingSecretError("LOOKUP_HASH_KEY is not set")
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()


def mask_mobile(mobile: str) -> str:
    return "XXXXXX" + mobile[-4:]
