"""B6: the admin "Test the rules" counts must match scripts/policy_batch_check.py, and bad rows are skipped safely."""
import importlib.util
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.v1.policy import count_cases

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("batch", ROOT / "scripts" / "policy_batch_check.py")
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_counts_match_batch_script(version):
    v1 = batch.original()
    snap, rows = batch.check_version(version, v1)
    got = count_cases(snap, v1, (batch.UPD / version / "policy_cases.csv").read_bytes())
    assert got["total"] == len(rows) == 8000
    assert got["skipped"] == 0
    assert got["department_changed"] == sum(
        r["department_id"] != v1.categories.get(r["category_id"], {}).get("department_id") for r in rows)
    assert got["review_needed"] == sum(r["review_required"] for r in rows)
    assert got["details_needed"] == sum(bool(r["missing_fields"] or r["invalid_fields"]) for r in rows)


def test_bad_rows_are_skipped_without_echoing_text():
    v1 = batch.original()
    snap, _ = batch.check_version("V4", v1)
    raw = (b"test_id,state,submitted_on,category_id,taluka,locality,complaint_text,answers_json\n"
           b"X1,NEW,2026-12-29,C999,Ardhapur,Lahan,secret words here,{}\n"
           b"X2,NEW,2026-12-29,C001,Ardhapur,Lahan,more secret words,not-json\n"
           b'X3,NEW,2026-12-29,C001,Ardhapur,Lahan,ok,"{}"\n')
    got = count_cases(snap, v1, raw)
    assert (got["total"], got["skipped"]) == (1, 2)
    assert "secret" not in str(got["problems"])


def test_missing_columns_rejected():
    v1 = batch.original()
    with pytest.raises(HTTPException) as e:
        count_cases(v1, v1, b"a,b\n1,2\n")
    assert e.value.status_code == 422
