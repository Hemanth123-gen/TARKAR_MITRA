"""Argon2id hashing for officer passwords and the backup PIN (argon2-cffi, RFC 9106 defaults)."""
from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # Argon2id
# Used when the username does not exist, so a wrong username takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_secret(secret: str) -> str:
    return _hasher.hash(secret)


def verify_secret(stored_hash: str | None, secret: str) -> bool:
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, secret) and stored_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


def check_password_strength(password: str) -> None:
    """ASVS: at least 12 characters, no upper limit below 64, no composition rules."""
    if len(password) < 12:
        raise ValueError("password must be at least 12 characters")
    if len(password) > 128:
        raise ValueError("password must be at most 128 characters")
