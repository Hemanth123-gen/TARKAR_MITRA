"""Plain-code taluka check that corrects a taluka the model got wrong (seen live: "Kandhar" for "किनवट")."""
from app.core import talukas as t

KINWAT_MR = "किनवट शहरात बस स्थानकाजवळ मुख्य रस्त्यावर दोन आठवड्यांपासून मोठा खड्डा आहे"


def test_wrong_model_taluka_is_replaced_by_the_one_the_citizen_wrote():
    assert t.correct("Kandhar", KINWAT_MR) == "Kinwat"
    assert t.correct(None, KINWAT_MR) == "Kinwat"          # model said UNKNOWN
    assert t.correct("Kinwat", KINWAT_MR) == "Kinwat"


def test_no_guessing_when_the_text_is_unclear():
    assert t.correct("Hadgaon", "Water is not coming since three days") is None  # nothing named: never invent one
    assert t.correct("Nanded", "माझी एक तक्रार आहे") is None  # the service is in Nanded: not a reason to file there
    assert t.correct("Biloli", "the road between Loha and Kinwat is broken") is None  # two named, model neither
    assert t.correct("Loha", "the road between Loha and Kinwat is broken") == "Loha"   # model picked a named one
    assert t.correct(None, "The road near the lohar (blacksmith) shop is broken") is None  # whole words only


def test_district_name_does_not_hide_the_taluka():
    assert t.correct("Loha", "Garbage in Kinwat town, Nanded district") == "Kinwat"


def test_marathi_and_hindi_endings_are_recognised():
    assert t.mentioned("हदगावात पाणी नाही") == {"Hadgaon"}
    assert t.mentioned("किनवटमध्ये कचरा") == {"Kinwat"}
    assert t.mentioned("देगलुर में बिजली नहीं") == {"Degloor"}


def test_summary_repeating_the_wrong_taluka_is_fixed():
    assert t.fix_summary("A pothole on the main road in Kandhar.", "Kandhar", "Kinwat") == \
        "A pothole on the main road in Kinwat."
    assert t.prompt_list(["Kinwat", "Degloor"]) == "Kinwat (किनवट), Degloor (देगलूर)"


def test_model_input_gets_english_meaning_of_key_words():
    from app.agents.intake import gloss

    out = gloss.annotate("किनवट शहरात पथदिवा बंद आहे आणि कचरा पडला आहे")
    assert out == "Kinwat (किनवट) शहरात streetlight (पथदिवा) बंद आहे आणि garbage (कचरा) पडला आहे"
    assert gloss.annotate("Water not coming in Loha") == "Water not coming in Loha"   # English left as is
    assert gloss.annotate("हदगाव में गड्ढे") == "Hadgaon (हदगाव) में potholes (गड्ढे)"  # longest word wins
