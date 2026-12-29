"""Keep only the VALUE of a field, not the whole sentence the citizen said (plain code, mr / hi / en).

"I thought it has been some past three days" -> since "3 days";  "it is village Gurgaon" -> place "Gurgaon".
Used for the voice answers and for what the AI writes, so typed and spoken complaints look the same.
Unsure -> None: the field stays empty and the citizen fills it on the letter (never a guess, never a sentence).
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

NUMBERS = {
    # English
    "one": 1, "a": 1, "an": 1, "single": 1, "two": 2, "couple": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    # Marathi
    "एक": 1, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "सहा": 6, "सात": 7, "आठ": 8, "नऊ": 9, "दहा": 10,
    "पंधरा": 15, "वीस": 20,
    # Hindi
    "दो": 2, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "नौ": 9, "दस": 10, "पंद्रह": 15, "बीस": 20,
}
# unit word (or its start) -> canonical unit
UNITS = [
    ("day", "day"), ("दिवस", "day"), ("दिवसा", "day"), ("दिन", "day"),
    ("week", "week"), ("आठवड", "week"), ("हफ्त", "week"), ("हफ़्त", "week"), ("सप्ताह", "week"),
    ("month", "month"), ("महिन", "month"), ("महीन", "month"), ("मास", "month"),
    ("year", "year"), ("वर्ष", "year"), ("साल", "year"),
    ("hour", "hour"), ("तास", "hour"), ("घंट", "hour"),
]
YESTERDAY = {"yesterday", "काल", "कल"}
TODAY = {"today", "आज", "morning", "सकाळपासून", "सुबह"}
MANY = {"many", "several", "long", "बऱ्याच", "खूप", "कई", "बहुत"}
FEW = {"few", "काही", "कुछ"}


def _unit(word: str) -> str | None:
    return next((u for start, u in UNITS if word.startswith(start)), None)


def clean_since(text: str | None) -> str | None:
    """'some past three days' -> '3 days'; 'पाच दिवसांपासून' -> '5 days'; 'कल से' -> '1 day'; 'आठवडाभर' -> '1 week'."""
    if not text:
        return None
    words = [w.lower() for w in _WORD.findall(text.translate(_DEVANAGARI_DIGITS))]
    for i, w in enumerate(words):
        n = int(w) if w.isdigit() else NUMBERS.get(w)
        if n is None:
            continue
        for nxt in words[i + 1:i + 3]:  # "3 days", "three more days", "दोन-तीन दिवस" (two-three days: the larger)
            if nxt.isdigit() or nxt in NUMBERS:
                n = max(n, int(nxt) if nxt.isdigit() else NUMBERS[nxt])
                continue
            unit = _unit(nxt)
            if unit and 0 < n <= 999:
                return f"{n} {unit}{'' if n == 1 else 's'}"
            break
    for i, w in enumerate(words):
        unit = _unit(w)
        if not unit:
            continue
        if any(f in words[:i] for f in FEW):
            return f"a few {unit}s"
        if any(m in words for m in MANY):
            return f"many {unit}s"
        return f"1 {unit}"  # "since last week", "आठवडाभर", "पिछले महीने से"
    if "long" in words and "time" in words:
        return "a long time"
    if any(w in YESTERDAY for w in words):
        return "1 day"
    if any(w in TODAY for w in words):
        return "today"
    return None


# words around a place name that are not the name ("it is village Gurgaon", "माझे गाव कापशी आहे")
PLACE_NOISE = {
    "it", "is", "its", "it's", "the", "my", "our", "in", "at", "of", "village", "gaon", "gaav", "this", "that",
    "name", "called", "area", "place", "yes", "sir", "madam", "okay", "ok", "please", "thank", "thanks", "you",
    "गाव", "गावात", "गावाचे", "गावाचं", "माझे", "माझं", "माझा", "आमचे", "आमचं", "आमचा", "आमच्या", "नाव", "आहे",
    "गाँव", "गांव", "गाँवों", "मेरा", "मेरे", "हमारा", "हमारे", "नाम", "है", "में", "जी", "हो", "हां", "हाँ",
}


def clean_place(text: str | None, max_words: int = 4) -> str | None:
    """'Village Gurgaon University' -> 'Gurgaon University'; 'it is kapshi' -> 'Kapshi'; 'ward 12' stays."""
    if not text:
        return None
    words = _WORD.findall(text)
    kept = [w for w in words if w.lower() not in PLACE_NOISE]
    if not kept:
        return None
    place = " ".join(kept[:max_words])
    return place.title() if place.isascii() else place
