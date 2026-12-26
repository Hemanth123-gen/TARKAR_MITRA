"""Chooses the next spoken question with PLAIN CODE (no LLM on the voice path, plan rule for the 1 s reply).

After each citizen turn it checks what the complaint still lacks - the problem itself, the place, since when -
and asks for one missing piece at a time (each question at most once). When nothing important is missing, or
after MAX_TURNS, it says "please check the details on screen" and the Intake agent builds the draft (in
parallel, as for typed complaints). Keyword lists cover Marathi, Hindi and English (romanised too).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_TURNS = 4
MAX_NOT_HEARD = 2

# Nanded district talukas (dataset spellings) + Devanagari forms
TALUKAS = {
    "Ardhapur": ["ardhapur", "अर्धापूर", "अर्धापुर"], "Bhokar": ["bhokar", "भोकर"], "Biloli": ["biloli", "बिलोली"],
    "Degloor": ["degloor", "deglur", "देगलूर", "देगलुर"], "Dharmabad": ["dharmabad", "धर्माबाद"],
    "Hadgaon": ["hadgaon", "हदगाव", "हदगांव"], "Himayatnagar": ["himayatnagar", "हिमायतनगर"],
    "Kandhar": ["kandhar", "कंधार", "कंधर"], "Kinwat": ["kinwat", "किनवट"], "Loha": ["loha", "लोहा"],
    "Mahur": ["mahur", "माहूर", "माहुर"], "Mudkhed": ["mudkhed", "मुदखेड"], "Mukhed": ["mukhed", "मुखेड"],
    "Naigaon": ["naigaon", "नायगाव", "नायगांव"], "Nanded": ["nanded", "नांदेड", "नान्देड"], "Umri": ["umri", "उमरी"],
}
# words that name a LOCATION an officer can find (a road or "near the market" alone is not enough)
PLACE_WORDS = ["village", "ward", "colony", "nagar", "taluka", "tehsil",
               "गाव", "गावात", "गावा", "वार्ड", "प्रभाग", "नगर", "कॉलनी", "तालुका", "तालुक्यात",
               "गाँव", "गांव", "मोहल्ला", "मोहल्ले", "बस्ती", "तहसील"]
SINCE_WORDS = ["day", "days", "week", "weeks", "month", "months", "year", "years", "since", "yesterday", "today",
               "दिवस", "दिवसांपासून", "दिवसापासून", "आठवडा", "आठवड्यापासून", "आठवडाभर", "महिना", "महिन्यापासून",
               "वर्ष", "काल", "परवा", "पासून", "दिन", "दिनों", "हफ्ते", "हफ्ता", "हफ़्ते", "सप्ताह", "महीने", "महीना",
               "साल", "कल", "से"]
_WORD = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def has_place(text: str) -> bool:
    low = text.lower()
    return any(any(v in low for v in names) for names in TALUKAS.values()) or any(w in low for w in PLACE_WORDS)


def has_since(text: str) -> bool:
    words = set(_words(text))
    return any(w in words for w in SINCE_WORDS) or bool(re.search(r"\d+\s*(?:दिवस|दिन|day|week|हफ्ते)", text))


def has_problem(text: str) -> bool:
    return len(_words(text)) >= 4


@dataclass
class Dialogue:
    lang: str
    turns: list[str] = field(default_factory=list)
    asked: set[str] = field(default_factory=set)
    not_heard: int = 0
    finished: bool = False

    @property
    def text(self) -> str:
        return " ".join(self.turns).strip()

    def next_prompt(self, transcript: str | None) -> str:
        """Prompt key to play after this turn (see prompts.PROMPTS); 'check_screen' means: build the draft."""
        if not transcript or not transcript.strip():
            self.not_heard += 1
            return "type_instead" if self.not_heard > MAX_NOT_HEARD else "not_heard"
        self.turns.append(transcript.strip())
        text = self.text
        if len(self.turns) >= MAX_TURNS:
            return self._finish()
        for key, ok in (("ask_problem", has_problem(text)), ("ask_place", has_place(text)),
                        ("ask_since", has_since(text))):
            if not ok and key not in self.asked:
                self.asked.add(key)
                return key
        return self._finish()

    def _finish(self) -> str:
        self.finished = True
        return "check_screen"
