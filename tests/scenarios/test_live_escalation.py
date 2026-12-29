"""Extension 07 live test: reopening and escalating missed deadlines (demo clock).

dispute -> supervisor (new deadline) -> supervisor misses it -> senior officer (new deadline) -> misses it too
-> human intervention flag. Same complaint ID throughout, original deadline kept, every step once only.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_escalation.py -q
"""
import uuid
from datetime import UTC, datetime

import pytest

from tests.scenarios.test_live_core import client, h, latest_body, login, new_complaint, psql
from tests.scenarios.test_live_ops import set_clock

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def hours_until(iso: str) -> float:
    return (datetime.fromisoformat(iso) - datetime.now(UTC)).total_seconds() / 3600


def timeline(gid: str, user: str = "supervisor") -> dict:
    r = client.get(f"/escalations/cases/{gid}", headers=h(login(user)))
    assert r.status_code == 200, r.text
    return r.json()


def mine(user: str) -> dict:
    r = client.get("/escalations/mine", headers=h(login(user)))
    assert r.status_code == 200, r.text
    return {c["grievance_id"]: c for c in r.json()}


def test_dispute_then_missed_deadlines_climb_to_human_intervention():
    c = new_complaint(category_id="C004", taluka="Degloor",
                      complaint_text=f"Water supply irregular for two weeks near {uuid.uuid4().hex[:6]} lane.")
    gid = c["grievance_id"]
    token = latest_body(c["email"], "received").split("/t/")[1].split()[0]
    water = h(login("officer.water"))
    for to in ("IN_PROGRESS", "RESOLVED"):
        r = client.patch(f"/grievances/{gid}/status", json={"to_status": to, "reason": f"Moved to {to}"},
                         headers=water)
        assert r.status_code == 200, r.text
    before = timeline(gid)
    assert before["level"] == 0 and before["steps"] == []
    original_due = before["original_due_at"]

    # 1. citizen says not fixed -> same ID reopened, moves to the supervisor with a new deadline
    r = client.post(f"/grievances/{gid}/feedback", json={"tracking_token": token, "fixed": False,
                                                         "comment": "Still no water"})
    assert r.json()["status"] == "REOPENED" and r.json()["grievance_id"] == gid
    t1 = timeline(gid)
    assert t1["level"] == 1 and "Supervisor" in t1["owner"] and not t1["needs_human"]
    assert [s["trigger"] for s in t1["steps"]] == ["DISPUTE"] and t1["original_due_at"] == original_due
    assert gid in mine("supervisor") and mine("supervisor")[gid]["mine"]
    assert gid not in mine("senior.officer")
    sup = h(login("supervisor"))
    try:
        # 2. the supervisor misses the new deadline -> senior officer, one more new deadline
        set_clock(hours_until(t1["level_due_at"]) + 1)
        assert client.post("/demo/sla-check", headers=sup, timeout=120).status_code == 200
        t2 = timeline(gid)
        assert t2["level"] == 2 and t2["owner"].startswith("Senior Officer") and not t2["needs_human"]
        assert t2["steps"][-1]["trigger"] == "DEADLINE" and t2["steps"][-1]["previous_due"] == t1["level_due_at"]
        assert mine("senior.officer")[gid]["mine"]
        # running the checker again at the same time changes nothing
        client.post("/demo/sla-check", headers=sup, timeout=120)
        assert len(timeline(gid)["steps"]) == 2

        # 3. the senior officer misses it too -> flag for human intervention (never closed)
        set_clock(hours_until(t2["level_due_at"]) + 1)
        client.post("/demo/sla-check", headers=sup, timeout=120)
        t3 = timeline(gid)
        assert t3["needs_human"] and t3["level"] == 2 and t3["steps"][-1]["human_intervention"]
        client.post("/demo/sla-check", headers=sup, timeout=120)
        assert len(timeline(gid)["steps"]) == 3
        assert psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") == "REOPENED"
        assert t3["original_due_at"] == original_due and t3["submitted_at"] == before["submitted_at"]
        assert psql(f"SELECT count(*) FROM outbox_events WHERE aggregate_id='{gid}' "
                    f"AND event_type='grievance.escalated'") == "3"
        kinds = {a["kind"] for a in client.get("/alerts", params={"grievance_id": gid, "open_only": False},
                                               headers=sup).json() if a["grievance_id"] == gid}
        assert {"ESCALATED", "HUMAN_INTERVENTION"} <= kinds
        assert psql(f"SELECT count(*) FROM audit_log WHERE record_id='{gid}' "
                    f"AND action IN ('ESCALATED','HUMAN_INTERVENTION_FLAGGED')") == "3"
    finally:
        set_clock(0)


def test_escalation_views_need_the_right_role():
    assert client.get("/escalations/mine").status_code == 401
    assert client.get("/escalations/mine", headers=h(login("officer.water"))).status_code == 403
    c = new_complaint(category_id="C004")
    assert client.get(f"/escalations/cases/{c['grievance_id']}",
                      headers=h(login("officer.pwd"))).status_code == 404  # other department
