"""The fixed spoken prompts (questions chosen by code, never by the LLM). Played instantly from the audio cache.

The WAV files in audio_cache/<lang>/<key>.wav are generated once with AI4Bharat Indic Parler-TTS by
scripts/generate_prompt_audio.py. Marathi/Hindi wording: to be reviewed by a native speaker (marked "review").
"""
from __future__ import annotations

PROMPTS: dict[str, dict[str, str]] = {
    "mr": {  # review
        "greet": "नमस्कार! तुमची तक्रार सांगा.",
        "ack": "ठीक आहे.",
        "ask_place": "हे कोणत्या गावात किंवा तालुक्यात आहे?",
        "ask_since": "ही अडचण कधीपासून आहे?",
        "ask_problem": "नक्की काय अडचण आहे? उदाहरणार्थ पाणी, रस्ता, वीज किंवा कचरा, ते सांगा.",
        "check_screen": "धन्यवाद. कृपया स्क्रीनवरील तपशील तपासा.",
        "not_heard": "माफ करा, ऐकू आले नाही. कृपया पुन्हा सांगा.",
        "type_instead": "कृपया तुमची तक्रार स्क्रीनवर टाईप करा.",
        "greet_back": "नमस्कार! कृपया तुमची तक्रार सांगा.",
        "ask_name": "तुमचे नाव काय आहे?",
        "please_wait": "धन्यवाद. तुमची तक्रार तयार करत आहे, कृपया थोडा वेळ थांबा.",
        "ask_village": "हे तालुक्यातील कोणत्या गावात किंवा प्रभागात आहे?",
        "ask_taluka": "हे कोणत्या तालुक्यात आहे?",
        "almost_ready": "आणखी काही सेकंद, तुमचे पत्र जवळजवळ तयार आहे.",
    },
    "hi": {  # review
        "greet": "नमस्ते! अपनी शिकायत बताइए.",
        "ack": "ठीक है.",
        "ask_place": "यह किस गाँव या तालुका में है?",
        "ask_since": "यह समस्या कब से है?",
        "ask_problem": "असल में क्या समस्या है? जैसे पानी, सड़क, बिजली या कचरा.",
        "check_screen": "धन्यवाद. कृपया स्क्रीन पर दिया विवरण जाँच लीजिए.",
        "not_heard": "माफ़ कीजिए, सुनाई नहीं दिया. कृपया फिर से बोलिए.",
        "type_instead": "कृपया अपनी शिकायत स्क्रीन पर टाइप कीजिए.",
        "greet_back": "नमस्ते! कृपया अपनी शिकायत बताइए.",
        "ask_name": "आपका नाम क्या है?",
        "please_wait": "धन्यवाद. आपकी शिकायत तैयार हो रही है, कृपया थोड़ा इंतज़ार कीजिए.",
        "ask_village": "उस तालुका में किस गाँव या वार्ड में?",
        "ask_taluka": "यह किस तालुका में है?",
        "almost_ready": "बस कुछ सेकंड और, आपका पत्र लगभग तैयार है.",
    },
    "en": {
        "greet": "Namaste! Please tell me your complaint.",
        "ack": "Okay.",
        "ask_place": "Which village or taluka is this in?",
        "ask_since": "Since when has this problem been there?",
        "ask_problem": "What exactly is the problem? For example water, road, electricity or garbage.",
        "check_screen": "Thank you. Please check the details on your screen.",
        "not_heard": "Sorry, I could not hear that. Please say it again.",
        "type_instead": "Please type your complaint on the screen.",
        "greet_back": "Namaste! Please tell me your complaint.",
        "ask_name": "What is your name?",
        "please_wait": "Thank you. I am preparing your complaint, please wait a moment.",
        "ask_village": "Which village or ward in that taluka?",
        "ask_taluka": "Which taluka is it in?",
        "almost_ready": "Just a few more seconds, your letter is almost ready.",
    },
}

# Indic Parler-TTS speaker per language (named speakers from the model card): a calm, clear voice.
SPEAKER = {"mr": "Sunita", "hi": "Divya", "en": "Mary"}
