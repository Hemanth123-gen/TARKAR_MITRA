"""Communicates with the Open Policy Agent service.

Returns None on ANY problem (timeout, error, undefined result). Callers must treat None as
"not allowed" / HUMAN_REVIEW. That is the fail-closed rule from the plan.
One shared keep-alive connection pool keeps each decision in the 1-5 ms range.
"""
from __future__ import annotations

import logging
from contextvars import ContextVar

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None
# Failure test (Trust & Scale Centre button 5): OPA "down" for ONE request only, to prove fail-closed.
simulate_down: ContextVar[bool] = ContextVar("simulate_opa_down", default=False)


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        settings = get_settings()
        _client = httpx.AsyncClient(
            base_url=settings.opa_url,
            timeout=settings.opa_timeout_seconds,
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
        )
    return _client


async def close() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def evaluate(package: str, payload: dict) -> dict | None:
    """Evaluate data.<package>.result, e.g. package='takrar/route'."""
    if simulate_down.get():
        log.warning("OPA simulated down for %s (failure test)", package)
        return None
    try:
        response = await _get_client().post(f"/v1/data/{package}/result", json={"input": payload})
        response.raise_for_status()
        result = response.json().get("result")
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("OPA unavailable for %s: %s", package, type(exc).__name__)
        return None
    if not isinstance(result, dict):
        log.warning("OPA returned no result for %s (policy or data missing)", package)
        return None
    return result


async def put_data(path: str, value) -> bool:
    """Write runtime data into OPA (used for feature flags). False on any problem."""
    try:
        response = await _get_client().put(f"/v1/data/{path}", json=value)
        response.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        log.warning("OPA data update failed for %s: %s", path, type(exc).__name__)
        return False
