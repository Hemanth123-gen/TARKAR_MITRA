"""Live updates for open screens: Postgres NOTIFY -> this API copy -> the browsers allowed to see the ticket.

The message only says "this ticket changed" (ID + status). The screen then loads the details through the normal
API, so every access rule still applies. For each event OPA (takrar.access) is asked once per role + department;
if OPA does not answer, nobody gets the event (fail-closed). Screens also get "resync" after a gap (database
reconnect or a slow browser): it means "reload your list".
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field

import asyncpg

from app.agents.policy import service as policy
from app.config import get_settings
from app.core import state_machine as sm
from app.database.connection import get_sessionmaker
from app.database.models import Grievance

log = logging.getLogger(__name__)
CHANNEL = "takrar_events"
QUEUE_SIZE = 100
MAX_SUBSCRIBERS = 500
RESYNC = {"type": "resync"}


@dataclass(eq=False)
class Subscriber:
    """One open screen: a staff member, or a citizen following a ticket (root_id) / their own tickets."""
    role: str
    department_id: str | None = None
    citizen_id: str | None = None
    root_id: str | None = None
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))

    def push(self, event: dict) -> None:
        if self.queue.full():  # slow browser: drop its backlog and tell it to reload instead
            while not self.queue.empty():
                self.queue.get_nowait()
            event = RESYNC
        self.queue.put_nowait(event)


_subscribers: set[Subscriber] = set()


def is_full() -> bool:
    return len(_subscribers) >= MAX_SUBSCRIBERS


def subscribe(sub: Subscriber) -> None:
    _subscribers.add(sub)


def unsubscribe(sub: Subscriber) -> None:
    _subscribers.discard(sub)


def subscriber_count() -> int:
    return len(_subscribers)


def _citizen_match(sub: Subscriber, g: Grievance) -> bool:
    if sub.root_id is not None:
        return sub.root_id == (g.parent_grievance_id or g.grievance_id)
    return sub.citizen_id is not None and sub.citizen_id == str(g.citizen_id)


async def _staff_may_see(event: dict, g: Grievance, role: str, department_id: str | None) -> bool:
    if event["type"] == "alert" and (role == "ADMIN" or (role == "SENSITIVE_OFFICER") != g.sensitive
                                     and role != "SUPERVISOR"):
        return False  # same audience as GET /alerts
    actor = sm.Actor(role=role, department_id=department_id)
    return (await policy.view_level(actor.as_opa(), sm.ticket_for_opa(g))).outcome != "NONE"


async def dispatch(event: dict) -> None:
    """Give one event to every open screen that is allowed to know about it."""
    if not _subscribers:
        return
    async with get_sessionmaker()() as db:
        g = await db.get(Grievance, event["grievance_id"])
    if g is None:
        return
    allowed: dict[tuple[str, str | None], bool] = {}
    for sub in list(_subscribers):
        if sub.role == "CITIZEN":
            ok = event["type"] == "ticket" and _citizen_match(sub, g)
        else:
            key = (sub.role, sub.department_id)
            if key not in allowed:
                allowed[key] = await _staff_may_see(event, g, *key)
            ok = allowed[key]
        if ok:
            sub.push(event)


async def _listen(stop: asyncio.Event) -> None:
    """One database connection that waits for notifications. Returns when it is lost or the API stops."""
    inbox: asyncio.Queue = asyncio.Queue()
    conn = await asyncpg.connect(get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        await conn.add_listener(CHANNEL, lambda *args: inbox.put_nowait(args[-1]))
        for sub in list(_subscribers):
            sub.push(RESYNC)  # something may have changed while we were not listening
        idle = 0
        while not stop.is_set() and not conn.is_closed():
            try:
                raw = await asyncio.wait_for(inbox.get(), timeout=1)
            except TimeoutError:
                idle += 1
                if idle % 30 == 0:
                    await conn.execute("SELECT 1")  # notices a dead connection
                continue
            try:
                await dispatch(json.loads(raw))
            except Exception:  # noqa: BLE001 - one bad event must not stop live updates
                log.exception("live event could not be delivered")
    finally:
        await conn.close(timeout=2)


async def run_forever(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await _listen(stop)
        except Exception as exc:  # noqa: BLE001 - live updates are a comfort; the API must keep working
            log.warning("live updates: database connection lost (%s); reconnecting", type(exc).__name__)
        if not stop.is_set():
            await asyncio.sleep(2)
