"""Live tests, Extension 01: policy and schema changes while the system runs (stack must be up).

The demo check from the brief: one open pothole case in Nanded, apply V2 -> new department, deadline counted from
the ORIGINAL submission, a new question; the same ID and history. A bad V3 is rejected with row + cause and V2
stays; applying the same update twice changes nothing. Works on a fresh stack (CI) and on one where the updates
were already applied (then the repeat / reject / order rules are checked).

Named "zz" so it runs LAST: it switches the whole system to V4, and the other live tests expect the original rules.
Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_zz_policy.py -q
"""
import base64
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
UPD = Path(__file__).resolve().parents[2] / "database" / "policy_updates"
FILES = ("department_directory.csv", "grievance_category_master.csv", "local_rules.csv", "fields.csv")


def files(folder: Path, master: Path | None = None) -> dict[str, str]:
    out = {n: base64.b64encode((folder / n).read_bytes()).decode() for n in FILES}
    if master:
        out["grievance_category_master.csv"] = base64.b64encode(master.read_bytes()).decode()
    return out


def activate(version: str, fl: dict, dry_run: bool = False) -> dict:
    r = client.post("/policy/activate", headers=h(login("admin")),
                    json={"version": version, "files": fl, "dry_run": dry_run}, timeout=120)
    assert r.status_code == 200, r.text
    return r.json()


def active() -> str:
    return client.get("/policy", headers=h(login("supervisor"))).json()["active"]


def test_only_the_admin_may_change_the_rules():
    body = {"version": "V2", "files": files(UPD / "V2")}
    assert client.post("/policy/activate", json=body).status_code == 401
    assert client.post("/policy/activate", headers=h(login("supervisor")), json=body).status_code == 403
    assert client.post("/policy/activate", headers=h(login("officer.water")), json=body).status_code == 403


def test_open_case_follows_the_update_with_same_id_and_original_date():
    if active() != "V1":
        pytest.skip("updates already applied on this stack (fresh stack / CI runs this)")
    c = new_complaint(category_id="C001", taluka="Nanded", complaint_text="A deep pothole near the bus stand.")
    gid = c["grievance_id"]
    created = datetime.fromisoformat(psql(f"SELECT created_at FROM grievances WHERE grievance_id = '{gid}'"))
    dry = activate("V2", files(UPD / "V2"), dry_run=True)
    assert dry["outcome"] == "CHECKED" and active() == "V1"  # a check changes nothing
    out = activate("V2", files(UPD / "V2"))
    assert out["outcome"] == "ACTIVATED" and out["summary"]["cases_changed"] >= 1
    row = psql(f"SELECT department_id || '|' || sla_due_at || '|' || missing_fields::text FROM grievances "
               f"WHERE grievance_id = '{gid}'").split("|")
    assert row[0] == "D021"                                                     # Road Inspection Cell
    assert abs(datetime.fromisoformat(row[1]) - (created + timedelta(days=4))) < timedelta(seconds=5)
    assert "landmark" in row[2]
    assert psql(f"SELECT count(*) FROM grievance_policy_changes WHERE grievance_id = '{gid}'") == "1"
    history = int(psql(f"SELECT count(*) FROM grievance_status_history WHERE grievance_id = '{gid}'"))
    assert history >= 1                                                         # history kept
    again = activate("V2", files(UPD / "V2"))
    assert again["outcome"] == "ALREADY_ACTIVE"
    assert psql(f"SELECT count(*) FROM outbox_events WHERE idempotency_key = '{gid}:policy:V2:reassigned'") == "1"


@pytest.mark.parametrize(("bad", "row", "column"), [("duplicate_id", 52, "category_id"),
                                                     ("unknown_department", 9, "responsible_department_id"),
                                                     ("unknown_field", 8, "required_fields"),
                                                     ("unsafe_closure", 18, "auto_resolution_allowed")])
def test_a_bad_update_is_rejected_and_the_previous_rules_stay(bad, row, column):
    before = active()
    out = activate("V9", files(UPD / "V3", UPD / "invalid_V3" / f"{bad}.csv"))
    assert out["outcome"] == "REJECTED" and active() == before
    assert [(p["row"], p["column"]) for p in out["problems"]] == [(row, column)]
    assert "citizen" not in str(out["problems"]).lower()


def test_v3_and_v4_in_order_and_an_older_version_is_refused():
    if active() == "V1":
        activate("V2", files(UPD / "V2"))
    for v in ("V3", "V4"):
        out = activate(v, files(UPD / v))
        assert out["outcome"] in ("ACTIVATED", "ALREADY_ACTIVE")
    assert active() == "V4"
    assert activate("V3", files(UPD / "V3"))["outcome"] == "ALREADY_ACTIVE"   # same files: nothing again
    q = client.get("/policy/questions", params={"category_id": "C001", "taluka": "Nanded"}).json()
    assert [x["field_id"] for x in q["questions"]] == ["landmark", "access_blocked", "days_seen"]


def test_new_complaint_follows_the_active_rules_and_keeps_answers():
    if active() != "V4":
        pytest.skip("needs V4 active")
    c = new_complaint(category_id="C001", taluka="Nanded", complaint_text="Pothole again " + uuid.uuid4().hex[:6],
                      answers={"landmark": "Library 20", "access_blocked": True, "days_seen": 400})
    row = psql(f"SELECT department_id || '|' || missing_fields::text || '|' || invalid_fields::text || '|' || "
               f"policy_version_applied FROM grievances WHERE grievance_id = '{c['grievance_id']}'").split("|")
    assert row[0] == "D021" and row[1] == "[]" and "days_seen" in row[2] and row[3] == "V4"  # 400 > 365
