"""Adds the English meaning in front of key Marathi / Hindi civic words before the text goes to the model.

Measured live (27 Dec): the 4B model read "पथदिवा" (street lamp) as a footpath problem and "किनवट" as "Kandhar",
even with a glossary in the system prompt. Writing "streetlight (पथदिवा)" and "Kinwat (किनवट)" inside the text
fixed both (all 3 departments + correct taluka, every run). Only the MODEL INPUT changes: the citizen's own
words are stored and shown unchanged.
"""
from __future__ import annotations

import re

from app.core.talukas import TALUKAS

CIVIC = {
    # Marathi
    "पथदिवा": "streetlight", "पथदिवे": "streetlights", "दिवाबत्ती": "streetlight", "खड्डा": "pothole",
    "खड्डे": "potholes", "कचरा": "garbage", "गटार": "drainage", "गटारी": "drainage", "नळ": "water tap",
    "पाणीपुरवठा": "water supply", "वीज": "electricity", "शौचालय": "toilet", "दवाखाना": "clinic",
    # Hindi
    "गड्ढा": "pothole", "गड्ढे": "potholes", "कूड़ा": "garbage", "कूडा": "garbage", "नाली": "drain",
    "बिजली": "electricity", "राशन": "ration",
}
_WORDS = {**CIVIC, **{form: name for name, forms in TALUKAS.items() for form in forms if not form.isascii()}}
# longest first, one pass: an inserted English word is never glossed again
_PATTERN = re.compile("|".join(re.escape(w) for w in sorted(_WORDS, key=len, reverse=True)))


def annotate(text: str) -> str:
    return _PATTERN.sub(lambda m: f"{_WORDS[m.group(0)]} ({m.group(0)})", text)
