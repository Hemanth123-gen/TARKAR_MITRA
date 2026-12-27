"""Live updates: who gets an event, slow browsers, and what is sent."""
from types import SimpleNamespace

import pytest

from app.agents.policy.service import PolicyDecision
from app.core import live_events as live

TICKET = {"type": "ticket", "grievance_id": "GRV-00900", "status": "ASSIGNED"}
ALERT = {"type": "alert", "grievance_id": "GRV-00900", "alert_id": 1, "kind": "SLA_WARNING", "level": 0}


def setup_ticket(monkeypatch, *, sensitive=False, view=None):
    g = SimpleNamespace(grievance_id="GRV-00900", parent_grievance_id=None, citizen_id="c1", department_id="D002",
                        sensitive=sensitive, identity_hiding=False, category_id="C004", status="ASSIGNED",
                        citizen_confirmed_resolution=False)

    class Session:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def get(self, *_): return g

    async def view_level(actor, ticket):
        if view:
            return PolicyDecision(outcome=view)
        ok = {"OFFICER": actor["department_id"] == "D002" and not sensitive, "SENSITIVE_OFFICER": sensitive}
        return PolicyDecision(outcome="FULL" if ok.get(actor["role"], True) else "NONE")

    monkeypatch.setattr(live, "get_sessionmaker", lambda: Session)
    monkeypatch.setattr(live.policy, "view_level", view_level)
    monkeypatch.setattr(live, "_subscribers", set())


async def receivers(event, **subs):
    screens = {name: live.Subscriber(**kw) for name, kw in subs.items()}
    for s in screens.values():
        live.subscribe(s)
    await live.dispatch(event)
    return {name for name, s in screens.items() if not s.queue.empty()}


SCREENS = {"water": {"role": "OFFICER", "department_id": "D002"}, "pwd": {"role": "OFFICER", "department_id": "D001"},
           "sensitive": {"role": "SENSITIVE_OFFICER"}, "supervisor": {"role": "SUPERVISOR"}, "admin": {"role": "ADMIN"},
           "owner": {"role": "CITIZEN", "citizen_id": "c1"}, "stranger": {"role": "CITIZEN", "citizen_id": "c2"},
           "link": {"role": "CITIZEN", "root_id": "GRV-00900"}, "other_link": {"role": "CITIZEN", "root_id": "GRV-1"}}


@pytest.mark.parametrize(("event", "sensitive", "expected"), [
    (TICKET, False, {"water", "supervisor", "admin", "owner", "link"}),
    (ALERT, False, {"water", "supervisor"}),
    (TICKET, True, {"sensitive", "supervisor", "admin", "owner", "link"}),
    (ALERT, True, {"sensitive", "supervisor"}),
])
@pytest.mark.asyncio
async def test_only_allowed_screens_get_the_event(monkeypatch, event, sensitive, expected):
    setup_ticket(monkeypatch, sensitive=sensitive)
    assert await receivers(event, **SCREENS) == expected


@pytest.mark.asyncio
async def test_no_staff_event_when_opa_is_down(monkeypatch):
    setup_ticket(monkeypatch, view="NONE")
    assert await receivers(TICKET, **SCREENS) == {"owner", "link"}


@pytest.mark.asyncio
async def test_slow_browser_is_told_to_reload():
    sub = live.Subscriber(role="SUPERVISOR")
    for _ in range(live.QUEUE_SIZE + 1):
        sub.push(TICKET)
    assert sub.queue.qsize() == 1 and sub.queue.get_nowait() == live.RESYNC
