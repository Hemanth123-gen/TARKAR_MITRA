"""Extension 01 batch check: run every policy_cases.csv row (8,000 per version) through the policy logic.

No model calls, no database, no ingestion: policy_cases.csv is TEST data, never policy or history.
For each row (demo date 2026-12-29) it computes the effective department, due date (submitted_on + effective SLA),
review requirement, identity protection, missing / invalid answers, evidence mode and escalation windows, and
writes one CSV per version. With --opa it also asks the real OPA policy (route.rego, via the `opa` binary) about
every row and reports any difference from the Python logic (department, SLA, review).

Run from the repo root:
    backend/.venv/Scripts/python scripts/policy_batch_check.py --out reports/policy_check --opa
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.talukas import TALUKAS  # noqa: E402
from app.policy_updates import service as svc  # noqa: E402
from app.policy_updates import snapshot as ps  # noqa: E402

SEEDS = ROOT / "database" / "seeds"
UPD = ROOT / "database" / "policy_updates"
B = {"True": True, "False": False}


def original() -> ps.Snapshot:
    def rows(name):
        return list(csv.DictReader((SEEDS / name).read_text(encoding="utf-8-sig").splitlines()))
    cats = [SimpleNamespace(**{**r, "sla_days": int(r["sla_days"]), "sensitive": B[r["sensitive"]],
                               "identity_hiding": B[r["identity_hiding"]],
                               "auto_resolution_allowed": B[r["auto_resolution_allowed"]]})
            for r in rows("grievance_category_master.csv")]
    return ps.original_snapshot(cats, [SimpleNamespace(**r) for r in rows("department_directory.csv")])


def check_version(version: str, v1: ps.Snapshot) -> tuple[ps.Snapshot, list[dict]]:
    folder = UPD / version
    snap = ps.check_files(version, {n: (folder / n).read_bytes() for n in ps.FILES}, set(TALUKAS), v1)
    out = []
    for r in csv.DictReader((folder / "policy_cases.csv").read_text(encoding="utf-8-sig").splitlines()):
        eff = ps.effective(snap, r["category_id"], r["taluka"])
        answers = json.loads(r["answers_json"] or "{}")
        missing, invalid = ps.check_answers(snap, eff.required_fields, answers)
        due = date.fromisoformat(r["submitted_on"]) + timedelta(days=eff.sla_days)
        out.append({
            "test_id": r["test_id"], "state": r["state"], "category_id": r["category_id"], "taluka": r["taluka"],
            "submitted_on": r["submitted_on"], "department_id": eff.department_id, "sla_days": eff.sla_days,
            "due_date": due.isoformat(), "overdue_on_demo_date": due < date(2026, 12, 29),
            "local_rule": eff.local_rule, "review_required": eff.review_required,
            "review_reasons": "|".join(eff.review_reasons), "identity_protected": eff.identity_protected,
            "missing_fields": "|".join(missing), "invalid_fields": "|".join(invalid),
            "evidence_mode": eff.evidence_mode or "original rules",
            "escalation_hours": f"{eff.escalation_hours[0]}|{eff.escalation_hours[1]}",
        })
    return snap, out


def opa_compare(snap: ps.Snapshot, rows: list[dict], v1: ps.Snapshot) -> int:
    """Ask the real route.rego about every row; return the number of rows where OPA and Python differ."""
    opa = shutil.which("opa")
    if not opa:
        print("  (opa binary not found: OPA comparison skipped)")
        return 0
    cats = {cid: {"responsible_department_id": c["department_id"], "sla_days": c["sla_days"],
                  "sensitive": c["sensitive"], "identity_hiding": c["identity_hiding"],
                  "auto_resolution_allowed": c["auto_resolution_allowed"],
                  "default_priority": c["default_priority"]} for cid, c in v1.categories.items()}
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data.json"
        data.write_text(json.dumps({"categories": cats, "live_policy": svc.opa_data(snap)}), encoding="utf-8")
        inp = Path(tmp) / "input.json"
        inp.write_text(json.dumps({"rows": [{"id": r["test_id"], "category_id": r["category_id"],
                                             "taluka": r["taluka"], "confidence": 0.99, "danger_words": []}
                                            for r in rows]}), encoding="utf-8")
        query = ('x := {r.id: [o.department_id, o.sla_days, o.decision] | some r in input.rows; '
                 'o := data.takrar.route.result with input as r}')
        cmd = [opa, "eval", "-f", "json", "-d", str(ROOT / "policies" / "rego"), "-d", str(data), "-i", str(inp), query]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)  # noqa: S603 - fixed args, our files
    got = json.loads(res.stdout)["result"][0]["bindings"]["x"]
    diff = 0
    for r in rows:
        dept, sla, decision = got[r["test_id"]]
        if (dept, sla, decision == "HUMAN_REVIEW") != (r["department_id"], r["sla_days"], r["review_required"]):
            diff += 1
            if diff <= 5:
                print(f"  DIFF {r['test_id']}: OPA {dept} {sla} {decision} / Python {r['department_id']} "
                      f"{r['sla_days']} review={r['review_required']}")
    return diff


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None, help="folder for one result CSV per version")
    ap.add_argument("--opa", action="store_true", help="also compare every row with the real OPA policy")
    args = ap.parse_args()
    v1 = original()
    total_diff = 0
    for version in ("V2", "V3", "V4"):
        snap, rows = check_version(version, v1)
        c = Counter()
        for r in rows:
            c["rows"] += 1
            c["local_rule"] += r["local_rule"]
            c["review_required"] += r["review_required"]
            c["identity_protected"] += r["identity_protected"]
            c["needs_follow_up"] += bool(r["missing_fields"] or r["invalid_fields"])
            c["overdue_OPEN"] += r["state"] == "OPEN" and r["overdue_on_demo_date"]
        moved = sum(1 for r in rows
                    if r["department_id"] != v1.categories.get(r["category_id"], {}).get("department_id"))
        print(f"{version}: {c['rows']} rows | department differs from V1: {moved} | "
              f"local rule used: {c['local_rule']} | "
              f"review: {c['review_required']} | identity protected: {c['identity_protected']} | "
              f"follow-up needed: {c['needs_follow_up']} | OPEN cases already overdue: {c['overdue_OPEN']}")
        if args.opa:
            diff = opa_compare(snap, rows, v1)
            total_diff += diff
            print(f"  OPA vs Python: {len(rows) - diff} of {len(rows)} rows agree")
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            with (args.out / f"{version}_results.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    return 1 if total_diff else 0


if __name__ == "__main__":
    sys.exit(main())
