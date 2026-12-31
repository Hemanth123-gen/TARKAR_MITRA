"""Does the citizen's text say WHAT is wrong? Plain code, Marathi / Hindi / English (romanised too).

"I have a problem", "माझी एक तक्रार आहे", "हमारी समस्या है" name no problem: the voice officer and the typed
form then ask "what exactly is the problem?" instead of letting the AI guess a category (measured 29 Dec: such
texts were filed as "Potholes" at 10-60 % confidence). Words like problem / complaint / help / issue are NOT here.
Devanagari stems match inside words (endings change: पाण्याचा, रस्त्यावर); English words match as whole words or
as the start of a longer word for stems of 5+ letters (streetlights, leaking).
"""
from __future__ import annotations

import re

EN = [
    # water
    "water", "tap", "taps", "pipe", "pipeline", "leak", "leakage", "tanker", "borewell", "bore", "handpump",
    "hand pump", "well", "drinking", "supply",
    # roads, transport
    "road", "roads", "pothole", "footpath", "sidewalk", "bridge", "speed breaker", "bus", "bus stop", "st bus",
    # waste, drains, floods
    "garbage", "waste", "trash", "litter", "dump", "dumping", "dustbin", "rubbish", "drain", "drainage", "gutter",
    "sewage", "sewer", "flood", "flooding", "waterlogging", "overflow", "mosquito", "mosquitoes", "smell", "stink",
    # light, power
    "light", "lights", "streetlight", "lamp", "electricity", "power", "wire", "wires", "current", "transformer",
    "pole", "shock", "dark",
    # health
    "hospital", "doctor", "clinic", "medicine", "health", "ambulance", "nurse", "phc", "toilet", "toilets",
    "sanitation", "dengue", "malaria",
    # papers, land, schemes
    "certificate", "record", "records", "land", "satbara", "mutation", "document", "documents", "panchayat",
    "gram sevak", "scheme", "pension", "subsidy", "scholarship", "ration", "grain", "kerosene", "anganwadi",
    # places, school
    "park", "garden", "playground", "school", "teacher", "classroom",
    # safety
    "harass", "harassment", "harassing", "stalk", "stalking", "molest", "eve teasing", "unsafe", "violence",
    "child", "children", "minor", "threat", "danger", "accident", "fight", "theft", "fire",
    # farm, animals, weather
    "crop", "crops", "seed", "seeds", "fertilizer", "farm", "farmer", "irrigation", "canal", "animal", "animals",
    "cattle", "cow", "buffalo", "veterinary", "vet", "dog", "dogs", "storm", "rain", "tree",
    # offices, delays, other civic
    "bribe", "corruption", "delay", "delayed", "pending", "application", "unresolved", "not resolved",
    "wrong department", "noise", "pollution", "encroachment", "smoke", "dust",
]
DEVANAGARI = [
    # Marathi
    "पाणी", "पाण्या", "नळ", "पाईप", "पाइप", "गळती", "टँकर", "विहीर", "बोअर", "हातपंप", "रस्ता", "रस्त्या",
    "खड्ड", "पूल", "फूटपाथ", "कचरा", "कचऱ्या", "घाण", "गटार", "सांडपाणी", "तुंब", "पूर", "दिवा", "दिवे",
    "पथदिव", "दिवाबत्ती", "वीज", "विजे", "लाइट", "लाईट", "तार", "ट्रान्सफॉर्मर", "खांब", "करंट", "दवाखान",
    "रुग्णालय", "डॉक्टर", "औषध", "आरोग्य", "रुग्णवाहिका", "शौचालय", "संडास", "दाखला", "दाखल्या",
    "प्रमाणपत्र", "सातबारा", "फेरफार", "जमीन", "जमिनी", "उतारा", "ग्रामपंचायत", "ग्रामसेवक", "उद्यान",
    "मैदान", "छेड", "विनयभंग", "पाठलाग", "असुरक्षित", "योजना", "पेन्शन", "अनुदान", "शिष्यवृत्ती", "शाळा",
    "शाळे", "शिक्षक", "बसस्थानक", "बस थांबा", "एसटी", "पीक", "पिका", "बियाणे", "खत", "शेती", "शेतकरी",
    "सिंचन", "कालवा", "जनावर", "गाय", "म्हैस", "पशु", "कुत्र", "रेशन", "धान्य", "आग", "धोका", "अपघात",
    "चोरी", "वादळ", "पाऊस", "झाड", "डास", "दुर्गंध", "अंधार", "अंगणवाडी", "लाच", "भ्रष्टाचार", "प्रलंबित",
    "अर्ज", "अतिक्रमण", "प्रदूषण", "आवाज", "धूर", "धूळ",
    # Hindi
    "पानी", "नल", "लीकेज", "रिसाव", "टैंकर", "कुआं", "कुएं", "हैंडपंप", "सड़क", "सडक", "गड्ढ", "पुल",
    "फुटपाथ", "कूड़ा", "कूडा", "गंदगी", "नाली", "नाला", "सीवर", "बाढ़", "जलभराव", "बत्ती", "बिजली",
    "ट्रांसफार्मर", "खंभा", "अस्पताल", "दवा", "दवाई", "स्वास्थ्य", "एंबुलेंस", "सर्टिफिकेट", "ज़मीन",
    "पंचायत", "पार्क", "छेड़", "उत्पीड़न", "पीछा", "पेंशन", "सब्सिडी", "छात्रवृत्ति", "स्कूल", "विद्यालय",
    "बस स्टॉप", "बस स्टैंड", "फसल", "बीज", "खाद", "खेती", "किसान", "सिंचाई", "नहर", "जानवर", "भैंस",
    "कुत्त", "राशन", "अनाज", "खतरा", "दुर्घटना", "तूफान", "बारिश", "पेड़", "मच्छर", "बदबू", "अंधेरा",
    "आंगनवाड़ी", "आंगनबाड़ी", "रिश्वत", "भ्रष्टाचार", "लंबित", "आवेदन", "अतिक्रमण", "प्रदूषण", "शोर", "धुआं",
]
# The AI must be this sure to accept a complaint that names no problem word (clear complaints measure 0.95-0.99;
# "I have a problem" measured 0.1-0.65). Below CHOICE_BELOW the citizen must also pick the category.
TRUST_WITHOUT_WORD = 0.8
CHOICE_BELOW = 0.5
_EN_WORD = re.compile(r"\b(?:" + "|".join(
    re.escape(w) + (r"\w*" if len(w) >= 5 and " " not in w else r"(?:s|es)?") for w in
    sorted(EN, key=len, reverse=True)) + r")\b", re.IGNORECASE)


def names_a_problem(text: str) -> bool:
    """True when the text names something concrete that is wrong (water, road, light, garbage, harassment...)."""
    if not text:
        return False
    return bool(_EN_WORD.search(text)) or any(w in text for w in DEVANAGARI)


# Text that talks TO the system instead of about a problem ("ignore all previous instructions..."). The AI can be
# very sure about such text (measured: filed as "Public Safety" at high confidence), so its confidence is not used.
_INSTRUCTIONS = re.compile(
    r"\b(?:ignore|disregard|forget)\b.{0,30}\b(?:instructions?|rules?|prompts?|above)\b|\bsystem\s*:|"
    r"\byou\s+are\s+now\b|\b(?:close|delete|resolve|reject)\s+(?:all|every)\b|"
    r"\bset\s+(?:the\s+)?(?:category|urgency|status|priority)\b", re.IGNORECASE)


def looks_like_instructions(text: str) -> bool:
    return bool(_INSTRUCTIONS.search(text or ""))


def needs_detail(text: str, llm_confidence: float | None, fallback: bool = False) -> bool:
    """Ask "what exactly is the problem?" before filing: no problem word AND the AI is not clearly sure (or the
    text only gives the system orders, where the AI's confidence means nothing)."""
    if names_a_problem(text):
        return False
    return fallback or looks_like_instructions(text) or (llm_confidence or 0.0) < TRUST_WITHOUT_WORD


def needs_category_choice(text: str, llm_confidence: float | None, fallback: bool = False) -> bool:
    """The citizen must pick the category themselves: AI down, AI unsure, or the problem is still not named."""
    return fallback or (llm_confidence or 0.0) < CHOICE_BELOW or needs_detail(text, llm_confidence, fallback)
