"""Secret tracking links: random 128-bit token, shows status only, expires after closure."""
from __future__ import annotations

import hashlib
import secrets

from app.config import get_settings


def new_token() -> tuple[str, str]:
    """Return (token for the citizen's link, SHA-256 hash stored in the database)."""
    token = secrets.token_urlsafe(16)  # 16 bytes = 128 bits of randomness
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_for(token: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/t/{token}"
