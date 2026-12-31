"""A4 live test: a rule update that ADDS an officer review moves open cases to HUMAN_REVIEW once.

The update is the V4 files plus local rule rows "C004 in taluka T needs review" (one more taluka on every run, so
it can be run again on the same database). It is activated on the TEST stack only.
  - an ASSIGNED case in T  -> HUMAN_REVIEW through the normal status path (same ID, first date unchanged, history)
  - an IN_PROGRESS case    -> keeps working; the department gets a POLICY_REVIEW alert (team decision)
  - uploading the same update again changes nothing

Named "zzz" so it runs after test_live_zz_policy (V4). Never run against the live website.
Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_zzz_policy_review.py -q
"""
import base64
import time
import uuid

import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql
from tests.scenarios.test_live_zz_policy import FILES, UPD, activate, active

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
# talukas without a C004 rule in V4 (V4 has Ardhapur, Dharmabad, Kinwat, Mukhed)
TALUKAS = ["Degloor", "Loha", "Bhokar", "Biloli", "Hadgaon", "Himayatnagar", "Kandhar", "Mahur", "Mudkhed",
           "Naigaon", "Umri", "Nanded"]


def next_update() -> tuple[str, str, dict[str, str]]:
    n = int(active()[1:])
    k = max(0, n - 4)
    rows = "".join(f"C004,{t},D002,2,True\n" for t in TALUKAS[:k + 1])
    out = {name: base64.b64encode((UPD / "V4" / name).read_bytes()).decode() for name in FILES}
    rules = (UPD / "V4" / "local_rules.csv").read_bytes().decode("utf-8-sig").rstrip("\n") + "\n" + rows
    out["local_rules.csv"] = base64.b64encode(rules.encode()).decode()
    return f"V{max(n, 4) + 1}", TALUKAS[k], out


def assigned_case(taluka: str) -> str:
    text = f"Water supply has been irregular for two weeks near {uuid.uuid4().hex[:6]} lane."
    gid = new_complaint(category_id="C004", taluka=taluka, complaint_text=text)["grievance_id"]
    end = time.time() + 20
    while psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") != "ASSIGNED" and time.time() < end:
        time.sleep(0.5)
    assert psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") == "ASSIGNED"
    return gid


def test_rule_update_adding_review_moves_open_cases_once():
    version, taluka, update = next_update()
    waiting, working = assigned_case(taluka), assigned_case(taluka)
    r = client.patch(f"/grievances/{working}/status", json={"to_status": "IN_PROGRESS", "reason": "Work started"},
                     headers=h(login("officer.water")))
    assert r.status_code == 200, r.text
    first = psql(f"SELECT created_at FROM grievances WHERE grievance_id='{waiting}'")

    out = activate(version, update)
    assert out["outcome"] == "ACTIVATED", out
    assert out["summary"]["cases_to_review"] >= 2

    # not started yet -> HUMAN_REVIEW through the normal path: same ID, first date kept, one history row
    assert psql(f"SELECT status FROM grievances WHERE grievance_id='{waiting}'") == "HUMAN_REVIEW"
    assert psql(f"SELECT created_at FROM grievances WHERE grievance_id='{waiting}'") == first
    moves = (f"SELECT count(*) FROM grievance_status_history WHERE grievance_id='{waiting}' "
             f"AND to_status='HUMAN_REVIEW' AND actor_type='AI_SYSTEM'")
    assert psql(moves) == "1"
    # already being worked on -> keeps working, the department is alerted
    assert psql(f"SELECT status FROM grievances WHERE grievance_id='{working}'") == "IN_PROGRESS"
    alerts = client.get("/alerts", params={"grievance_id": working, "open_only": False},
                        headers=h(login("officer.water"))).json()
    assert [a["kind"] for a in alerts if a["grievance_id"] == working and a["kind"] == "POLICY_REVIEW"] == \
        ["POLICY_REVIEW"]

    # the same update again: nothing changes
    assert activate(version, update)["outcome"] == "ALREADY_ACTIVE"
    assert psql(moves) == "1"
    assert psql(f"SELECT count(*) FROM alerts WHERE grievance_id='{working}' AND kind='POLICY_REVIEW'") == "1"
