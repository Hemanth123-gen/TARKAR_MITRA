"""Extension 05: reminder rule for silent citizens (pure)."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.followup.service import MAX_REMINDERS, REMIND_EVERY_H, plan, urgent

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def at(hours: float) -> datetime:
    return T0 + timedelta(hours=hours)


def test_nothing_before_the_first_wait_is_over():
    assert plan(T0, at(REMIND_EVERY_H - 1), 0) is None


def test_reminders_are_spaced_and_limited():
    assert plan(T0, at(REMIND_EVERY_H), 0) == "remind"
    assert plan(T0, at(REMIND_EVERY_H + 1), 1) is None  # the 2nd only after another wait
    assert plan(T0, at(REMIND_EVERY_H * 2), 1) == "remind"
    assert plan(T0, at(REMIND_EVERY_H * 2 + 1), MAX_REMINDERS) is None


def test_after_the_last_reminder_it_is_flagged_never_closed():
    assert plan(T0, at(REMIND_EVERY_H * (MAX_REMINDERS + 1)), MAX_REMINDERS) == "flag"
    assert plan(T0, at(24 * 365), MAX_REMINDERS) == "flag"  # a year of silence: still only a flag


def g(**kw):
    base = {"priority": "MEDIUM", "sensitive": False, "vulnerability": False, "danger_words": []}
    return SimpleNamespace(**{**base, **kw})


def test_urgent_cases():
    assert not urgent(g())
    assert urgent(g(priority="HIGH")) and urgent(g(priority="CRITICAL"))
    assert urgent(g(sensitive=True)) and urgent(g(vulnerability=True)) and urgent(g(danger_words=["fire"]))
