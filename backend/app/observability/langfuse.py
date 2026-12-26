"""Initialises the Langfuse client. Tracing is OFF unless both keys are set.

Every input/output passes through pii_masking (the mask hook), so no personal data leaves the server.
"""
from __future__ import annotations

import logging
from functools import lru_cache

from app.config import get_settings
from app.observability.pii_masking import mask

log = logging.getLogger(__name__)


def enabled() -> bool:
    s = get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)


@lru_cache
def client():
    """Return the Langfuse client, or None when tracing is off."""
    if not enabled():
        return None
    from langfuse import Langfuse

    s = get_settings()
    log.info("Langfuse tracing on (%s), masked data only", s.langfuse_base_url)
    return Langfuse(public_key=s.langfuse_public_key, secret_key=s.langfuse_secret_key, base_url=s.langfuse_base_url,
                    environment=s.environment, mask=lambda *, data, **_: mask(data))


def flush() -> None:
    c = client()
    if c is not None:
        c.flush()
