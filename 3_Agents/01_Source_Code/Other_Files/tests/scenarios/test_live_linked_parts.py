"""Live: one complaint about problems for several departments -> main ticket + linked part tickets.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_linked_parts.py -q
"""
import pytest

from tests.scenarios.test_live_agents import confirm, draft
from tests.scenarios.test_live_core import client, h, login, psql, wait_processed

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")

THREE_PROBLEMS = ("In Loha town near the bus stand there is a big pothole on the main road for two weeks, "
                  "the street light on the same road has not worked for ten days, "
                  "and garbage has not been collected there for one week.")


def _multi_draft() -> dict:
    """The LLM decides; retry once with the same clear text if it returned a single problem."""
    for _ in range(2):
        d = draft(THREE_PROBLEMS)
        if not d["ai_available"]:  # e.g. GitHub CI has no LLM: splitting needs the AI, so skip honestly
            pytest.skip("no LLM available: the Intake agent cannot split complaints without it")
        if d["other_issues"]:
            return d
    pytest.fail("the Intake agent did not find the other problems in a clear 3-problem complaint")


def test_draft_lists_other_departments():
    d = _multi_draft()
    assert 1 <= len(d["other_issues"]) <= 2
    ids = [d["category_id"], *(o["category_id"] for o in d["other_issues"])]
    assert len(set(ids)) == len(ids)  # never the same category twice
    for o in d["other_issues"]:
        assert o["department"] and o["summary"]


def test_confirm_creates_linked_tickets_each_with_own_department():
    d = _multi_draft()
    r = confirm(d)
    assert r.status_code == 201, r.text
    out = r.json()
    main, parts = out["grievance_id"], out["linked_parts"]
    assert len(parts) == len(d["other_issues"])
    assert "linked tickets" in out["message"]
    for p in parts:
        assert p["tracking_link"] and p["department"]
        assert psql(f"SELECT parent_grievance_id FROM grievances WHERE grievance_id = '{p['grievance_id']}'") == main
        assert wait_processed(p["grievance_id"], timeout=180) in ("ROUTED", "ASSIGNED", "HUMAN_REVIEW")
    ids = "','".join([main, *(p["grievance_id"] for p in parts)])
    depts = psql(f"SELECT count(DISTINCT department_id) FROM grievances WHERE grievance_id IN ('{ids}')")
    assert int(depts) == 1 + len(parts)  # every part went to a different department
    # the citizen's tracking page of the main ticket shows every part + overall progress
    token = out["tracking_link"].rsplit("/", 1)[1]
    view = client.get(f"/status/track/{token}").json()
    assert {x["grievance_id"] for x in view["linked_tickets"]} == {p["grievance_id"] for p in parts}
    assert view["overall_progress"].endswith(f"of {1 + len(parts)} parts resolved")
    # a part's page shows the main ticket too
    ptoken = parts[0]["tracking_link"].rsplit("/", 1)[1]
    pview = client.get(f"/status/track/{ptoken}").json()
    assert any(x["grievance_id"] == main and x["is_main"] for x in pview["linked_tickets"])
    # staff see the link (supervisor of the main ticket)
    staff = client.get(f"/grievances/{main}", headers=h(login("supervisor"))).json()
    assert set(staff["linked_ticket_ids"]) == {p["grievance_id"] for p in parts}


def test_citizen_can_drop_the_other_problems():
    d = _multi_draft()
    r = confirm(d, keep_other_issues=[])
    assert r.status_code == 201, r.text
    assert r.json()["linked_parts"] == []
    gid = r.json()["grievance_id"]
    assert psql(f"SELECT count(*) FROM grievances WHERE parent_grievance_id = '{gid}'") == "0"


def test_keep_list_must_come_from_the_draft():
    d = _multi_draft()
    shown = {o["category_id"] for o in d["other_issues"]}
    bad = next(f"C{n:03d}" for n in range(1, 31) if f"C{n:03d}" not in shown | {d["category_id"]})
    r = confirm(d, keep_other_issues=[bad])
    assert r.status_code == 422
