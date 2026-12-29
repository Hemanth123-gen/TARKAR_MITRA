"""Policy snapshots (Extension 01): read, check and use one complete set of local rules.

A snapshot is the four configuration files of one version, taken TOGETHER:
    department_directory.csv, grievance_category_master.csv, local_rules.csv, fields.csv
(policy_cases.csv is test data, never policy or history.)

check_files() is all-or-nothing: it returns a Snapshot only if every row of every file is valid, otherwise it
raises PolicyRejected with every problem found (file, row, column, cause). Problems never quote citizen data
(these files hold none; we still print only IDs and column values from the policy files themselves).

effective() is the routing rule from the brief, in one place:
    a local rule for the exact (category_id, taluka) replaces department and SLA days;
    review is required if sensitive OR identity_hiding OR auto_resolution_allowed is False OR the rule says so
    (require_review=False never removes a master protection); no match = master defaults.
    due date = original submission + effective SLA (calendar days).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

FILES = ("department_directory.csv", "grievance_category_master.csv", "local_rules.csv", "fields.csv")
DEFAULT_ESCALATION_HOURS = (24, 12)  # supervisor | senior officer, before V4 (brief: "Earlier default is 24|12")
EVIDENCE_MODES = {"before_after", "officer_note"}
PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
FIELD_TYPES = {"text", "integer", "boolean", "enum"}

_HEADERS = {
    "department_directory.csv": ({"department_id", "department_name"},
                                 {"service_scope", "jurisdiction_type", "jurisdiction_mapping", "contact_email_demo",
                                  "contact_channel", "mock_webhook_id", "is_real_contact", "notes"}),
    "grievance_category_master.csv": ({"category_id", "category", "subcategory", "responsible_department_id",
                                       "responsible_department", "default_assignee", "sla_days", "sensitive",
                                       "identity_hiding", "default_priority", "auto_resolution_allowed",
                                       "policy_note"},
                                      {"required_fields", "evidence_mode", "escalation_hours"}),
    "local_rules.csv": ({"category_id", "taluka", "department_id", "sla_days", "require_review"}, set()),
    "fields.csv": ({"field_id", "prompt", "type", "constraint"}, set()),
}


@dataclass(frozen=True)
class Problem:
    file: str
    row: int | None      # line number in the file (the header is line 1); None = the whole file
    column: str | None
    cause: str

    def text(self) -> str:
        where = self.file + (f", row {self.row}" if self.row else "")
        where += f", column {self.column}" if self.column else ""
        return f"{where}: {self.cause}"


class PolicyRejected(Exception):  # noqa: N818 - a business outcome, not a crash
    def __init__(self, version: str, problems: list[Problem]):
        self.version, self.problems = version, problems
        super().__init__(f"{version} rejected: " + "; ".join(p.text() for p in problems[:5]))


@dataclass
class Snapshot:
    version: str
    departments: dict[str, dict]
    categories: dict[str, dict]
    rules: dict[tuple[str, str], dict]
    fields: dict[str, dict]
    digest: str = ""
    file_digests: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> dict:
        d = asdict(self)
        d["rules"] = [{"category_id": c, "taluka": t, **r} for (c, t), r in self.rules.items()]
        return d

    @classmethod
    def from_json(cls, d: dict) -> Snapshot:
        rules = {(r["category_id"], r["taluka"]): {k: v for k, v in r.items() if k not in ("category_id", "taluka")}
                 for r in d["rules"]}
        return cls(d["version"], d["departments"], d["categories"], rules, d["fields"], d.get("digest", ""),
                   d.get("file_digests", {}))


# ------------------------------------------------------------------ reading
def _rows(name: str, raw: bytes, problems: list[Problem]) -> list[tuple[int, dict]]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        problems.append(Problem(name, None, None, "the file is not UTF-8 text"))
        return []
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip() for h in (reader.fieldnames or [])]
    need, optional = _HEADERS[name]
    missing = need - set(header)
    unknown = set(header) - need - optional
    if missing:
        problems.append(Problem(name, 1, None, f"missing column(s): {', '.join(sorted(missing))}"))
    if unknown:
        problems.append(Problem(name, 1, None, f"unknown column(s): {', '.join(sorted(unknown))}"))
    if len(header) != len(set(header)):
        problems.append(Problem(name, 1, None, "a column name appears twice"))
    if missing or unknown:
        return []
    out = []
    for i, row in enumerate(reader, start=2):
        if None in row:  # more cells than columns
            problems.append(Problem(name, i, None, "the row has more values than the header has columns"))
            continue
        out.append((i, {k.strip(): (v or "").strip() for k, v in row.items()}))
    if not out:
        problems.append(Problem(name, None, None, "the file has no rows"))
    return out


def _bool(v: str) -> bool | None:
    return {"True": True, "False": False}.get(v)


def _pos_int(v: str) -> int | None:
    return int(v) if re.fullmatch(r"[0-9]+", v) and int(v) > 0 else None


def _parse_constraint(ftype: str, constraint: str) -> dict | str:
    """-> parsed constraint, or a string explaining why it is invalid."""
    if ftype == "integer":
        m = re.fullmatch(r"(-?\d+)\.\.(-?\d+)", constraint)
        if not m or int(m.group(1)) > int(m.group(2)):
            return "integer fields need a range like 1..500"
        return {"min": int(m.group(1)), "max": int(m.group(2))}
    if ftype == "enum":
        choices = constraint.split("|")
        if not constraint or any(not c.strip() for c in choices) or len(set(choices)) != len(choices):
            return "enum fields need distinct choices separated by |"
        return {"choices": choices}
    if constraint:
        return f"{ftype} fields take no constraint"
    return {}


# ------------------------------------------------------------------ checking
def check_files(version: str, files: dict[str, bytes], talukas: set[str],
                original: Snapshot | None = None) -> Snapshot:
    """Validate the four files as ONE update. Raises PolicyRejected listing every problem; never partial.

    original (V1): the original safeguards still apply, so a category that was sensitive or identity-hiding in the
    original dataset may not be made unprotected by an update."""
    problems: list[Problem] = []
    if not re.fullmatch(r"V[0-9]{1,3}", version):
        problems.append(Problem("(version)", None, None, "the version name must look like V2, V3, V4"))
    for name in FILES:
        if name not in files:
            problems.append(Problem(name, None, None, "the file is missing; all four files are applied together"))
    if problems:
        raise PolicyRejected(version, problems)

    # departments
    departments: dict[str, dict] = {}
    for i, r in _rows("department_directory.csv", files["department_directory.csv"], problems):
        did = r["department_id"]
        if not re.fullmatch(r"D[0-9]{3}", did):
            problems.append(Problem("department_directory.csv", i, "department_id", f"'{did}' is not a department ID"))
        elif did in departments:
            problems.append(Problem("department_directory.csv", i, "department_id", f"duplicate department_id {did}"))
        elif not r["department_name"]:
            problems.append(Problem("department_directory.csv", i, "department_name", "empty name"))
        else:
            departments[did] = {"name": r["department_name"], "webhook": r.get("mock_webhook_id", ""),
                                "row": {k: r.get(k, "") for k in _HEADERS["department_directory.csv"][1]}}

    # fields
    fields: dict[str, dict] = {}
    for i, r in _rows("fields.csv", files["fields.csv"], problems):
        fid, ftype = r["field_id"], r["type"]
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", fid):
            problems.append(Problem("fields.csv", i, "field_id", f"'{fid}' is not a valid field name"))
            continue
        if fid in fields:
            problems.append(Problem("fields.csv", i, "field_id", f"duplicate field_id {fid}"))
            continue
        if ftype not in FIELD_TYPES:
            problems.append(Problem("fields.csv", i, "type", f"unknown type '{ftype}' (text, integer, boolean, enum)"))
            continue
        parsed = _parse_constraint(ftype, r["constraint"])
        if isinstance(parsed, str):
            problems.append(Problem("fields.csv", i, "constraint", parsed))
            continue
        if not r["prompt"]:
            problems.append(Problem("fields.csv", i, "prompt", "empty question text"))
            continue
        fields[fid] = {"prompt": r["prompt"], "type": ftype, **parsed}

    # categories
    categories: dict[str, dict] = {}
    seen: set[str] = set()  # every category ID in the file, valid or not: one bad row is reported once, not again
    #                         as "unknown category" in every local rule that points to it
    for i, r in _rows("grievance_category_master.csv", files["grievance_category_master.csv"], problems):
        f = "grievance_category_master.csv"
        cid = r["category_id"]
        bad = len(problems)
        if not re.fullmatch(r"C[0-9]{3}", cid):
            problems.append(Problem(f, i, "category_id", f"'{cid}' is not a category ID"))
        elif cid in seen:
            problems.append(Problem(f, i, "category_id", f"duplicate category_id {cid} (first defined earlier)"))
        seen.add(cid)
        dept = r["responsible_department_id"]
        if dept not in departments:
            problems.append(Problem(f, i, "responsible_department_id", f"{cid}: department {dept} is not in the "
                                    "department directory of this update"))
        sla = _pos_int(r["sla_days"])
        if sla is None:
            problems.append(Problem(f, i, "sla_days", f"{cid}: deadline must be a whole number of days above 0"))
        flags = {k: _bool(r[k]) for k in ("sensitive", "identity_hiding", "auto_resolution_allowed")}
        for k, v in flags.items():
            if v is None:
                problems.append(Problem(f, i, k, f"{cid}: must be True or False, not '{r[k]}'"))
        if r["default_priority"] not in PRIORITIES:
            problems.append(Problem(f, i, "default_priority", f"{cid}: unknown priority '{r['default_priority']}'"))
        protected = bool(flags["sensitive"] or flags["identity_hiding"])
        if protected and flags["auto_resolution_allowed"]:
            problems.append(Problem(f, i, "auto_resolution_allowed", f"{cid}: a protected (sensitive or "
                                    "identity-hiding) category may never be allowed to close automatically"))
        if original and cid in original.categories:
            o = original.categories[cid]
            for k in ("sensitive", "identity_hiding"):
                if o[k] and flags[k] is False:
                    problems.append(Problem(f, i, k, f"{cid}: was {k} in the original dataset; an update cannot "
                                            "remove that protection"))
        required = [x for x in r.get("required_fields", "").split("|") if x]
        for x in required:
            if x not in fields:
                problems.append(Problem(f, i, "required_fields", f"{cid}: asks for '{x}', which is not in fields.csv"))
        if len(set(required)) != len(required):
            problems.append(Problem(f, i, "required_fields", f"{cid}: a field is listed twice"))
        evidence = r.get("evidence_mode", "")
        if evidence and evidence not in EVIDENCE_MODES:
            problems.append(Problem(f, i, "evidence_mode", f"{cid}: unknown evidence mode '{evidence}'"))
        hours = DEFAULT_ESCALATION_HOURS
        if r.get("escalation_hours"):
            parts = r["escalation_hours"].split("|")
            nums = [_pos_int(p) for p in parts]
            if len(parts) != 2 or None in nums:
                problems.append(Problem(f, i, "escalation_hours", f"{cid}: needs two whole hours above 0, like 24|12"))
            else:
                hours = (nums[0], nums[1])
        if len(problems) == bad:
            categories[cid] = {
                "category": r["category"], "subcategory": r["subcategory"], "department_id": dept,
                "default_assignee": r["default_assignee"], "sla_days": sla, "sensitive": flags["sensitive"],
                "identity_hiding": flags["identity_hiding"],
                "auto_resolution_allowed": flags["auto_resolution_allowed"],
                "default_priority": r["default_priority"], "policy_note": r["policy_note"],
                "required_fields": required, "evidence_mode": evidence or None, "escalation_hours": list(hours),
            }
    if original:
        for cid in original.categories:
            if cid not in seen:
                problems.append(Problem("grievance_category_master.csv", None, "category_id",
                                        f"{cid} from the original dataset is missing; IDs may not be removed"))

    # local rules
    rules: dict[tuple[str, str], dict] = {}
    for i, r in _rows("local_rules.csv", files["local_rules.csv"], problems):
        f = "local_rules.csv"
        key = (r["category_id"], r["taluka"])
        bad = len(problems)
        if key in rules:
            problems.append(Problem(f, i, None, f"duplicate rule for {key[0]} in {key[1]}"))
        if r["category_id"] not in seen:
            problems.append(Problem(f, i, "category_id", f"unknown category {r['category_id']}"))
        if r["taluka"] not in talukas:
            problems.append(Problem(f, i, "taluka", f"unknown taluka '{r['taluka']}'"))
        if r["department_id"] not in departments:
            problems.append(Problem(f, i, "department_id", f"department {r['department_id']} is not in the directory"))
        sla = _pos_int(r["sla_days"])
        if sla is None:
            problems.append(Problem(f, i, "sla_days", "deadline must be a whole number of days above 0"))
        review = _bool(r["require_review"])
        if review is None:
            problems.append(Problem(f, i, "require_review", f"must be True or False, not '{r['require_review']}'"))
        if len(problems) == bad and r["category_id"] in categories:
            rules[key] = {"department_id": r["department_id"], "sla_days": sla, "require_review": review}

    if problems:
        raise PolicyRejected(version, problems)
    digests = {n: hashlib.sha256(files[n]).hexdigest() for n in FILES}
    whole = hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()
    return Snapshot(version, departments, categories, rules, fields, whole, digests)


# ------------------------------------------------------------------ using
@dataclass(frozen=True)
class Effective:
    department_id: str
    sla_days: int
    review_required: bool
    review_reasons: tuple[str, ...]
    identity_protected: bool
    required_fields: tuple[str, ...]
    evidence_mode: str | None
    escalation_hours: tuple[int, int]
    local_rule: bool


def effective(snap: Snapshot, category_id: str, taluka: str | None) -> Effective | None:
    cat = snap.categories.get(category_id)
    if cat is None:
        return None
    rule = snap.rules.get((category_id, taluka or ""))
    reasons = []
    if cat["sensitive"]:
        reasons.append("R-SENSITIVE")
    if cat["identity_hiding"]:
        reasons.append("R-IDENTITY-HIDING")
    if not cat["auto_resolution_allowed"]:
        reasons.append("R-AUTO-NOT-ALLOWED")
    if rule and rule["require_review"]:
        reasons.append("R-LOCAL-REVIEW")
    return Effective(
        department_id=rule["department_id"] if rule else cat["department_id"],
        sla_days=rule["sla_days"] if rule else cat["sla_days"],
        review_required=bool(reasons), review_reasons=tuple(reasons),
        identity_protected=bool(cat["sensitive"] or cat["identity_hiding"]),
        required_fields=tuple(cat["required_fields"]), evidence_mode=cat["evidence_mode"],
        escalation_hours=tuple(cat["escalation_hours"]), local_rule=rule is not None,
    )


def due_date(submitted: datetime, sla_days: int) -> datetime:
    return submitted + timedelta(days=sla_days)


def check_answers(snap: Snapshot, required: tuple[str, ...] | list[str], answers: dict) -> tuple[list[str], list[str]]:
    """(missing, invalid) field IDs, using the ACTIVE field definitions."""
    missing, invalid = [], []
    for fid in required:
        spec = snap.fields.get(fid)
        if fid not in answers or answers[fid] is None:
            missing.append(fid)
            continue
        if spec is None or not answer_ok(spec, answers[fid]):
            invalid.append(fid)
    return missing, invalid


def answer_ok(spec: dict, v: object) -> bool:
    t = spec["type"]
    if t == "text":
        return isinstance(v, str) and bool(v.strip())
    if t == "boolean":
        return isinstance(v, bool)
    if t == "integer":
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return False
        if isinstance(v, float) and not v.is_integer():
            return False
        return spec["min"] <= int(v) <= spec["max"]
    if t == "enum":
        return isinstance(v, str) and v in spec["choices"]
    return False


def original_snapshot(categories: list, departments: list) -> Snapshot:
    """V1 = the official dataset as loaded at start (no local rules, no extra questions, default escalation)."""
    return Snapshot(
        version="V1",
        departments={d.department_id: {"name": d.department_name, "webhook": d.mock_webhook_id} for d in departments},
        categories={c.category_id: {
            "category": c.category, "subcategory": c.subcategory, "department_id": c.responsible_department_id,
            "default_assignee": c.default_assignee, "sla_days": c.sla_days, "sensitive": c.sensitive,
            "identity_hiding": c.identity_hiding, "auto_resolution_allowed": c.auto_resolution_allowed,
            "default_priority": c.default_priority, "policy_note": c.policy_note, "required_fields": [],
            "evidence_mode": None, "escalation_hours": list(DEFAULT_ESCALATION_HOURS)} for c in categories},
        rules={}, fields={}, digest="original")
