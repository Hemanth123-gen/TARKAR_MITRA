"""Extension 05 live test: poor connectivity and silent citizens (demo clock).

- the same confirmed letter sent again (connection dropped, device retries) -> one complaint, one reference number
- a citizen who never answers "is it fixed?" gets spaced reminders (at most 2), the case is never closed
- an urgent case with a silent citizen is flagged for a person (CITIZEN_SILENT alert), still not closed

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_followup.py -q
"""
import time
import uuid

import pytest

from tests.scenarios.test_live_core import citizen_token, client, h, login, mailpit_messages, new_complaint, psql
from tests.scenarios.test_live_ops import set_clock

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
HOURS = 48  # app.followup.service.REMIND_EVERY_H


def test_retry_of_the_same_letter_gives_one_complaint_and_one_number():
    mobile = f"91{uuid.uuid4().int % 10**8:08d}"
    me = h(citizen_token(mobile))
    words = f"Garbage not collected for a week near {uuid.uuid4().hex[:6]} chowk, Degloor. It smells."
    r = client.post("/grievances/draft", json={"text": words, "language": "en"}, headers=me, timeout=120)
    assert r.status_code == 200, r.text
    body = {"name": "Retry Test", "mobile": mobile, "consent": True, "email": "citizen.test@example.com",
            "category_id": "C006", "taluka": "Degloor"}
    url = f"/grievances/draft/{r.json()['draft_id']}/confirm"
    first = client.post(url, json=body, headers=me, timeout=120)
    assert first.status_code == 201, first.text
    again = client.post(url, json=body, headers=me, timeout=120)  # the answer was lost; the phone sends it again
    assert again.status_code == 201, again.text
    assert again.json()["grievance_id"] == first.json()["grievance_id"]
    assert psql(f"SELECT count(*) FROM grievances WHERE complaint_text = '{words}'") == "1"
    # someone else cannot replay another citizen's letter
    other = client.post(url, json=body, headers=h(citizen_token(f"90{uuid.uuid4().int % 10**8:08d}")), timeout=60)
    assert other.status_code == 409


def resolve(gid: str, officer: str) -> None:
    for to in ("IN_PROGRESS", "RESOLVED"):
        r = client.patch(f"/grievances/{gid}/status", json={"to_status": to, "reason": f"Moved to {to}"},
                         headers=h(login(officer)))
        assert r.status_code == 200, r.text


def reminders(gid: str) -> list[dict]:
    return client.get(f"/escalations/cases/{gid}", headers=h(login("supervisor"))).json()["reminders"]


def check_at(hours: float) -> None:
    set_clock(hours)
    assert client.post("/demo/sla-check", headers=h(login("supervisor")), timeout=300).status_code == 200


def test_silent_citizen_gets_two_reminders_and_the_case_is_never_closed():
    c = new_complaint(category_id="C004", taluka="Degloor",
                      complaint_text=f"Water supply irregular near {uuid.uuid4().hex[:6]} school road.")
    gid = c["grievance_id"]
    resolve(gid, "officer.water")
    try:
        check_at(HOURS - 2)
        assert reminders(gid) == []
        check_at(HOURS + 1)
        assert [r["number"] for r in reminders(gid)] == [1]
        check_at(HOURS + 2)  # running again does not send it twice
        assert len(reminders(gid)) == 1
        end = time.time() + 30  # the e-mail leaves through the outbox a moment later
        while not any("Reminder" in m["subject"] for m in mailpit_messages(c["email"], 0)) and time.time() < end:
            time.sleep(1)
        assert any("Reminder" in m["subject"] for m in mailpit_messages(c["email"], 0))
        check_at(HOURS * 2 + 1)
        assert [r["number"] for r in reminders(gid)] == [1, 2]
        check_at(HOURS * 6)  # weeks of silence: no third reminder, not closed, not flagged (not urgent)
        assert len(reminders(gid)) == 2
        assert psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") == "RESOLVED"
        assert psql(f"SELECT count(*) FROM alerts WHERE grievance_id='{gid}' AND kind='CITIZEN_SILENT'") == "0"
    finally:
        set_clock(0)


def test_urgent_silent_case_is_flagged_for_a_person():
    c = new_complaint(category_id="C004", taluka="Degloor", severity=5, urgency=5, people_affected=400,
                      vulnerability=True,
                      complaint_text=f"No drinking water for a week near {uuid.uuid4().hex[:6]} hospital, patients.")
    gid = c["grievance_id"]
    resolve(gid, "officer.water")
    try:
        for hours in (HOURS + 1, HOURS * 2 + 1, HOURS * 3 + 1):
            check_at(hours)
        alerts = [a for a in client.get("/alerts", params={"grievance_id": gid, "open_only": False},
                                        headers=h(login("officer.water"))).json() if a["grievance_id"] == gid]
        assert [a["kind"] for a in alerts if a["kind"] == "CITIZEN_SILENT"] == ["CITIZEN_SILENT"]
        assert client.get(f"/escalations/cases/{gid}", headers=h(login("supervisor"))).json()["citizen_silent"]
        assert psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") == "RESOLVED"
        assert psql(f"SELECT count(*) FROM audit_log WHERE record_id='{gid}' "
                    f"AND action='SILENT_CITIZEN_FLAGGED'") == "1"
    finally:
        set_clock(0)
