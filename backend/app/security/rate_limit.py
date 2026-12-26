"""Limits per IP, user and mobile number (fixed window, stored in Postgres so every API copy agrees)."""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def hit(db: AsyncSession, key: str, limit: int, window_seconds: int) -> bool:
    """Count one hit. Return True if still within the limit. Uses its own short transaction."""
    now = datetime.now(UTC).timestamp()
    window_start = datetime.fromtimestamp(now - (now % window_seconds), UTC)
    count = await db.scalar(
        text(
            "INSERT INTO rate_limit_counters (key, window_start, count) VALUES (:k, :w, 1) "
            "ON CONFLICT (key, window_start) DO UPDATE SET count = rate_limit_counters.count + 1 "
            "RETURNING count"
        ),
        {"k": key, "w": window_start},
    )
    await db.commit()
    return (count or 0) <= limit


async def enforce(db: AsyncSession, key: str, limit: int, window_seconds: int) -> None:
    if not await hit(db, key, limit, window_seconds):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait and try again.",
                            headers={"Retry-After": str(window_seconds)})


def client_ip(request: Request) -> str:
    """Caddy sets X-Forwarded-For; uvicorn --proxy-headers already applies it to request.client."""
    return request.client.host if request.client else "unknown"


async def cleanup(db: AsyncSession, older_than_seconds: int = 86400) -> None:
    await db.execute(
        text("DELETE FROM rate_limit_counters WHERE window_start < now() - make_interval(secs => :s)"),
        {"s": older_than_seconds},
    )
    await db.commit()
