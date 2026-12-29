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
    "walkin_pin": {
        "en": "Takrar Mitra: complaint {gid}. Your PIN is {pin}. Keep it safe.",
        "hi": "तक्रार मित्र: शिकायत {gid}. आपका पिन {pin} है। इसे सुरक्षित रखें।",
        "mr": "तक्रार मित्र: तक्रार {gid}. तुमचा पिन {pin} आहे. तो सुरक्षित ठेवा.",
    },
}


def render(template: str, language: str, **values) -> str:
    texts = TEMPLATES[template]
    return texts.get(language, texts["en"]).format(**values)
