"""2-step login codes (TOTP, RFC 6238) for officers and admins. Each code works only once."""
from __future__ import annotations

import time

import pyotp

ISSUER = "Takrar Mitra"
STEP_SECONDS = 30


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=ISSUER)


def verify_code(secret: str, code: str, last_used_step: int | None, now: float | None = None) -> int | None:
    """Return the matched time step if the code is valid and not reused, else None.

    Accepts the current step and one step either side (clock drift up to 30 s).
    """
    if not (code.isdigit() and len(code) == 6):
        return None
    now = time.time() if now is None else now
    totp = pyotp.TOTP(secret)
    current = int(now // STEP_SECONDS)
    for step in (current - 1, current, current + 1):
        if totp.at(step * STEP_SECONDS) == code:
            if last_used_step is not None and step <= last_used_step:
                return None  # replay of an already-used code
            return step
    return None
