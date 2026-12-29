"""Extension 01 by voice: the active district rules' questions are asked after the AI draft and the spoken answers
are understood by plain code (Marathi, Hindi, English)."""
import pytest

from app.voice import dialogue_manager as dm
from app.voice.policy_questions import MAX_SPOKEN, parse, spoken

BOOL = {"type": "boolean"}
DAYS = {"type": "integer", "min": 1, "max": 365}
SITES = {"type": "integer", "min": 1, "max": 100}
IMPACT = {"type": "enum", "choices": ["single", "street", "area", "district"]}
TEXT = {"type": "text"}


@pytest.mark.parametrize(("spec", "said", "value"), [
    (BOOL, "yes it is blocked", True), (BOOL, "होय", True), (BOOL, "हाँ, बंद है", True),
    (BOOL, "no", False), (BOOL, "नाही", False), (BOOL, "नहीं", False), (BOOL, "no, not before", False),
    (DAYS, "3 days", 3), (DAYS, "तीन दिवस", 3), (DAYS, "पाँच दिन से", 5), (DAYS, "one week", 7),
    (DAYS, "२ महिने", 60), (DAYS, "दस", 10),
    (IMPACT, "the whole street", "street"), (IMPACT, "संपूर्ण परिसरात", "area"), (IMPACT, "पूरे ज़िले में", "district"),
    (IMPACT, "only one place", "single"), (IMPACT, "एकाच ठिकाणी", "single"),
    (TEXT, "near the Hanuman temple", "near the Hanuman temple"),
])
def test_spoken_answers_are_understood(spec, said, value):
    assert parse(spec, said) == value


@pytest.mark.parametrize(("spec", "said"), [
    (BOOL, "I don't know"), (DAYS, "many"), (SITES, "500 places"), (DAYS, "0"), (IMPACT, "somewhere"), (TEXT, ""),
])
def test_unclear_or_out_of_range_answers_are_not_guessed(spec, said):
    assert parse(spec, said) is None


def test_question_texts_exist_in_three_languages():
    for lang in ("en", "mr", "hi"):
        assert spoken("access_blocked", "Is access blocked?", lang)
    assert spoken("unknown_field", "Fallback prompt?", "mr") == "Fallback prompt?"


DRAFT = {"category_id": "C001", "confidence": 0.95, "problem_since": "3 days"}
POLICY = [{"field_id": "landmark", "prompt": "Nearest public landmark", **TEXT},
          {"field_id": "access_blocked", "prompt": "Is access blocked?", **BOOL},
          {"field_id": "days_seen", "prompt": "How many days has it persisted?", **DAYS}]


def ready_dialogue() -> dm.Dialogue:
    d = dm.Dialogue("en")
    d.next_prompt("A big pothole near the bus stand in Hadgaon, Tamsa village")
    assert d.next_prompt("Asha") == dm.AI_CHECK
    d.policy = POLICY
    return d


def test_after_the_draft_the_district_questions_are_asked_one_by_one():
    d = ready_dialogue()
    assert d.after_ai(DRAFT) == "policy:landmark"
    assert d.next_prompt("near the Hanuman temple") == dm.AI_CHECK
    assert d.after_ai(DRAFT) == "policy:access_blocked"
    assert d.next_prompt("yes") == dm.AI_CHECK
    # days_seen is already known from "since 3 days": not asked again
    assert d.after_ai(DRAFT) == "please_wait" and d.finished
    assert d.answers == {"landmark": "near the Hanuman temple", "access_blocked": True, "days_seen": 3}


def test_unclear_answer_is_asked_again_then_left_for_the_letter():
    d = ready_dialogue()
    d.policy = [POLICY[1]]
    assert d.after_ai(DRAFT) == "policy:access_blocked"
    assert d.next_prompt("hmm what") == dm.AGAIN + "policy:access_blocked"
    assert d.next_prompt("not sure") == dm.AGAIN + "policy:access_blocked"
    assert d.next_prompt("maybe") == dm.AI_CHECK  # given up: the citizen answers on the letter
    assert d.after_ai(DRAFT) == "please_wait" and "access_blocked" not in d.answers


def test_at_most_a_few_questions_by_voice_and_none_without_rules():
    d = ready_dialogue()
    d.policy = [{"field_id": f"f{i}", "prompt": "Has this happened before?", **BOOL} for i in range(MAX_SPOKEN + 3)]
    asked = 0
    key = d.after_ai(DRAFT)
    while key.startswith(dm.POLICY):
        asked += 1
        d.next_prompt("no")
        key = d.after_ai(DRAFT)
    assert asked == MAX_SPOKEN and key == "please_wait"
    plain = ready_dialogue()
    plain.policy = []
    assert plain.after_ai(DRAFT) == "please_wait" and plain.answers == {}
