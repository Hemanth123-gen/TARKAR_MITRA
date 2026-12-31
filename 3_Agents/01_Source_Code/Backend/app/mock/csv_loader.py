"""Loads the organisers' official CSV files into Postgres, unchanged.

Safety rules (from the dataset guide):
  * Files are never edited. Each file's SHA-256 must match database/seeds/CHECKSUMS.sha256.
  * IDs and columns are kept exactly as given; each file becomes its own table.
  * Every row is validated (types, allowed values, links between files) BEFORE anything is written.
  * Loading is all-or-nothing (one transaction) and safe to run again (upsert by ID).

Run inside the API container:  python -m app.mock.csv_loader
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.database.connection import dispose_engine, get_sessionmaker
from app.database.models import Category, DatasetLoad, Department, GrievanceHistory

CATEGORY_FILE = "grievance_category_master.csv"
DEPARTMENT_FILE = "department_directory.csv"
HISTORY_FILE = "mock_grievance_history.csv"

PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
HISTORY_STATUSES = {"Submitted", "In Progress", "Resolved", "Closed"}
RESOLUTION_ACTORS = {"NOT_RESOLVED", "AI_SYSTEM_DEMO", "HUMAN_OFFICER"}


class DatasetError(ValueError):
    """Raised when an official file is changed, missing or invalid. Nothing is written."""


@dataclass
class LoadedFile:
    name: str
    sha256: str
    rows: list[dict]


# ---------- parsing helpers (strict: unknown values are errors, never guessed) ----------
def to_bool(value: str, where: str) -> bool:
    if value == "True":
        return True
    if value == "False":
        return False
    raise DatasetError(f"{where}: expected True/False, got {value!r}")


def to_int(value: str, where: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise DatasetError(f"{where}: expected a whole number, got {value!r}") from exc
    if number <= 0:
        raise DatasetError(f"{where}: must be > 0, got {number}")
    return number


def to_date(value: str, where: str, optional: bool = False) -> date | None:
    if value == "" and optional:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise DatasetError(f"{where}: expected YYYY-MM-DD, got {value!r}") from exc


def one_of(value: str, allowed: set[str], where: str) -> str:
    if value not in allowed:
        raise DatasetError(f"{where}: {value!r} not in {sorted(allowed)}")
    return value


# ---------- reading + checksum ----------
def read_checksums(seeds: Path) -> dict[str, str]:
    path = seeds / "CHECKSUMS.sha256"
    if not path.exists():
        raise DatasetError("CHECKSUMS.sha256 is missing; refusing to load unverified files")
    sums = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            sums[name.lstrip("*")] = digest
    return sums


def read_file(seeds: Path, name: str, expected_sha: str | None, columns: list[str]) -> LoadedFile:
    path = seeds / name
    if not path.exists():
        raise DatasetError(f"{name} is missing")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha is None or digest != expected_sha:
        raise DatasetError(f"{name} does not match its official checksum (file was changed?)")
    reader = csv.DictReader(raw.decode("utf-8-sig").splitlines())
    if reader.fieldnames != columns:
        raise DatasetError(f"{name}: columns changed. Expected {columns}, got {reader.fieldnames}")
    return LoadedFile(name, digest, list(reader))


# ---------- validation into typed rows ----------
def parse_departments(f: LoadedFile) -> list[dict]:
    out = []
    for i, r in enumerate(f.rows, start=2):
        w = f"{f.name} line {i}"
        out.append({**r, "is_real_contact": to_bool(r["is_real_contact"], w)})
        if out[-1]["is_real_contact"]:
            raise DatasetError(f"{w}: is_real_contact=True; we never load real contacts")
    return out


def parse_categories(f: LoadedFile, department_ids: set[str]) -> list[dict]:
    out = []
    for i, r in enumerate(f.rows, start=2):
        w = f"{f.name} line {i}"
        if r["responsible_department_id"] not in department_ids:
            raise DatasetError(f"{w}: unknown department {r['responsible_department_id']}")
        out.append({
            **r,
            "sla_days": to_int(r["sla_days"], w),
            "sensitive": to_bool(r["sensitive"], w),
            "identity_hiding": to_bool(r["identity_hiding"], w),
            "auto_resolution_allowed": to_bool(r["auto_resolution_allowed"], w),
            "default_priority": one_of(r["default_priority"], PRIORITIES, w),
        })
    return out


def parse_history(f: LoadedFile, categories: dict[str, dict], department_ids: set[str]) -> list[dict]:
    out = []
    for i, r in enumerate(f.rows, start=2):
        w = f"{f.name} line {i}"
        cat = categories.get(r["category_id"])
        if cat is None:
            raise DatasetError(f"{w}: unknown category {r['category_id']}")
        if r["department_id"] not in department_ids:
            raise DatasetError(f"{w}: unknown department {r['department_id']}")
        row = {
            **r,
            "submission_date": to_date(r["submission_date"], w),
            "resolution_date": to_date(r["resolution_date"], w, optional=True),
            "status": one_of(r["status"], HISTORY_STATUSES, w),
            "priority": one_of(r["priority"], PRIORITIES, w),
            "sla_days": to_int(r["sla_days"], w),
            "sensitive": to_bool(r["sensitive"], w),
            "identity_hiding": to_bool(r["identity_hiding"], w),
            "resolution_actor": one_of(r["resolution_actor"], RESOLUTION_ACTORS, w),
            "ai_auto_closed": to_bool(r["ai_auto_closed"], w),
        }
        # The Category Master is the source of truth: history flags must agree with it.
        if row["sensitive"] != cat["sensitive"] or row["identity_hiding"] != cat["identity_hiding"]:
            raise DatasetError(f"{w}: sensitive/identity flags disagree with the Category Master")
        out.append(row)
    return out


def load_and_validate(seeds: Path) -> tuple[list[LoadedFile], list[dict], list[dict], list[dict]]:
    """Read + verify + validate all three files. Pure: touches no database."""
    sums = read_checksums(seeds)
    dep_f = read_file(seeds, DEPARTMENT_FILE, sums.get(DEPARTMENT_FILE), _columns(Department))
    cat_f = read_file(seeds, CATEGORY_FILE, sums.get(CATEGORY_FILE), _columns(Category))
    his_f = read_file(seeds, HISTORY_FILE, sums.get(HISTORY_FILE), _columns(GrievanceHistory))
    departments = parse_departments(dep_f)
    dep_ids = {d["department_id"] for d in departments}
    categories = parse_categories(cat_f, dep_ids)
    history = parse_history(his_f, {c["category_id"]: c for c in categories}, dep_ids)
    for f in (dep_f, cat_f, his_f):
        ids = [r[next(iter(r))] for r in f.rows]
        if len(ids) != len(set(ids)):
            raise DatasetError(f"{f.name}: duplicate IDs")
    return [dep_f, cat_f, his_f], departments, categories, history


# Columns WE add to the official tables (never present in the organisers' CSV files).
OUR_COLUMNS = {"district_id", "embedding", "search_tsv"}


def _columns(model) -> list[str]:
    """CSV columns = table columns, minus the ones we add."""
    return [c.name for c in model.__table__.columns if c.name not in OUR_COLUMNS]


# ---------- writing ----------
async def _upsert(session, model, rows: list[dict], key: str) -> None:
    if not rows:
        return
    stmt = insert(model).values(rows)
    update_cols = {c: stmt.excluded[c] for c in rows[0] if c != key}
    await session.execute(stmt.on_conflict_do_update(index_elements=[key], set_=update_cols))


async def load(seeds: Path) -> dict[str, int]:
    files, departments, categories, history = load_and_validate(seeds)
    async with get_sessionmaker()() as session, session.begin():  # all-or-nothing
        await _upsert(session, Department, departments, "department_id")
        await _upsert(session, Category, categories, "category_id")
        for start in range(0, len(history), 200):  # stay well under the parameter limit
            await _upsert(session, GrievanceHistory, history[start:start + 200], "grievance_id")
        for f in files:
            session.add(DatasetLoad(file_name=f.name, sha256=f.sha256, row_count=len(f.rows)))
        # New tickets continue the history numbering (GRV-00801...). Never go backwards.
        highest = max(int(h["grievance_id"].split("-")[1]) for h in history)
        await session.execute(
            text("SELECT setval('grievance_number_seq', :n, true) FROM grievance_number_seq WHERE last_value < :n "
                 "OR (last_value = :n AND NOT is_called)"),
            {"n": highest},
        )
    return {"departments": len(departments), "categories": len(categories), "history": len(history)}


async def _main() -> int:
    seeds = Path(get_settings().seeds_dir)
    try:
        counts = await load(seeds)
    except DatasetError as exc:
        print(f"DATASET LOAD REFUSED: {exc}", file=sys.stderr)
        return 1
    finally:
        await dispose_engine()
    print(f"Official dataset loaded and verified: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
