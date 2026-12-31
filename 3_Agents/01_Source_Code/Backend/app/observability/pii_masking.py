"""Removes or masks personal data before telemetry is sent (applied to every Langfuse input/output)."""
from __future__ import annotations

from typing import Any

from app.services.identity_masking import mask_text

# "text" / "complaint_text": the citizen's own words can hold names and addresses the number masking misses
DROP_KEYS = {"name", "mobile", "email", "phone", "complainant", "citizen", "pin", "token", "tracking_link", "text",
             "complaint_text"}


def mask(value: Any) -> Any:
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {k: ("[REMOVED]" if k.lower() in DROP_KEYS else mask(v)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [mask(v) for v in value]
    return value
