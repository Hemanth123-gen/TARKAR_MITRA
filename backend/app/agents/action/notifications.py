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
    "otp": {
        "en": "Takrar Mitra code: {code}. Valid for 5 minutes. Do not share it with anyone.",
        "hi": "तक्रार मित्र कोड: {code}. 5 मिनट तक मान्य. किसी को न बताएं.",
        "mr": "तक्रार मित्र कोड: {code}. 5 मिनिटे वैध. कोणालाही सांगू नका.",
    },
    "status": {
        "en": "Takrar Mitra: complaint {gid} is now {status}. Track: {link}",
        "hi": "तक्रार मित्र: शिकायत {gid} की स्थिति अब {status} है। देखें: {link}",
        "mr": "तक्रार मित्र: तक्रार {gid} ची स्थिती आता {status} आहे. पहा: {link}",
    },
    "email_code": {
        "en": "Takrar Mitra: your e-mail check code is {code}. Valid for 5 minutes. Ignore this if it was not you.",
        "hi": "तक्रार मित्र: आपका ई-मेल जांच कोड {code} है। 5 मिनट तक मान्य। यदि यह आपने नहीं किया तो अनदेखा करें।",
        "mr": "तक्रार मित्र: तुमचा ई-मेल तपासणी कोड {code} आहे. 5 मिनिटे वैध. हे तुम्ही केले नसल्यास दुर्लक्ष करा.",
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
