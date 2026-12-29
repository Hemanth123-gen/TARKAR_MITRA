"""Extension 03 live test: a burst pipe damaged a road and a streetlight.

Water repairs the pipe; Electricity inspects the light in parallel; road repair must wait for the pipe.
An unchanged task sent A -> B -> A is stopped and the senior officer takes it. The complaint stays open until all
required tasks are done.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_tasks.py -q
"""
import time
import uuid

import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def post(user: str, path: str, body: dict | None = None):
    return client.post(path, json=body or {}, headers=h(login(user)))


def tasks_of(gid: str, user: str = "officer.water") -> dict:
    r = client.get(f"/tasks/cases/{gid}", headers=h(login(user)))
    assert r.status_code == 200, r.text
    return r.json()


def by_no(gid: str) -> dict[int, dict]:
    return {t["task_no"]: t for t in tasks_of(gid)["tasks"]}


def assigned_case() -> str:
    c = new_complaint(category_id="C004", taluka="Degloor",
                      complaint_text=f"Water supply has been irregular for two weeks near {uuid.uuid4().hex[:6]} lane.")
    gid = c["grievance_id"]
    end = time.time() + 20
    while psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") != "ASSIGNED" and time.time() < end:
        time.sleep(0.5)
    assert psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") == "ASSIGNED"
    return gid


def test_burst_pipe_road_waits_light_in_parallel_and_loop_goes_to_senior_officer():
    gid = assigned_case()
    # another department cannot add tasks to the water complaint (OPA takrar.tasks)
    assert post("officer.pwd", f"/tasks/cases/{gid}", {"tasks": [
        {"title": "x" * 5, "department_id": "D001", "due_hours": 24}]}).status_code == 403
    r = post("officer.water", f"/tasks/cases/{gid}", {"tasks": [
        {"title": "Repair the burst pipe", "department_id": "D002", "due_hours": 24},
        {"title": "Inspect the damaged streetlight", "department_id": "D005", "due_hours": 48},
        {"title": "Repair the road surface", "department_id": "D001", "due_hours": 72, "depends_on": [1]},
    ]})
    assert r.status_code == 201, r.text
    t = by_no(gid)
    assert [t[n]["state"] for n in (1, 2, 3)] == ["READY", "READY", "WAITING"]
    assert t[3]["waiting_for"] == [1]
    # road repair is blocked until the pipe is fixed
    r = post("officer.pwd", f"/tasks/{t[3]['id']}/start")
    assert r.status_code == 409 and "K-MUST-WAIT" in r.json()["detail"]["rules"]
    # the light can be inspected in parallel; the pipe is being repaired
    assert post("officer.electricity", f"/tasks/{t[2]['id']}/start").status_code == 200
    assert post("officer.water", f"/tasks/{t[1]['id']}/start").status_code == 200
    # the complaint cannot be marked resolved while tasks are open
    water = h(login("officer.water"))
    client.patch(f"/grievances/{gid}/status", json={"to_status": "IN_PROGRESS", "reason": "Work started"},
                 headers=water)
    r = client.patch(f"/grievances/{gid}/status", json={"to_status": "RESOLVED", "reason": "All done"},
                     headers=water)
    assert r.status_code == 409 and "K-TASKS-OPEN" in r.json()["detail"]["rules"]
    # pipe fixed -> road can start
    assert post("officer.water", f"/tasks/{t[1]['id']}/done", {"note": "Pipe joint replaced"}).status_code == 200
    assert by_no(gid)[3]["state"] == "READY"
    assert post("officer.pwd", f"/tasks/{t[3]['id']}/start").status_code == 200
    assert post("officer.pwd", f"/tasks/{t[3]['id']}/done").status_code == 200

    # hand-off loop: the light task goes Electricity -> PWD -> Electricity with no progress after it left
    r = post("officer.electricity", f"/tasks/{t[2]['id']}/transfer",
             {"to_department_id": "D001", "reason": "The pole is on the road, PWD should do it"})
    assert r.status_code == 200 and not r.json()["loop_stopped"]
    r = post("officer.pwd", f"/tasks/{t[2]['id']}/transfer",
             {"to_department_id": "D005", "reason": "Streetlights are electricity work"})
    assert r.status_code == 200 and r.json()["loop_stopped"], r.text
    stopped = r.json()["task"]
    assert stopped["state"] == "STOPPED" and stopped["owner"].startswith("Senior Officer")
    assert stopped["department_id"] == "D001"  # the refused transfer did not move it
    assert [x["kind"] for x in stopped["transfers"]] == ["TRANSFER", "LOOP_STOPPED"]
    # transfers are stopped for everyone until the senior officer assigns it
    r = post("officer.pwd", f"/tasks/{t[2]['id']}/transfer", {"to_department_id": "D005", "reason": "again"})
    assert r.status_code == 403 and "K-LOOP-STOPPED" in r.json()["detail"]["rules"]
    assert any(a["kind"] == "HANDOFF_LOOP" for a in client.get(
        "/alerts", params={"grievance_id": gid, "open_only": False}, headers=h(login("senior.officer"))).json())
    assert any(x["id"] == t[2]["id"] for x in client.get("/tasks/mine", headers=h(login("senior.officer"))).json())
    assert post("officer.pwd", f"/tasks/{t[2]['id']}/assign",
                {"department_id": "D005", "reason": "x" * 5}).status_code == 403
    r = post("senior.officer", f"/tasks/{t[2]['id']}/assign",
             {"department_id": "D005", "reason": "Electricity owns streetlights; PWD to give road access"})
    assert r.status_code == 200 and r.json()["state"] == "READY"
    assert post("officer.electricity", f"/tasks/{t[2]['id']}/done").status_code == 200
    # every required task is done -> now the complaint can be resolved; one ID throughout
    r = client.patch(f"/grievances/{gid}/status", json={"to_status": "RESOLVED", "reason": "All tasks done"},
                     headers=water)
    assert r.status_code == 200, r.text
    assert psql(f"SELECT count(*) FROM audit_log WHERE record_id='{gid}' AND action='HANDOFF_LOOP_STOPPED'") == "1"


def test_transfer_with_progress_is_not_a_loop():
    gid = assigned_case()
    post("officer.water", f"/tasks/cases/{gid}", {"tasks": [
        {"title": "Check the valve", "department_id": "D002", "due_hours": 24}]})
    task = by_no(gid)[1]
    assert not post("officer.water", f"/tasks/{task['id']}/transfer",
                    {"to_department_id": "D001", "reason": "Valve is under the road"}).json()["loop_stopped"]
    post("officer.pwd", f"/tasks/{task['id']}/note", {"note": "Road dug open, valve exposed"})  # real progress
    r = post("officer.pwd", f"/tasks/{task['id']}/transfer", {"to_department_id": "D002", "reason": "Valve ready"})
    assert r.status_code == 200 and not r.json()["loop_stopped"]
