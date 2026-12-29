"""Live checks: bottleneck insights, staff hotspot map, and live screen updates on the running stack."""
import json
import os
import queue
import threading
import time

import httpx
import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql

pytestmark = pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="live stack tests: set LIVE=1")


class Screen:
    """An open browser tab: collects events from the stream in the background."""

    def __init__(self, path: str, headers: dict):
        self.events: queue.Queue = queue.Queue()
        self.http = httpx.Client(base_url=client.base_url, verify=False, timeout=30)  # local self-signed cert
        self.path, self.headers = path, headers
        threading.Thread(target=self._read, daemon=True).start()
        assert self.wait("ready"), f"{path}: stream did not open"

    def _read(self):
        try:
            with self.http.stream("GET", self.path, headers=self.headers) as r:
                self.content_type = r.headers["content-type"]
                for line in r.iter_lines():
                    if line.startswith("data: "):
                        self.events.put(json.loads(line[6:]))
        except httpx.HTTPError:
            pass  # closed by the test

    def wait(self, kind: str, timeout: float = 10, **match) -> dict | None:
        end = time.time() + timeout
        while (left := end - time.time()) > 0:
            try:
                e = self.events.get(timeout=left)
            except queue.Empty:
                return None
            if e["type"] == kind and all(e.get(k) == v for k, v in match.items()):
                return e
        return None

    def drain(self) -> list[dict]:
        out = []
        while not self.events.empty():
            out.append(self.events.get_nowait())
        return out


def test_bottlenecks_are_for_the_supervisor_only():
    assert client.get("/insights/bottlenecks").status_code == 401
    for user in ("officer.water", "admin"):
        assert client.get("/insights/bottlenecks", headers=h(login(user))).status_code == 403


def test_bottleneck_numbers_match_the_database():
    new_complaint(category_id="C019", taluka="Kinwat",
                  complaint_text="My pension application has been waiting for months.")
    body = client.get("/insights/bottlenecks", headers=h(login("supervisor"))).json()
    is_open = "status NOT IN ('RESOLVED','CLOSED')"
    assert body["summary"]["open"] == int(psql(f"SELECT count(*) FROM grievances WHERE {is_open} AND NOT sensitive"))
    assert body["summary"]["sensitive_open"] == int(
        psql(f"SELECT count(*) FROM grievances WHERE {is_open} AND sensitive"))
    assert sum(d["open"] for d in body["departments"]) == body["summary"]["open"]
    # every department without an officer is marked NO_OFFICER (since 29 Dec every ordinary department has a demo
    # officer, so the list may be empty)
    assert all(d["main_cause"] == "NO_OFFICER" for d in body["departments"] if not d["has_officer"])
    assert sum(d["finished"] for d in body["past_cases"]["departments"]) == int(
        psql("SELECT count(*) FROM grievance_history WHERE resolution_date IS NOT NULL AND NOT sensitive"))


def test_hotspots_follow_the_role():
    new_complaint(category_id="C004", taluka="Biloli", complaint_text="No water in our ward for the last three days.")
    assert client.get("/insights/hotspots").status_code == 401
    everyone = client.get("/insights/hotspots", headers=h(login("supervisor"))).json()["spots"]
    water = client.get("/insights/hotspots", headers=h(login("officer.water"))).json()["spots"]
    admin = client.get("/insights/hotspots", headers=h(login("admin"))).json()["spots"]
    biloli = next(s for s in water if s["taluka"] == "Biloli")
    assert (biloli["lat"], biloli["lng"]) == (18.77, 77.73)
    assert sum(s["open"] for s in water) == int(psql(
        "SELECT count(*) FROM grievances WHERE department_id = 'D002' AND NOT sensitive AND taluka IS NOT NULL "
        "AND status NOT IN ('RESOLVED','CLOSED')"))
    assert sum(s["open"] for s in water) <= sum(s["open"] for s in everyone)
    assert all(p["open"] >= 3 for s in admin for p in s["top_problems"])


def test_screens_update_live_and_only_for_allowed_people():
    assert client.get("/events").status_code == 401
    assert client.get("/events/track").status_code == 401
    assert client.get("/events/track", headers={"X-Tracking-Token": "x" * 32}).status_code == 404
    supervisor = Screen("/events", h(login("supervisor")))
    water, works = Screen("/events", h(login("officer.water"))), Screen("/events", h(login("officer.pwd")))
    assert supervisor.content_type.startswith("text/event-stream")

    # text and category must agree: "pipeline broken" is C003, and the past-case check would (rightly) send a C004
    # ticket with that text to human review instead of assigning it
    c = new_complaint(category_id="C004", taluka="Biloli",
                      complaint_text="Water supply is irregular in our ward near the market for a week.")
    gid = c["grievance_id"]
    citizen = Screen("/events/track", {"X-Tracking-Token": c["tracking_link"].rsplit("/", 1)[1]})
    assert supervisor.wait("ticket", grievance_id=gid, status="ASSIGNED")
    assert water.wait("ticket", grievance_id=gid, status="ASSIGNED")

    r = client.patch(f"/grievances/{gid}/status", headers=h(login("officer.water")),
                     json={"to_status": "IN_PROGRESS", "reason": "Team sent to the place"})
    assert r.status_code == 200, r.text
    started = time.time()
    assert citizen.wait("ticket", grievance_id=gid, status="IN_PROGRESS")
    assert time.time() - started < 3
    assert water.wait("ticket", grievance_id=gid, status="IN_PROGRESS")
    assert not [e for e in works.drain() if e.get("grievance_id") == gid]  # another department hears nothing


def test_sensitive_ticket_never_reaches_a_duty_officer_screen():
    works, special = Screen("/events", h(login("officer.pwd"))), Screen("/events", h(login("officer.sensitive")))
    c = new_complaint(category_id="C010", complaint_text="A live wire is hanging near the school gate.")
    assert special.wait("ticket", grievance_id=c["grievance_id"], status="HUMAN_REVIEW")
    assert not [e for e in works.drain() if e.get("grievance_id") == c["grievance_id"]]


def test_deadline_alert_appears_live_for_the_department_but_not_for_admin():
    sup = h(login("supervisor"))
    water, admin = Screen("/events", h(login("officer.water"))), Screen("/events", h(login("admin")))
    gid = new_complaint(category_id="C004", taluka="Umri", complaint_text="No water in our lane since Monday.")[
        "grievance_id"]
    try:
        assert client.put("/demo/clock", headers=sup, json={"offset_hours": 24 * 4}).status_code == 200  # 80% of 5 days
        assert client.post("/demo/sla-check", headers=sup).status_code == 200
        assert water.wait("alert", grievance_id=gid)["kind"] == "SLA_WARNING"
        assert not [e for e in admin.drain() if e["type"] == "alert"]
    finally:
        client.put("/demo/clock", headers=sup, json={"offset_hours": 0})
