"""Extension 06 live test: several reports of one problem vs separate incidents months apart (official history).

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_recurring.py -q
"""
import uuid

import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def test_three_reports_today_are_one_incident_not_a_recurring_problem():
    place = f"Ward {uuid.uuid4().hex[:5]}"
    ids = [new_complaint(category_id="C004", taluka="Degloor", locality=place,
                         complaint_text=f"Water supply irregular in {place}, report {n}.")["grievance_id"]
           for n in range(3)]
    r = client.get("/insights/recurring", params={"taluka": "Degloor"}, headers=h(login("officer.water")))
    assert r.status_code == 200, r.text
    data = r.json()
    single = [s for s in data["one_incident_many_reports"] if s["place"].startswith(place)]
    assert single and sorted(single[0]["incident"]["case_ids"]) == sorted(ids)
    assert "one incident" in single[0]["why_not_recurring"]
    assert not any(s["place"].startswith(place) for s in data["recurring"])


def test_separate_incidents_months_apart_cite_ids_dates_and_need_an_officer_decision():
    sup = h(login("supervisor"))
    data = client.get("/insights/recurring", headers=sup).json()
    assert data["recurring"], "the official history has problems that came back after a repair"
    spot = data["recurring"][0]
    assert len(spot["incidents"]) >= 2 and all(i["case_ids"] for i in spot["incidents"])
    assert all(i["repaired"] for i in spot["incidents"][:-1])  # each earlier incident was repaired first
    assert "GRV-" in spot["evidence"][0] and spot["uncertainty"] and spot["proposed_action"]
    # no sensitive category is ever analysed
    assert not {"C017", "C018", "C026", "C030", "C010"} & {p for s in data["recurring"] for p in s["problems"]}
    # officers decide; nothing is done automatically
    assert client.post(f"/insights/recurring/{spot['key']}/review", json={"decision": "MAYBE"},
                       headers=sup).status_code == 422
    r = client.post(f"/insights/recurring/{spot['key']}/review",
                    json={"decision": "ACCEPTED", "note": "Inspect next week"}, headers=sup)
    assert r.status_code == 200, r.text
    spots = client.get("/insights/recurring", headers=sup).json()["recurring"]
    again = next(s for s in spots if s["key"] == spot["key"])
    assert again["review"]["decision"] == "ACCEPTED"
    assert int(psql(f"SELECT count(*) FROM audit_log WHERE record_id='{spot['key']}' "
                    f"AND action='HOTSPOT_INSPECTION_ACCEPTED'")) >= 1
    assert client.get("/insights/recurring", headers=h(login("admin"))).status_code == 403
