"""Generates OPA's data files from the official tables in Postgres (never typed by hand).

Writes  <out>/categories/data.json        -> data.categories       (Category Master flags)
        <out>/dataset_contacts/data.json  -> data.dataset_contacts (addresses we must never contact)
OPA watches the folder and reloads automatically.

Run:  python -m app.agents.policy.policy_data --out /opa-data
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from app.database.connection import dispose_engine, get_sessionmaker
from app.database.repositories import reference_repository as repo

CATEGORY_FIELDS = (
    "responsible_department_id",
    "sla_days",
    "sensitive",
    "identity_hiding",
    "auto_resolution_allowed",
    "default_priority",
)


async def build_policy_data() -> dict[str, object]:
    async with get_sessionmaker()() as db:
        categories = await repo.list_categories(db)
        departments = await repo.list_departments(db)
    if not categories:
        raise RuntimeError("Category Master is empty; load the official dataset first")
    return {
        "categories": {
            c.category_id: {field: getattr(c, field) for field in CATEGORY_FIELDS} for c in categories
        },
        "dataset_contacts": sorted(
            {d.contact_email_demo for d in departments} | {d.mock_webhook_id for d in departments}
        ),
    }


def write_atomic(path: Path, payload: object) -> None:
    """Write to a temp file then rename, so OPA never reads a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


async def _main(out: Path) -> int:
    try:
        data = await build_policy_data()
    finally:
        await dispose_engine()
    for name, payload in data.items():
        write_atomic(out / name / "data.json", payload)
    print(f"OPA data written: {len(data['categories'])} categories, "
          f"{len(data['dataset_contacts'])} blocked dataset contacts -> {out}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    sys.exit(asyncio.run(_main(parser.parse_args().out)))
