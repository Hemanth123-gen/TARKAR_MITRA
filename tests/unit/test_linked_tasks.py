"""Extension 03: can-start / must-wait rule and the hand-off loop rule (pure)."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.linked_tasks.service import is_loop, state

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def task(status="OPEN", deps=()):
    return SimpleNamespace(status=status, depends_on=list(deps))


def tr(kind, frm, to, hours):
    return SimpleNamespace(kind=kind, from_department=frm, to_department=to, at=T0 + timedelta(hours=hours))


def test_road_waits_for_pipe_light_runs_in_parallel():
    assert state(task(), set()) == ("READY", [])                    # 1 pipe (water)
    assert state(task(), set()) == ("READY", [])                    # 2 light (electricity), parallel
    assert state(task(deps=[1]), set()) == ("WAITING", [1])         # 3 road waits for the pipe
    assert state(task(deps=[1]), {1}) == ("READY", [])              # pipe fixed -> road can start
    assert state(task("IN_PROGRESS", [1]), set()) == ("IN_PROGRESS", [])
    assert state(task("STOPPED"), set()) == ("STOPPED", [])


def test_a_to_b_to_a_without_progress_is_a_loop():
    history = [tr("TRANSFER", "D001", "D002", 1)]
    assert is_loop("D001", history, "D001", None)
    assert is_loop("D001", history, "D001", T0)  # progress only BEFORE it left D001


def test_progress_after_leaving_breaks_the_loop():
    history = [tr("TRANSFER", "D001", "D002", 1)]
    assert not is_loop("D001", history, "D001", T0 + timedelta(hours=2))


def test_new_department_is_not_a_loop():
    assert not is_loop("D001", [], "D002", None)
    assert not is_loop("D001", [tr("TRANSFER", "D001", "D002", 1)], "D003", None)


def test_longer_cycle_and_stopped_entries():
    history = [tr("TRANSFER", "D001", "D002", 1), tr("TRANSFER", "D002", "D003", 2),
               tr("LOOP_STOPPED", "D003", "D001", 3)]
    assert is_loop("D001", history, "D001", None)  # A -> B -> C -> A unchanged
    assert is_loop("D001", history, "D002", T0 + timedelta(hours=1, minutes=30))  # progress before B let go
