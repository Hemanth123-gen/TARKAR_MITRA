"""Chooses the next spoken question with PLAIN CODE (no LLM on the voice path, plan rule for the 1 s reply).

After each citizen turn it checks what the complaint still lacks - the problem itself, the place, since when -
and asks for one missing piece at a time (each question at most once). When nothing important is missing, or
after MAX_TURNS, it asks the citizen's NAME once, then says "please wait" and the Intake agent builds the draft
(as for typed complaints); the draft is then read aloud (readback.py) and the citizen checks it, types the mobile
number and taps Submit on screen. A turn that is only a greeting ("नमस्कार", "hello") gets a greeting back.
The name is kept apart: it never goes into the complaint text that the AI reads.
Keyword lists cover Marathi, Hindi and English (romanised too).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.talukas import TALUKAS

MAX_TURNS = 4                     # complaint turns; the name turn and greetings do not count
MAX_NOT_HEARD = 2
MAX_GREETINGS = 1                 # answer one bare greeting; after that every turn counts as the complaint

GREETINGS = {"नमस्कार", "नमस्ते", "नमस्कारम्", "राम", "जय", "महाराष्ट्र", "हॅलो", "हेलो", "हलो", "हाय", "साहेब", "सर",
             "मॅडम", "जी", "जी.", "प्रणाम", "hello", "hi", "hey", "namaste", "namaskar", "good", "morning", "afternoon",
             "evening", "sir", "madam", "ji"}
# words around a spoken name ("my name is ...", "माझे नाव ... आहे", "मेरा नाम ... है")
NAME_FILLER = {"my", "name", "is", "i", "am", "it's", "its", "this", "माझे", "माझं", "माझा", "नाव", "आहे", "मी",
               "मेरा", "नाम", "है", "मैं", "हूँ", "हूं", "जी"}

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


def is_greeting(text: str) -> bool:
    """Only greeting words, nothing about a problem (e.g. "नमस्कार साहेब", "hello madam", "राम राम")."""
    words = _words(text)
    return 0 < len(words) <= 4 and all(w in GREETINGS for w in words)


def clean_name(text: str) -> str | None:
    """The name from "माझे नाव सुनील पाटील आहे" -> "सुनील पाटील". None if nothing usable is left."""
    words = [w for w in re.findall(r"[^\s.,!?।]+", text) if w.lower() not in NAME_FILLER]
    name = " ".join(words[:4]).strip()
    return name[:80] if len(name) >= 2 else None


@dataclass
class Dialogue:
    lang: str
    turns: list[str] = field(default_factory=list)
    asked: set[str] = field(default_factory=set)
    not_heard: int = 0
    greetings: int = 0
    asking_name: bool = False
    name: str | None = None
    finished: bool = False

    @property
    def text(self) -> str:
        return " ".join(self.turns).strip()

    def next_prompt(self, transcript: str | None) -> str:
        """Prompt key to play after this turn (prompts.PROMPTS).

        'ask_name' = the next turn is the name; 'please_wait' = build the draft now."""
        if not transcript or not transcript.strip():
            self.not_heard += 1
            if self.not_heard > MAX_NOT_HEARD:
                return self._finish() if self.asking_name else "type_instead"  # name can be typed on screen
            return "not_heard"
        if self.asking_name:  # this turn is the name: kept apart from the complaint text
            self.name = clean_name(transcript)
            return self._finish()
        if not self.turns and self.greetings < MAX_GREETINGS and is_greeting(transcript):
            self.greetings += 1
            return "greet_back"
        self.turns.append(transcript.strip())
        text = self.text
        if len(self.turns) >= MAX_TURNS:
            return self._ask_name()
        for key, ok in (("ask_problem", has_problem(text)), ("ask_place", has_place(text)),
                        ("ask_since", has_since(text))):
            if not ok and key not in self.asked:
                self.asked.add(key)
                return key
        return self._ask_name()

    def _ask_name(self) -> str:
        self.asking_name, self.not_heard = True, 0
        return "ask_name"

    def _finish(self) -> str:
        """'please_wait' = build the draft now (websocket.py), then it is read aloud."""
        self.finished = True
        return "please_wait"
