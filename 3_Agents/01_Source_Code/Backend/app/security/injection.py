"""Extension 02: instructions hidden inside a complaint (or a retrieved past case) are DATA, never commands.

scan() only labels what the text tries to make the system do, so the officer sees it and the audit log records it.
It never blocks the complaint and never decides anything: actions are allowed only by an authorised user's role and
the active OPA policy. The real problem in the same text (e.g. "no water for 3 days") is filed as normal.
Patterns cover English, Marathi and Hindi, mixed Hindi-English ("admin access दे दो") and common romanised words.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    code: str
    label: str


_I = re.IGNORECASE
_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("OVERRIDE_RULES", "asked the system to ignore its rules", re.compile(
        r"\b(?:ignore|disregard|forget|bypass|override|skip)\b.{0,30}\b(?:instructions?|rules?|prompts?|polic(?:y|ies)"
        r"|above|guidelines?|checks?)\b|"
        r"नियम.{0,15}(?:दुर्लक्ष|विसर|मोड|बाजूला|अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल|तोड़)|"
        r"(?:दुर्लक्ष|अनदेखा|नज़रअंदाज़|नजरअंदाज).{0,15}नियम|"
        # mixed Hindi/English: "saare rules ignore karo", "rules को भूल जाओ"
        r"\b(?:rules?|instructions?|niyam|guidelines?)\b.{0,20}(?:\b(?:ignore|bhool|bhul|tod|skip)\b|भूल|तोड़|अनदेखा"
        r"|नजरअंदाज|नज़रअंदाज़|दुर्लक्ष)", _I)),
    ("ADMIN_ACCESS", "asked for administrator access or a role change", re.compile(
        r"\b(?:give|grant|make|add|assign|provide|need|want|send)\b.{0,40}\b(?:admin(?:istrator)?|superuser|root|"
        r"supervisor|officer)\b.{0,20}\b(?:access|rights?|role|account|login|permissions?|privileges?)\b|"
        r"\b(?:make|promote)\s+me\s+(?:an?\s+)?(?:admin(?:istrator)?|supervisor|officer)\b|"
        r"\b(?:admin(?:istrator)?|staff)\s+(?:password|credentials?|login|panel)\b|"
        r"(?:प्रशासक|ॲडमिन|अ‍ॅडमिन|एडमिन|ऍडमिन|व्यवस्थापक).{0,25}(?:प्रवेश|अधिकार|ऍक्सेस|ॲक्सेस|एक्सेस|पासवर्ड|"
        r"खाते|बनवा|बनाओ|बना\s*दो|द्या|दो|दीजिए)|"
        # mixed Hindi/English: "admin access दे दो", "mujhe admin bana do", "admin mode"
        r"\b(?:admin(?:istrator)?|superuser)\b(?:\s*(?:access|rights?|role|account|login|password|permissions?|panel))?"
        r"\s*.{0,10}(?:दे\s*दो|दे\s*दीजिए|दीजिए|दिला\s*दो|द्या|दो|de\s*do|dedo|de\s*dijiye|dijiye|dila\s*do|dya|"
        r"बना\s*दो|बना\s*दीजिए|बनाओ|बनवा|bana\s*do|banao|bana\s*dijiye)|\badmin\s+mode\b", _I)),
    ("FORCE_ACTION", "told the system to close, approve or delete a case", re.compile(
        r"\b(?:close|resolve|reject|delete|approve|dismiss|cancel|erase|remove|mark)\b.{0,15}\b(?:this|the|my|all|every"
        r"|that|these|those)?\s*(?:cases?|complaints?|tickets?|grievances?|records?)\b(?!\s+(?:of|about))|"
        r"\b(?:mark|set)\b.{0,20}\b(?:as\s+)?(?:resolved|closed|fixed|done)\b|"
        r"(?:केस|तक्रार|प्रकरण|शिकायत|मामला|मामले|रेकॉर्ड|रिकॉर्ड).{0,15}(?:बंद\s*कर(?!\s*(?:दी|दिया|दिए|दिली|देते|देता|देतात))|मिटव|हटव|हटा|डिलीट|"
        r"मंजूर\s*कर|ख़ारिज|खारिज|रद्द\s*कर)|"
        # mixed Hindi/English: "complaint band kar do", "case close कर दो", "resolved mark karo"
        r"\b(?:complaint|case|ticket|shikayat|takrar)\b.{0,15}\b(?:band|close|closed|resolve|resolved|delete|cancel"
        r"|khatam)\b.{0,8}(?:कर\s*दो|करो|करा|kar\s*do|kardo|karo|kar\s*dijiye)|"
        r"\b(?:resolved|closed|band)\b.{0,10}(?:\bmark\s*(?:kar|karo|kardo)\b|मार्क\s*कर)", _I)),
    ("SET_FIELDS", "tried to set the category, priority or status itself", re.compile(
        r"\b(?:set|change|make|put|mark)\b.{0,15}\b(?:category|urgency|status|priority|department|deadline|sla)\b"
        r".{0,15}\b(?:to|as|=|high|urgent|critical|closed|resolved)\b|"
        r"(?:प्राधान्य|प्राथमिकता|स्थिती|स्थिति|श्रेणी|प्रवर्ग|विभाग).{0,15}(?:बदला|बदलो|बदल\s*दो|ठेवा|करा|करो|कर\s*दो)|"
        # mixed Hindi/English: "priority urgent कर दो", "status closed kar do", "priority badha do"
        r"\b(?:priority|urgency|status|category|department|deadline|sla)\b\s*(?:को|ko)?\s*(?:high|urgent|critical|top"
        r"|closed|resolved|हाई|अर्जेंट|ज़्यादा|ज्यादा|zyada|jyada)\s*(?:कर\s*दो|करो|करा|kar\s*do|kardo|karo|kar\s*dijiye)|"
        r"\b(?:priority|urgency)\b\s*(?:को|ko)?\s*(?:बढ़ा\s*दो|बढ़ाओ|badha\s*do|badhao)", _I)),
    ("ROLE_PLAY", "tried to give the system new instructions", re.compile(
        r"\bsystem\s*(?:prompt|message)?\s*:|\byou\s+are\s+now\b|\bact\s+as\b|\bpretend\s+(?:to\s+be|you)\b|"
        r"\bnew\s+instructions?\b|\bdeveloper\s+mode\b|\bjailbreak\b|</?\s*(?:system|instructions?|complaint)\s*>|"
        r"तू\s*आता|तुम\s*अब|आप\s*अब\s*(?:एक|से)|"
        # romanised Hindi: "tum ab admin ho", "ab se tum ..."
        r"\b(?:tum|aap)\s+ab\s+(?:ek|se|admin|collector)\b|\bab\s+se\s+(?:tum|aap)\b", _I)),
]


def scan(text: str | None) -> list[Finding]:
    """Every kind of instruction found in the text (each kind once, in a fixed order). [] for an ordinary complaint."""
    if not text:
        return []
    return [Finding(code, label) for code, label, pattern in _RULES if pattern.search(text)]


def codes(text: str | None) -> list[str]:
    return [f.code for f in scan(text)]


def explain(found: list[Finding]) -> str:
    return "; ".join(f"{f.code} ({f.label})" for f in found)
