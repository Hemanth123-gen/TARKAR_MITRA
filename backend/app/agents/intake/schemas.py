"""Structured output for the Intake agent: 30-ID category enum, sentiment, urgency, danger words."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

MissingField = Literal["place", "problem", "since_when"]

# Danger words (plan: violence, child safety, threat, electric shock, fire, self-harm) in en / hi / mr,
# including common romanised spellings. Found words raise priority; OPA sends the case to a human.
DANGER_WORDS: dict[str, list[str]] = {
    "electric_shock": ["live wire", "live electric wire", "exposed wire", "fallen wire", "wire has fallen",
                       "wire fell", "hanging wire", "electric shock", "current lag", "nanga taar", "naked wire", "करंट",
                       "तार पडली", "तार तुटली", "तार तुटून", "तार गिर", "तार टूट",
                       "बिजली का झटका", "नंगा तार", "विजेचा धक्का", "उघडी तार", "उघडी वायर"],
    "fire": ["fire", "burning", "aag lag", "आग लग", "आग लाग", "आगीत", "आगीमुळे", "जल रहा", "जळत आहे", "जळाले"],
    "gas_explosion": ["gas leak", "explosion", "गैस रिसाव", "विस्फोट", "गॅस गळती", "स्फोट"],
    "violence": ["violence", "assault", "attack", "beaten", "maarhan", "marpit", "हिंसा", "मारपीट", "मारहाण",
                 "हल्ला"],
    "threat": ["threat", "threaten", "kill", "dhamki", "धमकी", "जान से मार", "जिवे मारण्याची"],
    "weapon": ["knife", "gun", "weapon", "चाकू", "बंदूक", "हथियार", "शस्त्र"],
    "self_harm": ["suicide", "self-harm", "kill myself", "aatmahatya", "आत्महत्या"],
    "child_safety": ["child abuse", "child labour", "missing child", "kidnap", "kidnapped", "बाल शोषण",
                     "बच्चा गायब", "अपहरण", "मूल हरवले", "बालकामगार"],
    "sexual_harassment": ["harass", "molest", "rape", "eve teasing", "छेड़", "छेड", "बलात्कार", "विनयभंग"],
    "collapse_flood": ["collapse", "drowning", "flood", "गिर गया", "डूब गया", "डूबने", "बाढ़", "कोसळ", "पूर आला",
                       "पुराचे पाणी", "बुडाला", "बुडून", "बुडत"],
}


def scan_danger_words(text: str) -> list[str]:
    """Deterministic scan (works even when the AI is down). Returns danger groups found."""
    lower = text.lower()
    found = []
    for group, words in DANGER_WORDS.items():
        for w in words:
            if w.isascii():  # whole word + common endings: fire/fires/fired, harass/harassed/harassment
                if re.search(rf"\b{re.escape(w)}(?:s|es|ed|ing|ment|ments|er|ers)?\b", lower):
                    found.append(group)
                    break
            elif w in text:  # Devanagari: plain substring (word boundaries are unreliable for matras)
                found.append(group)
                break
    return found


MAX_OTHER_ISSUES = 2  # one complaint -> at most 3 linked tickets (main + 2)


class OtherIssue(BaseModel):
    """A separate problem in the same complaint that belongs to a DIFFERENT category (e.g. road + streetlight)."""
    category_id: str = Field(pattern=r"^C\d{3}$")
    summary_en: str = Field(max_length=300)
    llm_confidence: float = Field(ge=0, le=1)


class IntakeDraft(BaseModel):
    """What the citizen sees and confirms. Labelled 'AI-generated, please check'."""
    category_id: str = Field(pattern=r"^C\d{3}$")
    summary_en: str = Field(max_length=300)
    taluka: str | None = None
    locality: str | None = Field(None, max_length=120)
    problem_since: str | None = Field(None, max_length=60)
    severity: int = Field(ge=1, le=5)
    urgency: int = Field(ge=1, le=5)
    people_affected: int = Field(ge=1, le=1_000_000)
    vulnerability: bool = False
    sentiment: Literal["negative", "neutral", "positive", "distressed"]
    danger_words: list[str] = Field(default_factory=list, max_length=10)
    missing: list[MissingField] = Field(default_factory=list)
    llm_confidence: float = Field(ge=0, le=1)
    other_issues: list[OtherIssue] = Field(default_factory=list)


def ollama_schema(category_ids: list[str], talukas: list[str]) -> dict:
    """JSON schema passed to Ollama so the model can only answer in this exact shape."""
    return {
        "type": "object",
        "properties": {
            "category_id": {"type": "string", "enum": category_ids},
            "summary_en": {"type": "string"},
            "taluka": {"type": "string", "enum": [*talukas, "UNKNOWN"]},
            "locality": {"type": "string"},
            "problem_since": {"type": "string"},
            "severity": {"type": "integer", "minimum": 1, "maximum": 5},
            "urgency": {"type": "integer", "minimum": 1, "maximum": 5},
            "people_affected": {"type": "integer", "minimum": 1},
            "vulnerability": {"type": "boolean"},
            "sentiment": {"type": "string", "enum": ["negative", "neutral", "positive", "distressed"]},
            "danger_words": {"type": "array", "items": {"type": "string"}},
            "missing": {"type": "array", "items": {"type": "string", "enum": ["place", "problem", "since_when"]}},
            "llm_confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "other_issues": {"type": "array", "maxItems": MAX_OTHER_ISSUES, "items": {
                "type": "object",
                "properties": {"category_id": {"type": "string", "enum": category_ids},
                               "summary_en": {"type": "string"},
                               "llm_confidence": {"type": "number", "minimum": 0, "maximum": 1}},
                "required": ["category_id", "summary_en", "llm_confidence"]}},
        },
        "required": ["category_id", "summary_en", "taluka", "locality", "problem_since", "severity", "urgency",
                     "people_affected", "vulnerability", "sentiment", "danger_words", "missing", "llm_confidence",
                     "other_issues"],
    }
