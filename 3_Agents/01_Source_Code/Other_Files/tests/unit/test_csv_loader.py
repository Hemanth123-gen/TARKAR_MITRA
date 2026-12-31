"""Official dataset loader: verifies files are unchanged and every row is valid."""
import hashlib
import shutil
from pathlib import Path

import pytest

from app.mock import csv_loader as L

SEEDS = Path(__file__).resolve().parents[2] / "database" / "seeds"


def copy_seeds(tmp_path: Path) -> Path:
    for f in SEEDS.iterdir():
        shutil.copy(f, tmp_path / f.name)
    return tmp_path


def rewrite_checksums(folder: Path) -> None:
    """Simulate someone editing a file AND updating the checksum (to test row validation)."""
    lines = []
    for name in (L.DEPARTMENT_FILE, L.CATEGORY_FILE, L.HISTORY_FILE):
        lines.append(f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()} *{name}")
    (folder / "CHECKSUMS.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


def edit(folder: Path, name: str, old: str, new: str) -> None:
    p = folder / name
    text = p.read_text(encoding="utf-8-sig")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8-sig")


def test_official_files_load_with_expected_counts():
    _, deps, cats, hist = L.load_and_validate(SEEDS)
    assert (len(deps), len(cats), len(hist)) == (20, 30, 800)


def test_sensitive_ids_come_from_flags():
    _, _, cats, _ = L.load_and_validate(SEEDS)
    sensitive = sorted(c["category_id"] for c in cats if c["sensitive"])
    assert sensitive == ["C010", "C017", "C018", "C026", "C030"]


def test_types_are_parsed():
    _, _, cats, hist = L.load_and_validate(SEEDS)
    assert isinstance(cats[0]["sla_days"], int) and isinstance(cats[0]["sensitive"], bool)
    assert any(h["resolution_date"] is None for h in hist)


def test_edited_file_is_refused(tmp_path):
    folder = copy_seeds(tmp_path)
    edit(folder, L.CATEGORY_FILE, "C001,Roads", "C001,Roadz")
    with pytest.raises(L.DatasetError, match="checksum"):
        L.load_and_validate(folder)


def test_missing_checksum_file_is_refused(tmp_path):
    folder = copy_seeds(tmp_path)
    (folder / "CHECKSUMS.sha256").unlink()
    with pytest.raises(L.DatasetError, match="CHECKSUMS"):
        L.load_and_validate(folder)


def test_bad_boolean_is_refused_even_with_new_checksum(tmp_path):
    folder = copy_seeds(tmp_path)
    edit(folder, L.CATEGORY_FILE, ",5,False,False,HIGH,True,", ",5,maybe,False,HIGH,True,")
    rewrite_checksums(folder)
    with pytest.raises(L.DatasetError, match="True/False"):
        L.load_and_validate(folder)


def test_unknown_department_link_is_refused(tmp_path):
    folder = copy_seeds(tmp_path)
    edit(folder, L.CATEGORY_FILE, "C001,Roads and Infrastructure,Potholes / damaged roads,D001",
         "C001,Roads and Infrastructure,Potholes / damaged roads,D999")
    rewrite_checksums(folder)
    with pytest.raises(L.DatasetError, match="unknown department"):
        L.load_and_validate(folder)


def test_history_flag_disagreeing_with_master_is_refused(tmp_path):
    folder = copy_seeds(tmp_path)
    # GRV-00001 is C021 (not sensitive). Flip its sensitive flag only in history.
    edit(folder, L.HISTORY_FILE, "MEDIUM,5,False,False,NOT_RESOLVED", "MEDIUM,5,True,False,NOT_RESOLVED")
    rewrite_checksums(folder)
    with pytest.raises(L.DatasetError, match="disagree"):
        L.load_and_validate(folder)
