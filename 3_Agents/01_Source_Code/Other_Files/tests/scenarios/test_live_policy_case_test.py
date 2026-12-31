"""B6 live test: "Test the rules" reads policy_cases.csv and only counts.

It must never save the file as rules or complaints: the complaint count, the active version and the version log
stay exactly the same. Only the admin may use it. Run against the TEST stack only:
    LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_policy_case_test.py -q
"""
import base64

import pytest

from tests.scenarios.test_live_core import client, h, login, psql
from tests.scenarios.test_live_zz_policy import FILES, UPD, active

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def b64(path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def state() -> tuple[str, str, str, str]:
    return (psql("SELECT count(*) FROM grievances"), active(), psql("SELECT count(*) FROM policy_import_log"),
            psql("SELECT count(*) FROM policy_versions"))


def test_case_test_only_counts_and_saves_nothing():
    before = state()
    admin = h(login("admin"))
    cases = b64(UPD / "V4" / "policy_cases.csv")

    r = client.post("/policy/test-cases", json={"cases": cases}, headers=admin, timeout=60)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["rules"] == before[1] and out["rejected"] is False
    # every row is counted or skipped; with the original rules (fresh database) the rows of categories added in V2-V4
    # are "unknown category" and skipped, never guessed
    assert out["total"] + out["skipped"] == 8000 and out["total"] > 0
    assert all(p["cause"] in ("unknown category", "answers_json is not valid") for p in out["problems"])
    assert 0 <= out["review_needed"] <= 8000 and 0 <= out["details_needed"] <= 8000

    files = {n: b64(UPD / "V4" / n) for n in FILES}
    r = client.post("/policy/test-cases", json={"cases": cases, "version": "V4", "files": files},
                    headers=admin, timeout=60)
    assert r.status_code == 200, r.text
    assert r.json()["rules"] == "V4 (not activated)"
    assert r.json()["total"] == 8000 and r.json()["skipped"] == 0  # V4 cases against the V4 files: all known

    assert state() == before  # nothing saved: same complaints, same active rules, same log


def test_case_test_is_admin_only():
    r = client.post("/policy/test-cases", json={"cases": base64.b64encode(b"x").decode()},
                    headers=h(login("supervisor")))
    assert r.status_code == 403
