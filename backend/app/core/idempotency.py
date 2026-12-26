"""Idempotency keys so retries and double-clicks are safe.

The client sends an Idempotency-Key header. The first request runs and its response is stored
in the SAME transaction as the change. A repeat with the same key returns the stored response;
a repeat with the same key but a different body is refused.
"""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import IdempotencyKey


def request_hash(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def validate_key(key: str | None) -> str | None:
    if key is None:
        return None
    if not (8 <= len(key) <= 100) or not key.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Idempotency-Key must be 8-100 letters, digits, - or _")
    return key


async def lookup(db: AsyncSession, key: str | None, scope: str, req_hash: str) -> IdempotencyKey | None:
    if key is None:
        return None
    stored = await db.get(IdempotencyKey, f"{scope}:{key}")
    if stored is not None and stored.request_hash != req_hash:
        raise HTTPException(status_code=422, detail="Idempotency-Key was already used with a different request")
    return stored


def remember(db: AsyncSession, key: str | None, scope: str, req_hash: str, status: int, body: dict) -> None:
    """Call inside the transaction that makes the change."""
    if key is not None:
        db.add(IdempotencyKey(key=f"{scope}:{key}", scope=scope, request_hash=req_hash,
                              response_status=status, response_body=body))
