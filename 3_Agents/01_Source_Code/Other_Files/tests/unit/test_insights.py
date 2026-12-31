"""Bottleneck rules for the supervisor and the map positions (plain code, no database)."""
from collections import Counter
from datetime import UTC, datetime, timedelta

from app.core.talukas import CENTRES, TALUKAS
from app.services.insights_service import CAUSE_TEXT, OpenTicket, deadline_state, main_cause, summarise

NOW = datetime(2026, 12, 29, 12, tzinfo=UTC)
NAMES = {"D001": "Public Works", "D002": "Water Supply", "D003": "Sanitation"}


def ticket(dept="D001", status="ASSIGNED", due_hours=48.0, waited=10.0, **over):
    return OpenTicket(**{"department_id": dept, "taluka": "Biloli", "status": status,
                         "due": NOW + timedelta(hours=due_hours), "sla_days": 4,
                         "since": NOW - timedelta(hours=waited), **over})


def test_deadline_state_uses_the_75_percent_rule():
    assert deadline_state(NOW, NOW + timedelta(hours=25), 4) == "ok"     # 4 days = 96 h; the last 24 h are "near"
    assert deadline_state(NOW, NOW + timedelta(hours=24), 4) == "near"
    assert deadline_state(NOW, NOW, 4) == "late"
    assert deadline_state(NOW, None, 4) == "ok"


def test_main_cause_names_the_stage_where_most_tickets_wait():
    assert main_cause(Counter(HUMAN_REVIEW=3, ASSIGNED=1), True, 1, 0) == "WAITING_FOR_REVIEW"
    assert main_cause(Counter(ROUTED=2, REOPENED=1), True, 1, 0) == "WAITING_FOR_OFFICER"
    assert main_cause(Counter(ASSIGNED=3, IN_PROGRESS=1), True, 0, 1) == "NOT_STARTED"
    assert main_cause(Counter(IN_PROGRESS=3), True, 1, 0) == "WORK_IS_SLOW"
    assert main_cause(Counter(ASSIGNED=1, IN_PROGRESS=1), True, 1, 0) == "MIXED"
    assert main_cause(Counter(ROUTED=1), False, 0, 0) == "NO_OFFICER"    # stuck even before it is late
    assert main_cause(Counter(ASSIGNED=5), True, 0, 0) is None           # nothing late or near: no bottleneck


def test_worst_department_comes_first_with_its_reason():
    out = summarise([ticket(due_hours=60), ticket(dept="D002", due_hours=-5, escalation_level=1),
                     ticket(dept="D002", due_hours=5), ticket(dept="D003", status="ROUTED")],
                    NOW, NAMES, {"D001", "D002"})
    assert [d["department_id"] for d in out["departments"]] == ["D002", "D003", "D001"]
    water, sanitation, works = out["departments"]
    assert (water["open"], water["late"], water["near_deadline"], water["escalated"]) == (2, 1, 1, 1)
    assert water["main_cause"] == "NOT_STARTED" and water["average_wait_hours"] == 10.0
    assert sanitation["main_cause_text"] == CAUSE_TEXT["NO_OFFICER"]
    assert works["main_cause"] is None
    assert out["summary"]["open"] == 4 and out["talukas"][0] == {"taluka": "Biloli", "open": 4, "late": 1,
                                                                 "near_deadline": 1}


def test_sensitive_tickets_are_only_an_overall_number():
    out = summarise([ticket(sensitive=True, due_hours=-9)], NOW, NAMES, set())
    assert out["summary"] == {"open": 0, "late": 0, "near_deadline": 0, "escalated": 0, "sensitive_open": 1}
    assert out["departments"] == out["talukas"] == out["stages"] == []


def test_every_taluka_has_a_map_position_inside_nanded_district():
    assert set(CENTRES) == set(TALUKAS)
    assert all(18.2 < lat < 20.0 and 77.0 < lng < 78.4 for lat, lng in CENTRES.values())
