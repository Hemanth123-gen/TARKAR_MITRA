"""Extension 01 on the voice line: the district's ACTIVE rules may ask extra questions for a problem (e.g. "nearest
landmark", "is access blocked?"). After the AI draft, the voice line asks them one at a time (at most MAX_SPOKEN;
the rest stay on the letter) and understands the answer with PLAIN CODE:
  boolean  yes / no words (Marathi, Hindi, English)
  integer  digits (also Devanagari) or number words, inside the allowed range
  enum     the choice words in the three languages
  text     the words as said (landmark)
An answer not understood is asked once more, then left for the letter. Every answer is shown on the letter, where the
citizen checks it before sending, and the server checks it again against the active definitions.
Marathi/Hindi wording: to be reviewed by a native speaker ("review").
"""
from __future__ import annotations

import re

MAX_SPOKEN = 4
_WORD = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)

# spoken question per field [en, mr, hi]   # review
SPOKEN: dict[str, tuple[str, str, str]] = {
    "landmark": ("What is the nearest public landmark, like a school, temple or bus stop?",
                 "जवळची सार्वजनिक खूण कोणती? उदाहरणार्थ शाळा, मंदिर किंवा बस स्टॉप.",
                 "नज़दीकी सार्वजनिक निशानी क्या है? जैसे स्कूल, मंदिर या बस स्टॉप."),
    "affected_sites": ("At how many places is this problem? Please say a number.",
                       "ही अडचण किती ठिकाणी आहे? कृपया आकडा सांगा.",
                       "यह समस्या कितनी जगहों पर है? कृपया संख्या बताइए."),
    "recurring": ("Has this happened before? Please say yes or no.",
                  "हे आधी घडले आहे का? कृपया हो किंवा नाही सांगा.",
                  "क्या यह पहले भी हुआ है? कृपया हाँ या नहीं बताइए."),
    "impact": ("Is it at one place, the whole street, the whole area, or the whole district?",
               "हे एकाच ठिकाणी आहे, संपूर्ण गल्लीत, संपूर्ण परिसरात, की संपूर्ण जिल्ह्यात?",
               "यह एक जगह पर है, पूरी गली में, पूरे इलाके में, या पूरे ज़िले में?"),
    "time_band": ("When did it happen: morning, afternoon or night?",
                  "हे केव्हा घडले: सकाळी, दुपारी की रात्री?",
                  "यह कब हुआ: सुबह, दोपहर या रात?"),
    "access_blocked": ("Is the way or access blocked? Please say yes or no.",
                       "रस्ता किंवा प्रवेश बंद झाला आहे का? कृपया हो किंवा नाही सांगा.",
                       "क्या रास्ता या पहुँच बंद है? कृपया हाँ या नहीं बताइए."),
    "days_seen": ("For how many days has it been like this? Please say a number.",
                  "किती दिवसांपासून असे आहे? कृपया आकडा सांगा.",
                  "कितने दिनों से ऐसा है? कृपया संख्या बताइए."),
    "channel": ("How do you want the reply: on the website, by SMS or by e-mail?",
                "उत्तर कसे हवे: वेबसाइटवर, एसएमएसने की ई-मेलने?",
                "जवाब कैसे चाहिए: वेबसाइट पर, एसएमएस से या ई-मेल से?"),
}
_COL = {"en": 0, "mr": 1, "hi": 2}

YES = {"yes", "yeah", "yep", "haan", "han", "ha", "ho", "hoy", "होय", "हो", "हां", "हाँ", "हा", "जी", "बरोबर",
       "true", "already", "before"}
NO = {"no", "nope", "nahi", "nahin", "nai", "naahi", "नाही", "नहीं", "नही", "ना", "नको", "never", "first",
      "पहिल्यांदा", "पहली"}

UNSURE = {"sure", "know", "maybe", "perhaps", "माहीत", "माहित", "कदाचित", "पता", "शायद"}  # "not sure", "don't know"

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
    "एक": 1, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "सहा": 6, "सात": 7, "आठ": 8, "नऊ": 9, "दहा": 10, "अकरा": 11,
    "बारा": 12, "पंधरा": 15, "वीस": 20, "तीस": 30, "चाळीस": 40, "पन्नास": 50, "शंभर": 100,
    "दो": 2, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "पंद्रह": 15,
    "बीस": 20, "चालीस": 40, "पचास": 50, "सौ": 100,
}
WEEK_WORDS = {"week", "weeks", "आठवडा", "आठवडे", "आठवड्यापासून", "हफ्ता", "हफ्ते", "हफ़्ते", "सप्ताह"}
MONTH_WORDS = {"month", "months", "महिना", "महिने", "महिन्यापासून", "महीना", "महीने"}

CHOICE_WORDS: dict[str, set[str]] = {
    "single": {"one", "single", "only", "एकाच", "एका", "एक", "ठिकाणी", "जगह"},
    "street": {"street", "road", "lane", "गल्ली", "गल्लीत", "रस्ता", "गली", "सड़क"},
    "area": {"area", "locality", "colony", "परिसर", "परिसरात", "भाग", "इलाका", "इलाके", "मोहल्ला"},
    "district": {"district", "जिल्हा", "जिल्ह्यात", "ज़िला", "जिला", "ज़िले", "जिले"},
    "morning": {"morning", "सकाळ", "सकाळी", "सुबह"},
    "afternoon": {"afternoon", "noon", "दुपार", "दुपारी", "दोपहर"},
    "night": {"night", "evening", "रात्र", "रात्री", "रात", "रातको"},
    "portal": {"website", "portal", "site", "online", "वेबसाइट", "वेबसाईट", "पोर्टल"},
    "sms": {"sms", "message", "text", "एसएमएस", "मेसेज", "संदेश"},
    "email": {"email", "mail", "ई", "मेल", "ईमेल", "ई-मेल"},
}
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def spoken(field_id: str, prompt: str, lang: str) -> str:
    row = SPOKEN.get(field_id)
    return row[_COL.get(lang, 0)] if row else prompt


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text or "")]


def _number(text: str) -> int | None:
    digits = re.findall(r"\d+", (text or "").translate(_DEVANAGARI_DIGITS))
    words = _words(text)
    n = int(digits[0]) if digits else next((NUMBER_WORDS[w] for w in words if w in NUMBER_WORDS), None)
    if n is None and set(words) & (WEEK_WORDS | MONTH_WORDS):
        n = 1  # "a week", "one month"
    if n is not None:
        if set(words) & WEEK_WORDS:
            n *= 7
        elif set(words) & MONTH_WORDS:
            n *= 30
    return n


def parse(spec: dict, text: str) -> object | None:
    """The answer as the policy type, or None if it was not understood / out of range."""
    words = set(_words(text))
    kind = spec.get("type")
    if kind == "boolean":
        if words & UNSURE:
            return None
        no, yes = bool(words & NO), bool(words & YES)
        return False if no else True if yes else None  # "no, not before" -> no wins
    if kind == "integer":
        n = _number(text)
        lo, hi = spec.get("min"), spec.get("max")
        if n is None or (lo is not None and n < lo) or (hi is not None and n > hi):
            return None
        return n
    if kind == "enum":
        hits = [c for c in spec.get("choices", []) if words & CHOICE_WORDS.get(c, {c})]
        if len(hits) > 1 and "single" in hits:  # "one street" -> street (the word "one" is not the choice)
            hits.remove("single")
        return hits[0] if len(hits) == 1 else None
    if kind == "text":
        value = re.sub(r"\s+", " ", (text or "").strip(" .,!?।"))
        return value[:200] if len(_words(value)) >= 1 and len(value) >= 2 else None
    return None


def from_since(spec: dict, since_text: str | None) -> int | None:
    """'days_seen' can come from what the citizen already said about since when (e.g. '3 days', 'one week')."""
    if not since_text or spec.get("type") != "integer":
        return None
    return parse(spec, since_text)  # type: ignore[return-value]
