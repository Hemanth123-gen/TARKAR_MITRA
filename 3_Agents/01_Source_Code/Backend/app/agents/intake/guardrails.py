"""Output filter for AI-written text (plan, section 15: "prompts AND an output filter block liability language").

The prompt already tells the model not to decide approval, rejection or blame. This filter is the second lock:
if the AI's summary still rejects the complaint, blames someone, admits or denies liability, or promises an
outcome, the sentence is replaced with a neutral one built only from the structured fields. Rule ID: G-NO-LIABILITY.
"""
from __future__ import annotations

import re

RULE_ID = "G-NO-LIABILITY"

# English (the summary is always English). Whole-word, case-insensitive.
_PATTERNS = [
    r"\breject(?:s|ed|ing|ion)?\b",
    r"\bden(?:y|ies|ied|ial)\b",
    r"\b(?:invalid|baseless|fake|false|frivolous|bogus)\s+(?:complaint|claim|report)\b",
    r"\b(?:complaint|claim|report)\s+(?:is|was|seems|appears)\s+(?:invalid|baseless|fake|false|frivolous|bogus)\b",
    r"\bnot\s+(?:our|the\s+(?:government|department|council|municipality)'?s?)\s+(?:responsibility|fault|problem)\b",
    r"\b(?:your|citizen'?s?|complainant'?s?)\s+(?:own\s+)?fault\b",
    r"\byou\s+are\s+(?:responsible|to\s+blame)\b",
    r"\bblam(?:e|es|ed|ing)\b",
    r"\bliab(?:le|ility)\b",
    r"\bnegligen(?:t|ce)\b",
    r"\bcompensat(?:e|ed|ion)\b",
    r"\bno\s+action\s+(?:will|can|shall)\s+be\s+taken\b",
    r"\b(?:will|can)\s*not\s+be\s+(?:fixed|resolved|addressed|repaired|helped)\b",
    r"\bcannot\s+be\s+(?:fixed|resolved|addressed|repaired|helped)\b",
    r"\bguarantee(?:d|s)?\b",
    r"\bwill\s+(?:definitely\s+|surely\s+)?be\s+(?:fixed|resolved|repaired)\s+(?:by|within|tomorrow|today)\b",
]
_RX = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def find_liability(text: str | None) -> list[str]:
    """Return the offending phrases (empty list = clean)."""
    if not text:
        return []
    return sorted({m.group(0).lower() for m in _RX.finditer(text)})


def neutral_summary(category_name: str | None, category_id: str, locality: str | None, taluka: str | None) -> str:
    where = ", ".join(p for p in (locality, taluka) if p) or "the place given by the citizen"
    what = category_name or f"category {category_id}"
    return f"Citizen reports a problem about {what} at {where}."
