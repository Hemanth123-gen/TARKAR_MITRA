"""Prepares citizen notifications (mr / hi / en). Sending happens through the outbox.

Sensitive cases: messages never contain complaint details (rule N-SENSITIVE-NO-DETAILS).
"""
from __future__ import annotations

TEMPLATES = {
    "receipt": {
        "en": "Takrar Mitra: complaint {gid} received. Track status: {link}",
        "hi": "तक्रार मित्र: शिकायत {gid} प्राप्त हुई। स्थिति देखें: {link}",
        "mr": "तक्रार मित्र: तक्रार {gid} प्राप्त झाली. स्थिती पहा: {link}",
    },
    "status": {
        "en": "Takrar Mitra: complaint {gid} is now {status}. Log in to see details: {link}",
        "hi": "तक्रार मित्र: शिकायत {gid} अब {status}। विवरण के लिए लॉग इन करें: {link}",
        "mr": "तक्रार मित्र: तक्रार {gid} आता {status}. तपशीलासाठी लॉग इन करा: {link}",
    },
    "more_info": {
        "en": "Takrar Mitra: complaint {gid} needs a few more details ({fields}). Log in to add them: {link}",
        "hi": "तक्रार मित्र: शिकायत {gid} के लिए कुछ और जानकारी चाहिए ({fields})। जोड़ने के लिए लॉग इन करें: {link}",
        "mr": "तक्रार मित्र: तक्रार {gid} साठी आणखी थोडी माहिती हवी आहे ({fields}). भरण्यासाठी लॉग इन करा: {link}",
    },
    "reminder_confirm": {
        "en": "Takrar Mitra: reminder {n}. The officer marked complaint {gid} as fixed. Is the problem really fixed? "
              "Please answer Yes or No: {link} . Until you answer, your complaint stays open.",
        "hi": "तक्रार मित्र: याद दिलाना {n}। अधिकारी ने शिकायत {gid} को ठीक बताया है। क्या समस्या सच में ठीक हुई? "
              "कृपया हाँ या नहीं बताएँ: {link} । आपके जवाब तक शिकायत खुली रहेगी।",
        "mr": "तक्रार मित्र: आठवण {n}. अधिकाऱ्याने तक्रार {gid} दुरुस्त झाली असे नोंदवले आहे. समस्या खरोखर सुटली का? "
              "कृपया हो किंवा नाही सांगा: {link} . तुमचे उत्तर येईपर्यंत तक्रार उघडी राहील.",
    },
    "reminder_details": {
        "en": "Takrar Mitra: reminder {n}. Complaint {gid} still needs a few details so the officer can act. "
              "Log in to add them: {link}",
        "hi": "तक्रार मित्र: याद दिलाना {n}। शिकायत {gid} के लिए अभी भी कुछ जानकारी चाहिए। जोड़ने के लिए लॉग इन करें: {link}",
        "mr": "तक्रार मित्र: आठवण {n}. तक्रार {gid} साठी अजून थोडी माहिती हवी आहे. भरण्यासाठी लॉग इन करा: {link}",
    },
    "walkin_pin": {
        "en": "Takrar Mitra: complaint {gid}. Your PIN is {pin}. Keep it safe.",
        "hi": "तक्रार मित्र: शिकायत {gid}. आपका पिन {pin} है। इसे सुरक्षित रखें।",
        "mr": "तक्रार मित्र: तक्रार {gid}. तुमचा पिन {pin} आहे. तो सुरक्षित ठेवा.",
    },
}


def render(template: str, language: str, **values) -> str:
    texts = TEMPLATES[template]
    return texts.get(language, texts["en"]).format(**values)
