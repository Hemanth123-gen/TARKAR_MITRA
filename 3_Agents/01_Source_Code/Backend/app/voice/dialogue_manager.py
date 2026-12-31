"""Chooses the next spoken question with PLAIN CODE (no LLM on the reply path, plan rule for the 1 s reply).

The AI writes the draft IN PARALLEL: it starts as soon as the problem is clear (websocket.py), and while it works
the code asks the taluka, then the village/ward in that taluka (only what was not said yet), then the citizen's
NAME. After the name the AI draft decides the last questions, each asked at most once: more about the problem if
the AI found it unclear (the AI then runs again), since when if the AI found it missing. Then "please wait", and
the draft (usually already written) is read aloud (readback.py); the citizen checks it, types the mobile number
and taps Submit. Taluka (matched by code to the Nanded list), village and since-when answers are added to the
draft. A turn that is only a greeting gets a greeting back; a turn not understood gets "please say it again".
The name is kept apart: it never goes into the complaint text. Keyword lists: Marathi, Hindi, English.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core import fields, problem_words, talukas
from app.core.talukas import TALUKAS
from app.voice import policy_questions

MAX_NOT_HEARD = 2
UNSURE_BELOW = 0.4               # AI confidence under this (or no category at all): ask once more about the problem
MAX_GREETINGS = 1                 # answer one bare greeting; after that every turn counts as the complaint

GREETINGS = {"नमस्कार", "नमस्ते", "नमस्कारम्", "राम", "जय", "महाराष्ट्र", "हॅलो", "हेलो", "हलो", "हाय", "साहेब", "सर",
             "मॅडम", "जी", "जी.", "प्रणाम", "hello", "hi", "hey", "namaste", "namaskar", "good", "morning", "afternoon",
             "evening", "sir", "madam", "ji"}
# words around a spoken name ("my name is ...", "माझे नाव ... आहे", "मेरा नाम ... है")
NAME_FILLER = {"my", "name", "is", "i", "am", "it's", "its", "this", "माझे", "माझं", "माझा", "नाव", "आहे", "मी",
               "मेरा", "नाम", "है", "मैं", "हूँ", "हूं", "जी"}

# words that name a LOCATION an officer can find (a road or "near the market" alone is not enough)
PLACE_WORDS = ["village", "ward", "colony", "nagar", "taluka", "tehsil",
               "गाव", "गावात", "गावा", "वार्ड", "प्रभाग", "नगर", "कॉलनी", "तालुका", "तालुक्यात",
               "गाँव", "गांव", "मोहल्ला", "मोहल्ले", "बस्ती", "तहसील"]
SINCE_WORDS = ["day", "days", "week", "weeks", "month", "months", "year", "years", "since", "yesterday", "today",
               "दिवस", "दिवसांपासून", "दिवसापासून", "आठवडा", "आठवड्यापासून", "आठवडाभर", "महिना", "महिन्यापासून",
               "वर्ष", "काल", "परवा", "पासून", "दिन", "दिनों", "हफ्ते", "हफ्ता", "हफ़्ते", "सप्ताह", "महीने", "महीना",
               "साल", "कल", "से"]
_WORD = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def has_taluka(text: str) -> bool:
    low = text.lower()
    return any(any(v in low for v in names) for names in TALUKAS.values())


# words that say WHICH village / ward inside a taluka (the taluka name alone is too wide for the officer)
VILLAGE_WORDS = ["village", "ward", "colony", "nagar", "गाव", "गावात", "गावा", "वार्ड", "प्रभाग", "नगर", "कॉलनी",
                 "गाँव", "गांव", "गाँवों", "मोहल्ला", "मोहल्ले", "बस्ती", "वाडी", "वस्ती"]


# "our village", "आमच्या गावात", "हमारे गाँव में" say THAT it is a village, not WHICH one
NOT_A_NAME = {"our", "my", "the", "this", "that", "a", "in", "of", "same", "whole", "nearby", "next", "every",
              "आमच्या", "आमचे", "आमचा", "आमची", "माझ्या", "माझे", "या", "त्या", "ह्या", "आपल्या", "सगळ्या", "पूर्ण",
              "हमारे", "हमारा", "हमारी", "मेरे", "मेरा", "मेरी", "इस", "उस", "यह", "वह", "पूरे", "पूरा", "अपने", "में",
              "पास", "जवळ", "जवळच्या", "शेजारच्या",
              # little words that are never a name ("…येत नाही गाव…" is not the village "नाही")
              "नाही", "आहे", "होते", "आणि", "पण", "तर", "नहीं", "है", "था", "और", "पर", "तो", "भी",
              "not", "is", "was", "and", "but", "no", "yes", "there", "here", "also"} | set(VILLAGE_WORDS)


def village_phrase(text: str) -> str | None:
    """'Kapshi village' / 'कापशी गावात' / 'ward 4' -> the words naming the place; None for 'our village'.
    Only the word BEFORE the village word counts as its name (the word after is usually not a name:
    'गावात पाणी', 'village is'), plus a ward number. Unsure -> None, so the village question is asked."""
    words = _words(text)
    for i, w in enumerate(words):
        if not any(w == v or w.startswith(v) for v in VILLAGE_WORDS):
            continue
        if i > 0 and words[i - 1] not in NOT_A_NAME and not words[i - 1].isdigit():
            return f"{words[i - 1]} {w}"
        if i + 1 < len(words) and words[i + 1].isdigit() and w in ("ward", "वार्ड", "प्रभाग"):
            return f"{w} {words[i + 1]}"
    return None


def has_village(text: str) -> bool:
    return village_phrase(text) is not None


def has_place(text: str) -> bool:
    return has_taluka(text) or any(w in text.lower() for w in PLACE_WORDS)


def has_since(text: str) -> bool:
    words = set(_words(text))
    return any(w in words for w in SINCE_WORDS) or bool(re.search(r"\d+\s*(?:दिवस|दिन|day|week|हफ्ते)", text))


def has_problem(text: str) -> bool:
    """Long enough to be a complaint (4+ words)."""
    return len(_words(text)) >= 4


def names_problem(text: str) -> bool:
    """Says WHAT is wrong: a problem word (water, road, light, garbage...) and at least 2 words ("पाणी नाही").
    "I have a problem, please help" is long but names nothing: the officer asks what exactly the problem is."""
    return len(_words(text)) >= 2 and problem_words.names_a_problem(text)


def is_greeting(text: str) -> bool:
    """Only greeting words, nothing about a problem (e.g. "नमस्कार साहेब", "hello madam", "राम राम")."""
    words = _words(text)
    return 0 < len(words) <= 4 and all(w in GREETINGS for w in words)


def clean_name(text: str) -> str | None:
    """The name from "माझे नाव सुनील पाटील आहे" -> "सुनील पाटील". None if nothing usable is left."""
    words = [w for w in re.findall(r"[^\s.,!?।]+", text) if w.lower() not in NAME_FILLER]
    name = " ".join(words[:4]).strip()
    return name[:80] if len(name) >= 2 else None


AI_CHECK = "ai_check"  # not a prompt: the code questions are done, websocket.py asks the AI draft what is missing
AGAIN = "again:"      # "again:<question>": say "please say it again", then the same question once more
POLICY = "policy:"    # "policy:<field_id>": a question of the active district rules (Extension 01), spoken by Piper
MAX_AGAIN = 2         # an unclear answer is asked again at most twice; then go on (everything can be fixed on screen)


# words that are never a place name: chatter, politeness, filler ("you want it?" is not a village)
FILLER = {"you", "it", "i", "we", "they", "he", "she", "what", "want", "okay", "ok", "hello", "hi", "thank", "thanks",
          "sorry", "please", "yes", "yeah", "hmm", "umm", "so", "just", "very", "much", "know", "think", "go", "going",
          "for", "to", "with", "from", "about", "joining", "coming", "doing", "watching", "do", "did", "can", "will",
          "be", "am", "are", "have", "has", "had", "me", "your", "him", "her", "them", "us", "one", "all", "any",
          "हो", "हां", "हाँ", "जी", "धन्यवाद", "माफ", "करा", "कृपया", "ठीक", "बरं", "अच्छा", "शुक्रिया", "क्या", "काय"}


def village_answer_ok(text: str) -> bool:
    """An answer to "which village / ward": a short answer with a real name or a ward number (not only "our
    village", not chatter like "thank you" or "you want it?")."""
    words = _words(text)
    if not words or len(words) > 8:
        return False
    return any(w.isdigit() or (len(w) >= 2 and w not in NOT_A_NAME and w not in FILLER and w not in GREETINGS)
               for w in words)


def since_answer_ok(text: str) -> bool:
    return has_since(text) or any(ch.isdigit() for ch in text)


@dataclass
class Dialogue:
    """A FIXED order, one question at a time; an unclear answer gets "please say it again" + the same question.

    complaint (clear = names what is wrong, e.g. water / road / light; "I have a problem" is asked "what exactly is
    the problem?") -> AI starts writing the draft in parallel -> taluka (if not said) ->
    village / ward in it (if not said) -> name -> AI_CHECK: more about the problem if the AI found it unclear
    (the AI then runs again), since when if it is truly missing -> "please wait" -> the draft is read aloud."""

    lang: str
    turns: list[str] = field(default_factory=list)            # the complaint in the citizen's own words
    places: dict[str, str] = field(default_factory=dict)      # answers to ask_taluka / ask_village
    since: str | None = None                                  # answer to ask_since
    asked: set[str] = field(default_factory=set)
    again: dict[str, int] = field(default_factory=dict)       # how often each question was asked again
    pending: str | None = None                                # the question just asked: where the answer goes
    not_heard: int = 0
    greetings: int = 0
    asking_name: bool = False
    name: str | None = None
    redo_ai: bool = False                                     # more problem detail came after the AI ran
    finished: bool = False
    # Extension 01: questions the ACTIVE district rules ask for this problem (set by websocket.py from the draft)
    policy: list[dict] | None = None
    answers: dict = field(default_factory=dict)

    @property
    def complaint(self) -> str:
        """What the AI reads: the problem only (place answers are matched by code, the name is never in it)."""
        return " ".join(self.turns).strip()

    @property
    def text(self) -> str:
        """Everything said about the complaint (stored as the complaint text the officer reads)."""
        return " ".join([*self.turns, *self.places.values(), *([self.since] if self.since else [])]).strip()

    @property
    def ai_ready(self) -> bool:
        """Start the AI draft: the problem is named, or (after asking) the citizen said enough for the AI to judge."""
        if self.pending == "ask_problem":
            return False  # waiting for "what exactly is the problem?"
        return names_problem(self.complaint) or has_problem(self.complaint)

    def next_prompt(self, transcript: str | None) -> str:
        """Prompt key to play after this turn (prompts.PROMPTS), "again:<key>", or AI_CHECK."""
        answer = (transcript or "").strip()
        question = "ask_name" if self.asking_name else self.pending
        if not answer:  # nothing understood
            if question is None:  # the complaint itself
                self.not_heard += 1
                return "type_instead" if self.not_heard > MAX_NOT_HEARD else "not_heard"
            return self._again(question) or self._give_up(question)
        self.not_heard = 0
        if self.asking_name:  # this turn is the name: kept apart from the complaint text
            name = clean_name(answer)
            if name is None and (again := self._again("ask_name")):
                return again
            self.name, self.asking_name, self.pending = name, False, None
            return AI_CHECK
        if not self.turns and question is None and self.greetings < MAX_GREETINGS and is_greeting(answer):
            self.greetings += 1
            return "greet_back"
        self.pending = None
        if question in ("ask_taluka", "ask_village"):
            ok = has_taluka(answer) if question == "ask_taluka" else village_answer_ok(answer)
            if not ok and has_problem(answer) and not has_taluka(answer):
                self.turns.append(answer)  # the citizen was still telling the complaint (a pause): keep it
            if not ok and (again := self._again(question)):
                return again
            if ok:  # an answer that was still unclear after asking again is NOT saved (filled on screen)
                self.places[question] = answer
        elif question == "ask_since":
            if not since_answer_ok(answer) and (again := self._again(question)):
                return again
            if since_answer_ok(answer):
                self.since = answer
            return AI_CHECK
        elif question and question.startswith(POLICY):  # a question from the active district rules
            spec = self._spec(question[len(POLICY):])
            value = policy_questions.parse(spec, answer) if spec else None
            if value is None and (again := self._again(question)):
                return again
            if spec and value is not None:
                self.answers[spec["field_id"]] = value
            return AI_CHECK
        elif question == "ask_more":  # asked because the AI found the problem unclear
            if len(_words(answer)) < 3 and (again := self._again(question)):
                return again
            if len(_words(answer)) >= 3:
                self.turns.append(answer)
                self.redo_ai = True
            return AI_CHECK
        else:  # the complaint, or "tell me more about the problem"
            self.turns.append(answer)
            if not names_problem(self.complaint):
                if "ask_problem" not in self.asked:
                    self.asked.add("ask_problem")
                    self.pending = "ask_problem"
                    return "ask_problem"
                if not has_problem(self.complaint) and (again := self._again("ask_problem")):
                    return again
                # asked once and the citizen said more, still no problem word: the AI judges it (after_ai asks
                # again if it is unsure, and the citizen must pick the category on screen if it stays vague)
        return self._next_question()

    def _next_question(self) -> str:
        """The fixed order after the complaint: taluka, then the village in it (each only if not said yet)."""
        everything = self.text
        for key, ok in (("ask_taluka", has_taluka(everything)), ("ask_village", has_village(everything))):
            if not ok and key not in self.asked:
                self.asked.add(key)
                self.pending = key
                return key
        return self._ask_name()

    def _again(self, question: str) -> str | None:
        """'Please say it again' + the same question, at most MAX_AGAIN times per question."""
        if self.again.get(question, 0) >= MAX_AGAIN:
            return None
        self.again[question] = self.again.get(question, 0) + 1
        if question == "ask_name":
            self.asking_name = True
        else:
            self.pending = question
        return AGAIN + question

    def _give_up(self, question: str) -> str:
        """Still nothing after asking again: go on with the next step (the citizen can fix it on screen)."""
        self.pending = None
        if question == "ask_name":
            self.asking_name = False
            return AI_CHECK
        if question in ("ask_since", "ask_more") or question.startswith(POLICY):
            return AI_CHECK
        return self._next_question()

    def after_ai(self, draft: dict | None) -> str:
        """The AI draft is back (it was written while the place questions were asked). Ask ONCE about what it
        found unclear or missing, then finish."""
        draft = draft or {}
        # the AI could not pick a category, or is unsure (its own "problem missing" flag is not reliable enough)
        unclear = (draft.get("needs_detail") or draft.get("needs_category_choice")
                   or float(draft.get("confidence", 1.0)) < UNSURE_BELOW)
        if unclear and "ask_more" not in self.asked:
            self.asked.add("ask_more")
            self.pending = "ask_more"
            return "ask_problem"
        # since when: truly missing = the AI found no time AND no time words were said (the AI's own "missing"
        # list sometimes forgets it, so it is not required)
        if not draft.get("problem_since") and not has_since(self.text) and "ask_since" not in self.asked:
            self.asked.add("ask_since")
            self.pending = "ask_since"
            return "ask_since"
        return self._next_policy_question(draft) or self._finish()

    def _spec(self, field_id: str) -> dict | None:
        return next((q for q in self.policy or [] if q["field_id"] == field_id), None)

    def _next_policy_question(self, draft: dict) -> str | None:
        """Extension 01: the next question of the active district rules, asked by voice (at most MAX_SPOKEN; the
        rest stay on the letter). 'days_seen' is taken from what was already said about since when."""
        spoken = sum(1 for k in self.asked if k.startswith(POLICY))
        for q in self.policy or []:
            fid, key = q["field_id"], POLICY + q["field_id"]
            if fid in self.answers or key in self.asked:
                continue
            if fid == "days_seen":
                known = policy_questions.from_since(q, draft.get("problem_since") or self.since)
                if known is not None:
                    self.answers[fid] = known
                    continue
            if spoken >= policy_questions.MAX_SPOKEN:
                return None
            self.asked.add(key)
            self.pending = key
            return key
        return None

    def spoken_details(self) -> dict[str, str | None]:
        """Taluka (matched by code to the Nanded list), village/ward (as said) and since when, from the answers."""
        found = talukas.mentioned(self.text)
        # only the value, not the sentence: "it is village Gurgaon" -> "Gurgaon", "some past three days" -> "3 days"
        village = fields.clean_place(self.places.get("ask_village") or village_phrase(self.text))
        return {"taluka": next(iter(found)) if len(found) == 1 else None,
                "locality": village[:120] if village else None,
                "problem_since": fields.clean_since(self.since) or fields.clean_since(self.text)}

    def _ask_name(self) -> str:
        self.asking_name, self.not_heard = True, 0
        return "ask_name"

    def _finish(self) -> str:
        """'please_wait' = send the draft now (websocket.py), then it is read aloud."""
        self.finished = True
        return "please_wait"
