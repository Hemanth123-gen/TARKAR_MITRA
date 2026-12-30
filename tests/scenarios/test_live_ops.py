"""Live tests for Step 6 + 9: AI path health, SLA alerts (demo clock), alert visibility, feature flags,
signed work orders through n8n into the department inbox.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q
"""
import time
import uuid
from datetime import datetime

import pytest

from tests.scenarios.test_live_core import client, h, login, psql, wait_processed

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def mobile() -> str:
    return f"94{uuid.uuid4().int % 10**8:08d}"


def new_ticket(category: str, text: str, taluka: str = "Degloor") -> str:
    r = client.post("/grievances", json={"name": "Ops Test", "mobile": mobile(), "complaint_text": text,
                                         "category_id": category, "taluka": taluka, "confidence": 0.95,
                                         "consent": True, "email": "citizen.test@example.com"})
    assert r.status_code in (200, 201), r.text
    wait_processed(r.json()["grievance_id"])
    return r.json()["grievance_id"]


def alerts_for(user: str, gid: str) -> list[dict]:
    r = client.get("/alerts", params={"grievance_id": gid, "open_only": False}, headers=h(login(user)))
    assert r.status_code == 200, r.text
    return r.json()


def set_clock(hours: float) -> None:
    r = client.put("/demo/clock", json={"offset_hours": hours}, headers=h(login("supervisor")))
    assert r.status_code == 200, r.text


def test_ai_health_is_public_and_minimal():
    r = client.get("/health/ai")
    assert r.status_code == 200
    assert {"gpu_worker", "cpu_backup", "mode"} <= set(r.json())  # B7 added fields; the old ones stay
    assert set(r.json()) - {"gpu_worker", "cpu_backup", "mode"} <= {"cpu_backup_text", "cpu_backup_last_answer_at",
                                                                  "cpu_backup_last_answer_ms"}


def test_worker_details_need_supervisor():
    assert client.get("/worker/status").status_code == 401
    assert client.get("/worker/status", headers=h(login("officer.pwd"))).status_code == 403
    assert client.get("/worker/status", headers=h(login("supervisor"))).status_code == 200


def test_sla_warning_then_escalation_with_demo_clock():
    gid = new_ticket("C001", f"Deep pothole near {uuid.uuid4().hex[:6]} temple road, Degloor; bikes slipping.")
    sup = h(login("supervisor"))
    # the deadline comes from the active policy (V1: 5 days; a policy update / local rule can change it)
    case = client.get(f"/grievances/{gid}", headers=sup).json()
    sla_hours = (datetime.fromisoformat(case["sla_due_at"]) - datetime.fromisoformat(case["created_at"])
                 ).total_seconds() / 3600
    try:
        set_clock(sla_hours * 0.8)  # 80% of the deadline used
        assert client.post("/demo/sla-check", headers=sup, timeout=120).status_code == 200
        alerts = alerts_for("officer.pwd", gid)
        mine = [a for a in alerts if a["grievance_id"] == gid]
        assert [a["kind"] for a in mine] == ["SLA_WARNING"]
        # running again must not duplicate the alert
        client.post("/demo/sla-check", headers=sup, timeout=120)
        again = [a for a in alerts_for("officer.pwd", gid) if a["grievance_id"] == gid]
        assert len(again) == 1

        set_clock(sla_hours + 2)  # deadline passed
        client.post("/demo/sla-check", headers=sup, timeout=120)
        kinds = {a["kind"] for a in alerts_for("officer.pwd", gid)
                 if a["grievance_id"] == gid}
        assert kinds == {"SLA_WARNING", "SLA_BREACH"}
        g = client.get(f"/grievances/{gid}", headers=h(login("officer.pwd"))).json()
        assert g["escalation_level"] == 1 and g["status"] not in ("CLOSED",)  # a flag, not a status
        assert psql(f"SELECT count(*) FROM outbox_events WHERE aggregate_id='{gid}' "
                    f"AND event_type='grievance.escalated'") == "1"
        # other departments do not see it
        other = alerts_for("officer.water", gid)
        assert all(a["grievance_id"] != gid for a in other)
        # acknowledge
        alert_id = next(a["id"] for a in alerts_for("officer.pwd", gid)
                        if a["grievance_id"] == gid)
        r = client.post(f"/alerts/{alert_id}/ack", headers=h(login("officer.pwd")))
        assert r.status_code == 200 and r.json()["acknowledged_by"]
        assert client.post(f"/alerts/{alert_id}/ack", headers=h(login("officer.water"))).status_code == 404
    finally:
        set_clock(0)


def test_sensitive_alert_goes_only_to_sensitive_officer_without_details():
    gid = new_ticket("C010", f"Live wire hanging near {uuid.uuid4().hex[:6]} school gate, children at risk.")
    sup = h(login("supervisor"))
    sla_days = client.get("/categories/C010").json()["sla_days"]
    try:
        set_clock(sla_days * 24 + 1)
        client.post("/demo/sla-check", headers=sup, timeout=120)
        sens = [a for a in alerts_for("officer.sensitive", gid)
                if a["grievance_id"] == gid]
        assert sens and all(a["audience"] == "SENSITIVE_OFFICER" for a in sens)
        assert all("wire" not in a["message"].lower() and "school" not in a["message"].lower() for a in sens)
        for officer in ("officer.pwd", "officer.water", "officer.sanitation"):
            assert all(a["grievance_id"] != gid for a in alerts_for(officer, gid))
        assert client.get("/alerts", headers=h(login("admin"))).status_code == 403  # admin sees no content
    finally:
        set_clock(0)


def test_demo_clock_needs_supervisor():
    assert client.put("/demo/clock", json={"offset_hours": 1}, headers=h(login("officer.pwd"))).status_code == 403


def test_feature_flags_admin_only_and_enforced_by_opa():
    admin, sup = h(login("admin")), h(login("supervisor"))
    flags = {f["key"]: f for f in client.get("/features", headers=sup).json()}
    assert "public_hotspot_map" in flags
    assert client.put("/features/public_hotspot_map", json={"enabled": True}, headers=sup).status_code == 403
    try:
        assert client.put("/features/public_hotspot_map", json={"enabled": True}, headers=admin).status_code == 200
        time.sleep(0.5)
        assert client.get("/public/hotspots").status_code == 200
        assert client.put("/features/public_hotspot_map", json={"enabled": False}, headers=admin).status_code == 200
        time.sleep(0.5)
        assert client.get("/public/hotspots").status_code == 404  # flag off = feature gone, one click
    finally:
        client.put("/features/public_hotspot_map", json={"enabled": False}, headers=admin)
    assert client.put("/features/no_such_feature", json={"enabled": True}, headers=admin).status_code == 404


def test_routed_ticket_reaches_department_inbox_via_n8n():
    gid = new_ticket("C003", f"Garbage not collected for a week behind {uuid.uuid4().hex[:6]} market, Degloor.")
    status = client.get(f"/grievances/{gid}", headers=h(login("supervisor"))).json()["status"]
    dept = client.get("/categories/C003").json()["responsible_department_id"]
    deadline = time.time() + 30
    rows = []
    while time.time() < deadline:
        rows = [r for r in client.get(f"/webhooks/{dept}/inbox", params={"limit": 200},
                                      headers=h(login("supervisor"))).json() if r["grievance_id"] == gid]
        if rows:
            break
        time.sleep(1)
    assert rows, f"no work order for {gid} (status {status})"
    wo = rows[0]["work_order"]
    assert wo["ticket"] == gid and "complaint" not in str(wo).lower()  # minimal payload, no complaint text
    # an officer of another department cannot read this inbox
    assert client.get(f"/webhooks/{dept}/inbox", headers=h(login("officer.pwd"))).status_code == 403


def test_unsigned_work_order_rejected():
    r = client.post("/webhooks/D001", content=b'{"event_id":"x","event_type":"grievance.routed"}')
    assert r.status_code == 401
