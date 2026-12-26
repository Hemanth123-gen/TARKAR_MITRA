"""Removes or masks personal data before telemetry is sent (applied to every Langfuse input/output)."""
from __future__ import annotations

from typing import Any

from app.services.identity_masking import mask_text

DROP_KEYS = {"name", "mobile", "email", "phone", "complainant", "citizen", "pin", "token", "tracking_link"}


def mask(value: Any) -> Any:
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {k: ("[REMOVED]" if k.lower() in DROP_KEYS else mask(v)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [mask(v) for v in value]
    return value
