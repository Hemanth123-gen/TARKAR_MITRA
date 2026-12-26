"""SLA rule (warning at 75% / predicted late; breach at deadline) and the minimal webhook payload."""
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.integrations import n8n_client
from app.services.sla_service import classify

DUE = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)  # SLA 4 days -> started 27 Dec 12:00


def at(hours_after_start: float) -> datetime:
    return DUE - timedelta(days=4) + timedelta(hours=hours_after_start)


def test_no_alert_early():
    assert classify(at(24), DUE, 4, None) == (None, 0)  # 25 % used


def test_warning_at_75_percent():
    assert classify(at(72), DUE, 4, None) == ("SLA_WARNING", 0)
    assert classify(at(71), DUE, 4, None) == (None, 0)


def test_predicted_late_warns_from_half_time():
    assert classify(at(49), DUE, 4, 0.8) == ("SLA_WARNING", 0)
    assert classify(at(40), DUE, 4, 0.8) == (None, 0)  # too early even if risky
    assert classify(at(49), DUE, 4, 0.5) == (None, 0)  # not risky enough


def test_breach_and_extra_periods():
    assert classify(DUE, DUE, 4, None) == ("SLA_BREACH", 1)
    assert classify(DUE + timedelta(days=4, hours=1), DUE, 4, None) == ("SLA_BREACH", 2)


def _event(payload):
    return SimpleNamespace(payload=payload, idempotency_key="GRV-00900:v3:grievance.routed",
                           event_type="grievance.routed", created_at=DUE)


def test_webhook_payload_has_no_complaint_or_citizen_data():
    g = SimpleNamespace(category_id="C010", department_id="D005", priority="HIGH", status="ROUTED",
                        escalation_level=0, sla_due_at=DUE, sensitive=True, taluka="Degloor",
                        complaint_text="Live wire near my house, call 9876543210", citizen_id="x")
    body = n8n_client.body_for(_event({"grievance_id": "GRV-00900", "department_id": "D005"}), g)
    doc = json.loads(body)
    text = body.decode()
    assert "Live wire" not in text and "9876543210" not in text and "citizen" not in text
    assert doc["data"]["taluka"] is None  # sensitive: place hidden too
    assert doc["event_id"] == "GRV-00900:v3:grievance.routed"


def test_webhook_body_is_compact_json_for_n8n_signature():
    g = SimpleNamespace(category_id="C001", department_id="D001", priority="MEDIUM", status="ROUTED",
                        escalation_level=0, sla_due_at=DUE, sensitive=False, taluka="देगलूर")
    body = n8n_client.body_for(_event({"grievance_id": "GRV-00901"}), g)
    # same bytes JavaScript's JSON.stringify(JSON.parse(body)) would produce: no spaces, raw unicode
    assert b", " not in body and b": " not in body and "देगलूर".encode() in body
