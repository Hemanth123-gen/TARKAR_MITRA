"""A3 live test: open cases escalated by the OLD rule (level 3 / level 1, no level deadline) join the new flow.

Runs the exact SQL of migration 0018 on three cases made to look like old ones:
  A  old level 3, late      -> human intervention flag + one alert; dates, deadline and status unchanged
  B  old level 1, late      -> supervisor deadline starts now; the normal checker then moves it to the senior officer
  C  old level 3, NOT late  -> untouched
Running the SQL again changes nothing.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_old_escalations.py -q
"""
import importlib.util
import pathlib
import uuid
from datetime import UTC, datetime

import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql
from tests.scenarios.test_live_ops import set_clock

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
MIGRATION = (pathlib.Path(__file__).parents[2] / "backend/app/database/migrations/versions/0018_old_escalations.py")


def statements() -> list[str]:
    spec = importlib.util.spec_from_file_location("m0018", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.STATEMENTS


def run_migration_sql() -> None:
    for sql in statements():
        psql(" ".join(sql.split()))


def row(gid: str) -> str:
    return psql(f"SELECT status, escalation_level, needs_human, level_due_at IS NOT NULL, "
                f"created_at, sla_due_at FROM grievances WHERE grievance_id='{gid}'")


def case() -> str:
    return new_complaint(category_id="C004", taluka="Degloor",
                         complaint_text=f"Water supply irregular for weeks near {uuid.uuid4().hex[:6]} lane.")[
        "grievance_id"]


def make_old(gid: str, level: int, late: bool) -> None:
    due = "now() - interval '2 days'" if late else "now() + interval '5 days'"
    psql(f"UPDATE grievances SET escalation_level={level}, level_due_at=NULL, escalated_to=NULL, "
         f"needs_human=false, sla_due_at={due} WHERE grievance_id='{gid}'")


def test_old_escalated_cases_join_the_new_flow_once():
    a, b, c = case(), case(), case()
    make_old(a, 3, late=True)
    make_old(b, 1, late=True)
    make_old(c, 3, late=False)
    before = {g: row(g) for g in (a, b, c)}

    run_migration_sql()
    sa, sb = row(a).split("|"), row(b).split("|")
    assert sa[2] == "t" and sa[0] == before[a].split("|")[0]                 # flagged, status unchanged
    assert sa[4:] == before[a].split("|")[4:]                                # first date + original deadline kept
    assert psql(f"SELECT count(*) FROM alerts WHERE grievance_id='{a}' AND kind='HUMAN_INTERVENTION'") == "1"
    assert sb[2] == "f" and sb[3] == "t" and sb[4:] == before[b].split("|")[4:]   # deadline started, dates kept
    assert psql(f"SELECT u.username FROM grievances g JOIN staff_users u ON u.id = g.escalated_to "
                f"WHERE g.grievance_id='{b}'") == "supervisor"
    assert row(c) == before[c]                                               # not late: untouched

    run_migration_sql()                                                      # again: nothing changes
    assert psql(f"SELECT count(*) FROM alerts WHERE grievance_id='{a}' AND kind='HUMAN_INTERVENTION'") == "1"
    assert row(b).split("|")[:4] == sb[:4]

    # B now follows the new flow: the supervisor misses the deadline -> senior officer
    due = datetime.fromisoformat(psql(f"SELECT level_due_at FROM grievances WHERE grievance_id='{b}'")
                                 .replace(" ", "T"))
    try:
        set_clock((due - datetime.now(UTC)).total_seconds() / 3600 + 1)
        assert client.post("/demo/sla-check", headers=h(login("supervisor")), timeout=300).status_code == 200
        t = client.get(f"/escalations/cases/{b}", headers=h(login("supervisor"))).json()
        assert t["level"] == 2 and t["owner"].startswith("Senior Officer")
        assert psql(f"SELECT status FROM grievances WHERE grievance_id IN ('{a}','{b}') "
                    f"AND status IN ('CLOSED','RESOLVED')") == ""             # nothing closed
    finally:
        set_clock(0)
