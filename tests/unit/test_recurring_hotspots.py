"""Extension 06: several reports of one leak vs separate leaks months apart (pure rules)."""
from datetime import UTC, datetime, timedelta

from app.hotspots.recurring import Case, analyse, incidents, recurrences

NOW = datetime(2026, 12, 30, tzinfo=UTC)


def case(cid, cat, days_ago, fixed_after_days=None, locality="Shivaji Nagar", hours=0):
    at = NOW - timedelta(days=days_ago, hours=-hours)
    names = {"C003": "Pipeline leakage", "C001": "Potholes / damaged roads", "C021": "Bus stop issue"}
    return Case(cid, cat, names[cat], "Nanded", locality, at,
                at + timedelta(days=fixed_after_days) if fixed_after_days is not None else None,
                "RESOLVED" if fixed_after_days is not None else "ASSIGNED", "live")


def test_several_reports_of_one_leak_are_one_incident_not_recurring():
    rows = [case("A1", "C003", 10, 2), case("A2", "C003", 10, None, hours=5), case("A3", "C003", 9, None, hours=20)]
    found = incidents(rows)
    assert len(found) == 1 and [c.case_id for c in found[0].cases] == ["A1", "A2", "A3"]
    assert recurrences(found) == []
    out = analyse(rows, NOW)
    assert out["recurring"] == []
    assert out["one_incident_many_reports"][0]["incident"]["case_ids"] == ["A1", "A2", "A3"]


def test_separate_leaks_months_apart_after_repairs_are_recurring():
    rows = [case("B1", "C003", 200, 3), case("B2", "C003", 120, 2), case("B3", "C003", 20)]
    out = analyse(rows, NOW)
    [spot] = out["recurring"]
    assert spot["came_back"] == 2 and spot["strength"] == "stronger"
    assert [i["case_ids"] for i in spot["incidents"]] == [["B1"], ["B2"], ["B3"]]
    assert "B1" in spot["evidence"][0] and "B2" in spot["evidence"][0]
    assert spot["uncertainty"] and "inspect" in spot["proposed_action"].lower()


def test_not_recurring_when_the_first_was_never_repaired_or_too_close():
    assert analyse([case("C1", "C003", 200), case("C2", "C003", 100)], NOW)["recurring"] == []  # never repaired
    assert analyse([case("D1", "C003", 40, 1), case("D2", "C003", 25)], NOW)["recurring"] == []  # 15 days apart


def test_leaks_with_road_damage_point_to_the_pipe():
    rows = [case("E1", "C003", 300, 2), case("E2", "C003", 90), case("E3", "C001", 80, 5)]
    [spot] = analyse(rows, NOW)["recurring"]
    assert "pipe under the road" in spot["possible_cause"]
    assert spot["related_incidents"][0]["case_ids"] == ["E3"]


def test_unrelated_problems_in_one_place_are_separate_hotspots_and_places_are_separate():
    rows = [case("F1", "C003", 300, 2), case("F2", "C003", 90), case("G1", "C021", 300, 2), case("G2", "C021", 60),
            case("H1", "C003", 300, 2, locality="Other Ward"), case("H2", "C003", 200, locality="other  ward ")]
    spots = analyse(rows, NOW)["recurring"]
    assert sorted(tuple(s["problems"]) for s in spots) == [("C003",), ("C003",), ("C021",)]
