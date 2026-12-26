"""Live tests for Step 6 + 9: AI path health, SLA alerts (demo clock), alert visibility, feature flags,
signed work orders through n8n into the department inbox.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q
"""
import time
import uuid

import pytest

from tests.scenarios.test_live_core import client, h, login, psql, wait_processed

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def mobile() -> str:
    return f"94{uuid.uuid4().int % 10**8:08d}"


def new_ticket(category: str, text: str, taluka: str = "Degloor") -> str:
    r = client.post("/grievances", json={"name": "Ops Test", "mobile": mobile(), "complaint_text": text,
                                         "category_id": category, "taluka": taluka, "confidence": 0.95,
                                         "consent": True})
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
    assert set(r.json()) == {"gpu_worker", "cpu_backup", "mode"}


def test_worker_details_need_supervisor():
    assert client.get("/worker/status").status_code == 401
    assert client.get("/worker/status", headers=h(login("officer.pwd"))).status_code == 403
    assert client.get("/worker/status", headers=h(login("supervisor"))).status_code == 200


def test_sla_warning_then_escalation_with_demo_clock():
    gid = new_ticket("C001", f"Deep pothole near {uuid.uuid4().hex[:6]} temple road, Degloor; bikes slipping.")
    sup = h(login("supervisor"))
    try:
        set_clock(5 * 24 * 0.8)  # C001 SLA = 5 days -> 80% used
        assert client.post("/demo/sla-check", headers=sup, timeout=120).status_code == 200
        alerts = alerts_for("officer.pwd", gid)
        mine = [a for a in alerts if a["grievance_id"] == gid]
        assert [a["kind"] for a in mine] == ["SLA_WARNING"]
        # running again must not duplicate the alert
        client.post("/demo/sla-check", headers=sup, timeout=120)
        again = [a for a in alerts_for("officer.pwd", gid) if a["grievance_id"] == gid]
        assert len(again) == 1

        set_clock(5 * 24 + 2)  # deadline passed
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


def test_optional_email_is_checked_with_a_code_and_behind_flag():
    import re

    from tests.scenarios.test_live_core import latest_body, new_complaint

    admin = h(login("admin"))
    c = new_complaint()
    client.post("/auth/citizen/otp/request", json={"mobile": c["mobile"]})
    code = re.search(r"\b(\d{6})\b", latest_body(c["mobile"][-4:] + "@sms.mock", "otp")).group(1)
    token = client.post("/auth/citizen/otp/verify", json={"mobile": c["mobile"], "code": code}).json()["access_token"]
    email = f"citizen-{uuid.uuid4().hex[:8]}@example.org"
    assert client.post("/auth/citizen/email", json={"email": email}, headers=h(token)).status_code == 404  # flag OFF
    try:
        assert client.put("/features/citizen_email_verification", json={"enabled": True},
                          headers=admin).status_code == 200
        time.sleep(0.5)
        assert client.post("/auth/citizen/email", json={"email": email}, headers=h(token)).status_code == 202
        mail_code = re.search(r"\b(\d{6})\b", latest_body(email, "e-mail")).group(1)
        wrong = f"{(int(mail_code) + 1) % 1_000_000:06d}"
        assert client.post("/auth/citizen/email/verify", json={"code": wrong}, headers=h(token)).status_code == 422
        r = client.post("/auth/citizen/email/verify", json={"code": mail_code}, headers=h(token))
        assert r.status_code == 200 and r.json()["verified"] is True
        # the mobile login code flow is unaffected by e-mail codes (separate purpose)
        client.post("/auth/citizen/otp/request", json={"mobile": c["mobile"]})
        code2, end = code, time.time() + 15
        while code2 == code and time.time() < end:  # wait for the NEW code to arrive in the mock inbox
            time.sleep(0.5)
            code2 = re.search(r"\b(\d{6})\b", latest_body(c["mobile"][-4:] + "@sms.mock", "otp")).group(1)
        assert client.post("/auth/citizen/otp/verify", json={"mobile": c["mobile"], "code": code2}).status_code == 200
    finally:
        client.put("/features/citizen_email_verification", json={"enabled": False}, headers=admin)
