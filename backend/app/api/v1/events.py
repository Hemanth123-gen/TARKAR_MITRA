"""Live updates (Server-Sent Events). The browser keeps one request open and gets a line when a ticket changes.

The login token goes in the Authorization header and the tracking token in X-Tracking-Token, never in the URL
(URLs end up in logs). So the web app reads the stream with fetch(), not with EventSource.
Events: ready | ticket {grievance_id, status} | alert {grievance_id, alert_id, kind, level} | resync | expired
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.core import live_events as live
from app.database.connection import get_sessionmaker
from app.dependencies import Credentials, current_citizen, require_roles
from app.security import rate_limit
from app.services import grievance_service as svc

router = APIRouter(prefix="/events", tags=["live updates"])
HEARTBEAT_SECONDS = 15
CITIZEN_STREAM_SECONDS = 30 * 60
STAFF = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN")


def _line(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"


async def _stream(sub: live.Subscriber, ends_at: float) -> AsyncIterator[str]:
    live.subscribe(sub)  # here, not before: a browser that leaves early then never keeps a place
    try:
        yield _line({"type": "ready"})
        while (left := ends_at - time.time()) > 0:
            try:
                yield _line(await asyncio.wait_for(sub.queue.get(), timeout=min(HEARTBEAT_SECONDS, left)))
            except TimeoutError:
                yield ": still here\n\n"  # keeps proxies from closing a quiet connection
        yield _line({"type": "expired"})  # login ended: get a new token, then connect again
    finally:
        live.unsubscribe(sub)


def _open(sub: live.Subscriber, ends_at: float) -> StreamingResponse:
    if live.is_full():
        raise HTTPException(status_code=503, detail="Live updates are busy; please refresh the page",
                            headers={"Retry-After": "30"})
    return StreamingResponse(_stream(sub, ends_at), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


# These two routes open their own short database session: the usual DbSession would stay open for the whole stream.
@router.get("")
async def staff_events(user: Annotated[dict, Depends(STAFF)]):
    """Staff screens: only tickets and alerts this role may see. Ends when the 15-minute login token ends."""
    async with get_sessionmaker()() as db:
        await rate_limit.enforce(db, f"events:user:{user['sub']}", 60, 600)
    return _open(live.Subscriber(role=user["role"], department_id=user.get("dept")), float(user["exp"]))


@router.get("/track")
async def citizen_events(request: Request, creds: Credentials,
                         x_tracking_token: Annotated[str | None, Header(min_length=16, max_length=64)] = None):
    """Citizen screens: one complaint (tracking link) or all their own (mobile OTP login)."""
    async with get_sessionmaker()() as db:
        await rate_limit.enforce(db, f"events:ip:{rate_limit.client_ip(request)}", 120, 600)
        ends_at = time.time() + CITIZEN_STREAM_SECONDS
        if x_tracking_token:
            g = await svc.grievance_by_tracking_token(db, x_tracking_token)
            if g is None:
                raise HTTPException(status_code=404, detail="Tracking link not found or expired")
            sub = live.Subscriber(role="CITIZEN", root_id=g.parent_grievance_id or g.grievance_id)
        else:
            citizen = await current_citizen(creds)
            sub, ends_at = live.Subscriber(role="CITIZEN", citizen_id=citizen["sub"]), float(citizen["exp"])
    return _open(sub, ends_at)
