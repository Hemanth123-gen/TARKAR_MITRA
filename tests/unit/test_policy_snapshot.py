"""Extension 01: the organisers' policy updates V2-V4 are accepted; each bad V3 is rejected for its own reason."""
import csv
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.talukas import TALUKAS
from app.policy_updates import snapshot as ps

SEEDS = Path(__file__).resolve().parents[2] / "database" / "seeds"
UPD = SEEDS.parent / "policy_updates"


def _files(folder: Path, master: Path | None = None) -> dict[str, bytes]:
    out = {name: (folder / name).read_bytes() for name in ps.FILES}
    if master:
        out["grievance_category_master.csv"] = master.read_bytes()
    return out


def _original() -> ps.Snapshot:
    def rows(name):
        return list(csv.DictReader((SEEDS / name).read_text(encoding="utf-8-sig").splitlines()))
    b = {"True": True, "False": False}
    cats = [SimpleNamespace(**{**r, "sla_days": int(r["sla_days"]), "sensitive": b[r["sensitive"]],
                               "identity_hiding": b[r["identity_hiding"]],
                               "auto_resolution_allowed": b[r["auto_resolution_allowed"]]})
            for r in rows("grievance_category_master.csv")]
    deps = [SimpleNamespace(**r) for r in rows("department_directory.csv")]
    return ps.original_snapshot(cats, deps)


ORIGINAL = _original()
TALUKA_NAMES = set(TALUKAS)


@pytest.mark.parametrize(("version", "cats", "rules", "fields"), [("V2", 40, 160, 4), ("V3", 50, 200, 6),
                                                                   ("V4", 60, 240, 8)])
def test_supplied_updates_are_valid(version, cats, rules, fields):
    s = ps.check_files(version, _files(UPD / version), TALUKA_NAMES, ORIGINAL)
    assert (len(s.categories), len(s.rules), len(s.fields), len(s.departments)) == (cats, rules, fields, 28)


@pytest.mark.parametrize(("bad", "column", "words"), [
    ("duplicate_id.csv", "category_id", "duplicate category_id C001"),
    ("unknown_department.csv", "responsible_department_id", "D999"),
    ("unknown_field.csv", "required_fields", "floor_number"),
    ("unsafe_closure.csv", "auto_resolution_allowed", "C017"),
])
def test_each_bad_v3_is_rejected_with_row_and_cause(bad, column, words):
    with pytest.raises(ps.PolicyRejected) as e:
        ps.check_files("V3", _files(UPD / "V3", UPD / "invalid_V3" / bad), TALUKA_NAMES, ORIGINAL)
    assert len(e.value.problems) == 1, e.value.problems
    p = e.value.problems[0]
    assert p.file == "grievance_category_master.csv" and p.column == column and p.row and words in p.cause


def test_pothole_in_nanded_moves_to_road_inspection_in_v2():
    v2 = ps.check_files("V2", _files(UPD / "V2"), TALUKA_NAMES, ORIGINAL)
    before, after = ps.effective(ORIGINAL, "C001", "Nanded"), ps.effective(v2, "C001", "Nanded")
    assert (before.department_id, before.sla_days) == ("D001", 5)
    assert (after.department_id, after.sla_days, after.required_fields) == ("D021", 4, ("landmark",))
    submitted = datetime(2026, 12, 28, 10, tzinfo=UTC)
    # 4 days from the ORIGINAL submission date
    assert ps.due_date(submitted, after.sla_days) == datetime(2027, 1, 1, 10, tzinfo=UTC)


def test_local_rule_replaces_department_and_review_cannot_be_removed():
    v2 = ps.check_files("V2", _files(UPD / "V2"), TALUKA_NAMES, ORIGINAL)
    e = ps.effective(v2, "C001", "Hadgaon")  # local rule: D001, 3 days, require_review=True
    assert (e.department_id, e.sla_days, e.review_required, e.local_rule) == ("D001", 3, True, True)
    sensitive = ps.effective(v2, "C017", "Bhokar")
    assert sensitive.review_required and sensitive.identity_protected


def test_answers_are_checked_by_type_and_range():
    v4 = ps.check_files("V4", _files(UPD / "V4"), TALUKA_NAMES, ORIGINAL)
    req = ("landmark", "affected_sites", "recurring", "impact", "channel")
    missing, invalid = ps.check_answers(v4, req, {"landmark": "  ", "affected_sites": 280, "recurring": "yes",
                                                  "impact": "street"})
    assert missing == ["channel"]
    assert invalid == ["landmark", "affected_sites", "recurring"]  # empty text, 280 > 100 in V4, not a boolean
    assert ps.check_answers(v4, req, {"landmark": "Library 20", "affected_sites": 3, "recurring": False,
                                      "impact": "area", "channel": "email"}) == ([], [])


def test_v4_escalation_hours_and_default_before():
    v3 = ps.check_files("V3", _files(UPD / "V3"), TALUKA_NAMES, ORIGINAL)
    v4 = ps.check_files("V4", _files(UPD / "V4"), TALUKA_NAMES, ORIGINAL)
    assert ps.effective(v3, "C001", "Nanded").escalation_hours == (24, 12)
    assert ps.effective(v4, "C001", "Nanded").escalation_hours == (12, 6)
    assert ps.effective(v3, "C001", "Nanded").evidence_mode == "before_after"


def test_a_missing_file_rejects_the_whole_update():
    files = _files(UPD / "V2")
    del files["fields.csv"]
    with pytest.raises(ps.PolicyRejected):
        ps.check_files("V2", files, TALUKA_NAMES, ORIGINAL)


def test_same_files_give_the_same_digest():
    a = ps.check_files("V2", _files(UPD / "V2"), TALUKA_NAMES, ORIGINAL)
    b = ps.check_files("V2", _files(UPD / "V2"), TALUKA_NAMES, ORIGINAL)
    assert a.digest == b.digest and ps.Snapshot.from_json(a.to_json()).rules == a.rules
