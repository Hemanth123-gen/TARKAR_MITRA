"""Nanded district talukas: dataset spellings + the forms citizens write (romanised, Marathi, Hindi).

Plain code, used by the voice dialogue (is a place given?) and by the Intake agent (correct a taluka the
model got wrong: a 4B model once wrote "Kandhar" for a complaint that said "किनवट").
"""
from __future__ import annotations

import re

TALUKAS: dict[str, list[str]] = {
    "Ardhapur": ["ardhapur", "अर्धापूर", "अर्धापुर"], "Bhokar": ["bhokar", "भोकर"], "Biloli": ["biloli", "बिलोली"],
    "Degloor": ["degloor", "deglur", "देगलूर", "देगलुर"], "Dharmabad": ["dharmabad", "धर्माबाद"],
    "Hadgaon": ["hadgaon", "हदगाव", "हदगांव"], "Himayatnagar": ["himayatnagar", "हिमायतनगर"],
    "Kandhar": ["kandhar", "कंधार", "कंधर"], "Kinwat": ["kinwat", "किनवट"], "Loha": ["loha", "लोहा"],
    "Mahur": ["mahur", "माहूर", "माहुर"], "Mudkhed": ["mudkhed", "मुदखेड"], "Mukhed": ["mukhed", "मुखेड"],
    "Naigaon": ["naigaon", "नायगाव", "नायगांव"], "Nanded": ["nanded", "नांदेड", "नान्देड"], "Umri": ["umri", "उमरी"],
}
# Map position of each taluka town (latitude, longitude), rounded to ~1 km. Used only for the hotspot map.
CENTRES: dict[str, tuple[float, float]] = {
    "Ardhapur": (19.28, 77.38), "Bhokar": (19.22, 77.67), "Biloli": (18.77, 77.73), "Degloor": (18.55, 77.58),
    "Dharmabad": (18.90, 77.85), "Hadgaon": (19.49, 77.66), "Himayatnagar": (19.42, 77.87),
    "Kandhar": (18.87, 77.20), "Kinwat": (19.62, 78.20), "Loha": (18.96, 77.13), "Mahur": (19.85, 77.92),
    "Mudkhed": (19.16, 77.50), "Mukhed": (18.70, 77.37), "Naigaon": (18.83, 77.58), "Nanded": (19.15, 77.32),
    "Umri": (19.04, 77.65),
}
_LATIN_WORD = {name: re.compile(rf"\b{re.escape(forms[0])}\b", re.IGNORECASE) for name, forms in TALUKAS.items()}


def mentioned(text: str) -> set[str]:
    """Talukas the text names. Devanagari forms match with Marathi/Hindi endings (किनवटमध्ये, हदगावात);
    romanised forms match whole words only ("loha" but not "lohar")."""
    low = text.lower()
    found = set()
    for name, forms in TALUKAS.items():
        if _LATIN_WORD[name].search(text) or any(f in low for f in forms[1:] if not f.isascii()) \
                or any(re.search(rf"\b{f}\b", low) for f in forms[1:] if f.isascii()):
            found.add(name)
    return found


def correct(model_taluka: str | None, text: str) -> str | None:
    """The taluka is what the CITIZEN said, never a guess: keep the model's taluka only if the citizen named it.
    Named none -> None (the model must not invent one, e.g. "Nanded" because the service is in Nanded district).
    The model's taluka is not in the text but exactly one taluka is -> that one. "Nanded" is ignored when another
    taluka is also named (it is often the district: "Kinwat, Nanded district"), even if the model chose it."""
    found = mentioned(text)
    if len(found) > 1:
        found.discard("Nanded")
    if model_taluka in found:
        return model_taluka
    # one named -> that one; none named, or several and the model picked none of them -> None (no guessing)
    return next(iter(found)) if len(found) == 1 else None


def fix_summary(summary: str, wrong: str | None, right: str | None) -> str:
    """Replace a wrongly named taluka in an AI summary with the one the citizen named. right=None (the citizen
    named no taluka): remove the invented place ("... in Nanded taluka." -> "...")."""
    if not summary or not wrong or wrong == right or wrong not in _LATIN_WORD:
        return summary
    if right:
        return _LATIN_WORD[wrong].sub(right, summary)
    drop = re.compile(r"\s*,?\s*(?:\b(?:in|at|of|from|near)\s+)?(?:the\s+)?\b" + re.escape(wrong)
                      + r"\b(?:\s+(?:taluka|tehsil|district|city|town|area))?", re.IGNORECASE)
    return re.sub(r"\s+([.,;])", r"\1", drop.sub("", summary)).strip()


def invented_place(locality: str | None, text: str) -> bool:
    """The model put a taluka name the citizen never said into the village field (e.g. "Nanded")."""
    if not locality:
        return False
    named = mentioned(locality)
    return bool(named) and not named & mentioned(text)


def prompt_list(names: list[str]) -> str:
    """'Kinwat (किनवट)' so the model can match Devanagari complaints to the official spelling."""
    def devanagari(n: str) -> str | None:
        return next((f for f in TALUKAS.get(n, []) if re.search("[\u0900-\u097F]", f)), None)
    return ", ".join(f"{n} ({devanagari(n)})" if devanagari(n) else n for n in names)
