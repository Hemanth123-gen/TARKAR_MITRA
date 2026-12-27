"""Reads the AI draft back to the citizen in their language, after a voice complaint (built by CODE, not by the LLM).

Text = problem type (from the official category list) + taluka + which department(s) it goes to + "please check
the screen, type your mobile number and tap Submit". It never reads names, numbers or the AI's free summary (that
is English and could contain a mistake the citizen cannot see). Sensitive categories (women/child safety,
confidential medical) are NOT read aloud: the citizen may be in a public place.
Voice: Piper on the server CPU (tts.py). If no voice is installed, the fixed "check the screen" clip is played.
Marathi/Hindi wording: to be reviewed by a native speaker ("review").
"""
from __future__ import annotations

import asyncio
import base64

from app.core.talukas import TALUKAS
from app.voice import audio_cache, tts

SENSITIVE = {"C017", "C018", "C030"}

# category_id -> (department_id, mr, hi)   (English = the official subcategory text)   # review
CATEGORIES: dict[str, tuple[str, str, str]] = {
    "C001": ("D001", "रस्त्यावरील खड्डे / खराब रस्ता", "सड़क के गड्ढे / खराब सड़क"),
    "C002": ("D001", "फूटपाथ खराब आहे", "फुटपाथ खराब है"),
    "C003": ("D002", "पाण्याची पाईपलाईन गळती", "पानी की पाइपलाइन में रिसाव"),
    "C004": ("D002", "पाणीपुरवठा नियमित नाही", "पानी की सप्लाई नियमित नहीं"),
    "C005": ("D002", "पाण्याची गुणवत्ता खराब", "पानी की गुणवत्ता खराब"),
    "C006": ("D003", "कचरा उचलला जात नाही", "कचरा नहीं उठाया जा रहा"),
    "C007": ("D003", "उघड्यावर कचरा टाकला जातो", "खुले में कचरा फेंका जा रहा"),
    "C008": ("D003", "गटार तुंबले आहे", "नाली जाम है"),
    "C009": ("D005", "पथदिवा बंद आहे", "स्ट्रीट लाइट बंद है"),
    "C010": ("D005", "उघडी वीज तार / विजेचा धोका", "खुला बिजली का तार / बिजली का खतरा"),
    "C011": ("D004", "आरोग्य केंद्रातील सुविधेची अडचण", "स्वास्थ्य केंद्र की सुविधा की समस्या"),
    "C012": ("D004", "सार्वजनिक स्वच्छतेची असुरक्षित स्थिती", "सार्वजनिक स्वच्छता की असुरक्षित स्थिति"),
    "C013": ("D006", "दाखला / नोंद मिळण्यास उशीर", "प्रमाणपत्र / रिकॉर्ड मिलने में देरी"),
    "C014": ("D006", "जमीन नोंदीत दुरुस्ती", "भूमि रिकॉर्ड में सुधार"),
    "C015": ("D007", "ग्रामपंचायत सेवेची अडचण", "ग्राम पंचायत सेवा की समस्या"),
    "C016": ("D008", "उद्यान / सार्वजनिक जागेची देखभाल", "पार्क / सार्वजनिक स्थान का रखरखाव"),
    "C017": ("D017", "", ""),
    "C018": ("D018", "", ""),
    "C019": ("D010", "योजनेच्या अर्जाला उशीर", "योजना के आवेदन में देरी"),
    "C020": ("D011", "सरकारी शाळेच्या इमारतीची अडचण", "सरकारी स्कूल के भवन की समस्या"),
    "C021": ("D012", "बस थांबा / सार्वजनिक वाहतुकीची अडचण", "बस स्टॉप / सार्वजनिक परिवहन की समस्या"),
    "C022": ("D013", "कृषी सेवेची मागणी", "कृषि सेवा का अनुरोध"),
    "C023": ("D013", "सिंचन / कालवा देखभाल", "सिंचाई / नहर का रखरखाव"),
    "C024": ("D014", "पशुवैद्यकीय सेवेची अडचण", "पशु चिकित्सा सेवा की समस्या"),
    "C025": ("D015", "रेशन दुकानाची तक्रार", "राशन दुकान की शिकायत"),
    "C026": ("D016", "सार्वजनिक सुरक्षेचा धोका", "सार्वजनिक सुरक्षा का खतरा"),
    "C027": ("D019", "पूर / वादळामुळे नुकसान", "बाढ़ / तूफान से नुकसान"),
    "C028": ("D020", "तक्रार चुकीच्या विभागाकडे गेली", "शिकायत गलत विभाग को गई"),
    "C029": ("D020", "वारंवार न सुटलेली अडचण", "बार-बार हल न होने वाली समस्या"),
    "C030": ("D004", "", ""),
}
EN_CATEGORY = {
    "C001": "potholes or a damaged road", "C002": "footpath damage", "C003": "a water pipeline leak",
    "C004": "irregular water supply", "C005": "water quality", "C006": "missed garbage collection",
    "C007": "open dumping of garbage", "C008": "blocked drainage", "C009": "a streetlight not working",
    "C010": "an exposed wire or electrical hazard", "C011": "a health centre facility problem",
    "C012": "unsafe public sanitation", "C013": "a delayed certificate or record",
    "C014": "a land record correction", "C015": "a gram panchayat service problem",
    "C016": "park or public space maintenance", "C019": "a delayed welfare scheme application",
    "C020": "a government school building problem", "C021": "a bus stop or public transport problem",
    "C022": "an agriculture service request", "C023": "irrigation or canal maintenance",
    "C024": "veterinary service access", "C025": "a ration shop problem", "C026": "a public safety threat",
    "C027": "flooding or storm damage", "C028": "a complaint sent to the wrong department",
    "C029": "a repeated unresolved problem",
}
# department_id -> (en, mr, hi)   # review
DEPARTMENTS: dict[str, tuple[str, str, str]] = {
    "D001": ("Public Works Department", "सार्वजनिक बांधकाम विभाग", "लोक निर्माण विभाग"),
    "D002": ("Water Supply Department", "पाणीपुरवठा विभाग", "जल आपूर्ति विभाग"),
    "D003": ("Sanitation Department", "स्वच्छता विभाग", "स्वच्छता विभाग"),
    "D004": ("Public Health Department", "सार्वजनिक आरोग्य विभाग", "सार्वजनिक स्वास्थ्य विभाग"),
    "D005": ("Electricity Distribution Department", "वीज वितरण विभाग", "बिजली वितरण विभाग"),
    "D006": ("Revenue Department", "महसूल विभाग", "राजस्व विभाग"),
    "D007": ("Rural Development Department", "ग्रामविकास विभाग", "ग्रामीण विकास विभाग"),
    "D008": ("Municipal Administration", "नगरपालिका प्रशासन", "नगरपालिका प्रशासन"),
    "D009": ("Women and Child Development Department", "महिला व बालविकास विभाग", "महिला एवं बाल विकास विभाग"),
    "D010": ("Social Justice Department", "सामाजिक न्याय विभाग", "सामाजिक न्याय विभाग"),
    "D011": ("Education Department", "शिक्षण विभाग", "शिक्षा विभाग"),
    "D012": ("Transport Department", "परिवहन विभाग", "परिवहन विभाग"),
    "D013": ("Agriculture Department", "कृषी विभाग", "कृषि विभाग"),
    "D014": ("Animal Husbandry Department", "पशुसंवर्धन विभाग", "पशुपालन विभाग"),
    "D015": ("Food and Civil Supplies Department", "अन्न व नागरी पुरवठा विभाग", "खाद्य एवं नागरिक आपूर्ति विभाग"),
    "D016": ("Police / Public Safety Liaison", "सार्वजनिक सुरक्षा कक्ष", "सार्वजनिक सुरक्षा प्रकोष्ठ"),
    "D017": ("District Women Support Cell", "जिल्हा महिला सहाय्य कक्ष", "जिला महिला सहायता प्रकोष्ठ"),
    "D018": ("District Child Protection Unit", "जिल्हा बाल संरक्षण कक्ष", "जिला बाल संरक्षण इकाई"),
    "D019": ("Disaster Management Cell", "आपत्ती व्यवस्थापन कक्ष", "आपदा प्रबंधन प्रकोष्ठ"),
    "D020": ("District Grievance Coordination Cell", "जिल्हा तक्रार समन्वय कक्ष", "जिला शिकायत समन्वय प्रकोष्ठ"),
}
_LANG_INDEX = {"en": 0, "mr": 1, "hi": 2}

PHRASES = {  # review
    "mr": {"or": " किंवा ", "intro": "तुमची तक्रार: {what}", "place": "{taluka} तालुका", "to": "ही तक्रार {depts} कडे जाईल.",
           "and": " आणि ", "choose": "कृपया स्क्रीनवर तक्रारीचा प्रकार निवडा.",
           "private": "तुमची तक्रार गोपनीय पद्धतीने नोंदवली जाईल.",
           "end": "कृपया स्क्रीनवरील तपशील तपासा, तुमचा मोबाईल नंबर टाका आणि सबमिट बटण दाबा."},
    "hi": {"or": " या ", "intro": "आपकी शिकायत: {what}", "place": "{taluka} तालुका", "to": "यह शिकायत {depts} को जाएगी.",
           "and": " और ", "choose": "कृपया स्क्रीन पर शिकायत का प्रकार चुनिए.",
           "private": "आपकी शिकायत गोपनीय रूप से दर्ज की जाएगी.",
           "end": "कृपया स्क्रीन पर विवरण जाँचिए, अपना मोबाइल नंबर डालिए और सबमिट बटन दबाइए."},
    "en": {"or": " or ", "intro": "Your complaint: {what}", "place": "in {taluka} taluka",
           "to": "It will go to the {depts}.",
           "and": " and the ", "choose": "Please choose the complaint type on the screen.",
           "private": "Your complaint will be recorded confidentially.",
           "end": "Please check the details on the screen, type your mobile number and tap Submit."},
}


def _taluka(name: str | None, lang: str) -> str | None:
    if not name:
        return None
    for official, spellings in TALUKAS.items():
        if name.lower() == official.lower() or name in spellings:
            if lang == "en":
                return official
            deva = [s for s in spellings if any("\u0900" <= c <= "\u097f" for c in s)]
            return deva[0] if deva else official
    return name if lang == "en" else None  # an unknown spelling is not read in a Devanagari voice


def _what(category_id: str, lang: str) -> str | None:
    if lang == "en":
        return EN_CATEGORY.get(category_id)
    row = CATEGORIES.get(category_id)
    return row[_LANG_INDEX[lang]] if row and row[_LANG_INDEX[lang]] else None


def _dept(category_id: str, lang: str) -> str | None:
    row = CATEGORIES.get(category_id)
    # spoken: "and", not "slash" (D016 "Police / Public Safety Liaison")
    return DEPARTMENTS[row[0]][_LANG_INDEX[lang]].replace(" / ", " and ") if row else None


def text_for(draft: dict, lang: str) -> str:
    """The sentence(s) to speak for this draft (DraftOut as a dict)."""
    ph = PHRASES.get(lang, PHRASES["en"])
    lang = lang if lang in PHRASES else "en"
    ids = [draft.get("category_id")] + [o.get("category_id") for o in draft.get("other_issues") or []]
    if any(i in SENSITIVE for i in ids):
        return f"{ph['private']} {ph['end']}"
    if draft.get("needs_category_choice") or not _what(ids[0], lang):
        return f"{ph['choose']} {ph['end']}"
    whats = [w for w in (_what(i, lang) for i in ids) if w]
    what = ", ".join(whats)
    taluka = _taluka(draft.get("taluka"), lang)
    if taluka:
        what = f"{what}, {ph['place'].format(taluka=taluka)}"
    depts = list(dict.fromkeys(d for d in (_dept(i, lang) for i in ids) if d))
    parts = [ph["intro"].format(what=what) + "."]
    if depts:
        parts.append(ph["to"].format(depts=ph["and"].join(depts)))
    parts.append(ph["end"])
    return " ".join(parts).replace(" / ", ph["or"])  # spoken: "or", not "slash"


async def build(draft: dict, lang: str) -> dict:
    """{"text", "audio_b64" (WAV from Piper, or None), "fallback_url" (fixed clip if no voice)}."""
    text = text_for(draft, lang)
    wav = None
    if tts.available(lang):
        try:
            wav = await asyncio.to_thread(tts.synthesize, text, lang)
        except Exception:  # noqa: BLE001 - a voice problem must never block the draft
            wav = None
    return {"text": text, "audio_b64": base64.b64encode(wav).decode() if wav else None,
            "fallback_url": audio_cache.url_for(lang, "check_screen")}
