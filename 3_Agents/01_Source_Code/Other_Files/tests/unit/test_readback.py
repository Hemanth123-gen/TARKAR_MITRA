"""Spoken read-back of a voice draft: right language, right departments, never reads sensitive complaints aloud."""
import asyncio
import csv
from pathlib import Path

import pytest

from app.voice import readback

SEEDS = Path(__file__).resolve().parents[2] / "database" / "seeds"


def _draft(cat="C009", taluka="Kinwat", others=(), choose=False):
    return {"category_id": cat, "taluka": taluka, "needs_category_choice": choose,
            "other_issues": [{"category_id": c} for c in others]}


def test_tables_match_the_official_category_and_department_lists():
    with open(SEEDS / "grievance_category_master.csv", encoding="utf-8-sig") as f:
        cats = {r["category_id"]: r["responsible_department_id"] for r in csv.DictReader(f)}
    with open(SEEDS / "department_directory.csv", encoding="utf-8-sig") as f:
        depts = {r["department_id"]: r["department_name"] for r in csv.DictReader(f)}
    assert {c: row[0] for c, row in readback.CATEGORIES.items()} == cats
    assert {d: row[0] for d, row in readback.DEPARTMENTS.items()} == depts
    for c in cats:
        if c not in readback.SENSITIVE:
            assert readback.EN_CATEGORY[c] and all(readback.CATEGORIES[c][1:]), c


def test_marathi_three_department_complaint_is_read_in_marathi():
    text = readback.text_for(_draft("C001", "Kinwat", ("C009", "C006")), "mr")
    assert "किनवट तालुका" in text
    for dept in ("सार्वजनिक बांधकाम विभाग", "वीज वितरण विभाग", "स्वच्छता विभाग"):
        assert dept in text
    assert "मोबाईल नंबर" in text and "सबमिट" in text
    assert not any("a" <= ch.lower() <= "z" for ch in text)  # no English words for a Marathi voice


@pytest.mark.parametrize("lang,dept,place", [("hi", "बिजली वितरण विभाग", "किनवट तालुका"),
                                             ("en", "Electricity Distribution Department", "Kinwat taluka")])
def test_hindi_and_english(lang, dept, place):
    text = readback.text_for(_draft(), lang)
    assert dept in text and place in text


@pytest.mark.parametrize("cat", sorted(readback.SENSITIVE))
def test_sensitive_complaints_are_never_read_aloud(cat):
    for lang in ("mr", "hi", "en"):
        main = readback.text_for(_draft(cat), lang)
        linked = readback.text_for(_draft("C001", others=(cat,)), lang)
        for text in (main, linked):
            assert text.startswith(readback.PHRASES[lang]["private"])
            assert "Women" not in text and "महिला" not in text and "Child" not in text


def test_unsure_category_asks_to_choose_on_screen():
    assert readback.text_for(_draft(choose=True), "mr").startswith(readback.PHRASES["mr"]["choose"])


def test_unknown_taluka_spelling_is_not_read_by_a_devanagari_voice():
    text = readback.text_for(_draft(taluka="Somewhere"), "mr")
    assert "Somewhere" not in text and "तालुका" not in text


def test_build_falls_back_to_the_fixed_clip_without_a_voice(monkeypatch):
    monkeypatch.setattr(readback.tts, "available", lambda lang: False)
    out = asyncio.run(readback.build(_draft(), "mr"))
    assert out["audio_b64"] is None and out["fallback_url"].endswith("/mr/check_screen.wav")
    assert "वीज वितरण विभाग" in out["text"]


def test_build_uses_the_voice_when_installed(monkeypatch):
    monkeypatch.setattr(readback.tts, "available", lambda lang: True)
    monkeypatch.setattr(readback.tts, "synthesize", lambda text, lang: b"RIFFfake")
    out = asyncio.run(readback.build(_draft(), "en"))
    assert out["audio_b64"] == "UklGRmZha2U="
