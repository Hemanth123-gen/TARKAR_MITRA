"""Voice gateway: bundled models, Smart Turn features, end-of-speech detection, dialogue rules, prompt files."""
import hashlib
import wave
from pathlib import Path

import numpy as np
import pytest

from app.voice import audio_cache, dialogue_manager, gateway, smart_turn
from app.voice.prompts import PROMPTS

HERE = Path(__file__).parent
MODELS = Path(smart_turn.__file__).parent / "models"


def _wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == 16_000 and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


def test_bundled_models_are_the_reviewed_files():
    want = {"silero_vad.onnx": "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
            "smart_turn_v3.2_cpu.onnx": "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f",
            "mel_filters_201x80.npy": "8fd0754ae04711ecd01316f794c302149abbdff4ec6651a49a7382375b03bf0d"}
    for name, digest in want.items():
        assert hashlib.sha256((MODELS / name).read_bytes()).hexdigest() == digest, name


def test_smart_turn_features_match_whisper_feature_extractor():
    audio = np.load(HERE / "fixtures_smart_turn_ref.npy")[0]
    ref = np.load(HERE / "fixtures_smart_turn_feat.npy")      # made with transformers.WhisperFeatureExtractor
    assert np.abs(smart_turn.features(audio) - ref).max() < 1e-4


def test_smart_turn_knows_a_finished_sentence_from_a_cut_one():
    audio = _wav(HERE / "fixtures_voice_en01.wav")
    assert smart_turn.turn_complete_probability(audio) > 0.8
    assert smart_turn.turn_complete_probability(audio[: len(audio) // 2]) < 0.5


def _stream(detector, audio, frame_ms=20):
    """Feed audio like the browser does (20 ms PCM16 frames); return the first finished turn."""
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    step = 16 * frame_ms * 2
    for i in range(0, len(pcm), step):
        _, turn = detector.feed(pcm[i:i + step])
        if turn is not None:
            return turn
    return None


def test_turn_ends_after_the_sentence_and_keeps_the_speech():
    speech = _wav(HERE / "fixtures_voice_en01.wav")
    audio = np.concatenate([np.zeros(8000, np.float32), speech, np.zeros(32000, np.float32)])  # 0.5 s + 2 s silence
    turn = _stream(gateway.TurnDetector(), audio)
    assert turn is not None and turn.reason in ("smart_turn", "silence")
    assert turn.silence_ms <= gateway.FORCE_END_MS
    assert abs(turn.seconds - len(speech) / 16000) < 1.0  # trailing silence trimmed, speech kept


def test_a_short_pause_between_two_sentences_does_not_cut_the_complaint():
    """People pause ~0.3 s between sentences of one complaint; that must stay ONE turn (measured fix, 30 Dec)."""
    speech = _wav(HERE / "fixtures_voice_en01.wav")
    speech = speech[int(0.22 * 16000):int(4.74 * 16000)]  # only the part Silero VAD marks as speech
    gap = np.zeros(int(0.35 * 16000), np.float32)
    audio = np.concatenate([np.zeros(8000, np.float32), speech, gap, speech, np.zeros(32000, np.float32)])
    turn = _stream(gateway.TurnDetector(), audio)
    assert turn is not None
    assert turn.seconds > 2 * len(speech) / 16000 - 0.5  # both sentences are in the same turn


def _stream_events(detector, audio, frame_ms=20):
    """Like _stream, but also records every early_audio handed out and every event, in order."""
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    step = 16 * frame_ms * 2
    early, events = [], []
    for i in range(0, len(pcm), step):
        ev, turn = detector.feed(pcm[i:i + step])
        events += ev
        if "early_audio" in ev and detector.early_audio is not None:
            early.append(detector.early_audio.copy())
        if turn is not None:
            return turn, early, events
    return None, early, events


def test_early_audio_is_exactly_the_audio_the_turn_ends_with():
    """Early speech-to-text runs on this audio, so it must be byte-for-byte the finished turn (no quality change)."""
    speech = _wav(HERE / "fixtures_voice_en01.wav")
    audio = np.concatenate([np.zeros(8000, np.float32), speech, np.zeros(32000, np.float32)])
    for frame_ms in (20, 32, 100):  # browsers send different frame sizes
        d = gateway.TurnDetector()
        turn, early, _ = _stream_events(d, audio, frame_ms)
        assert turn is not None and early, frame_ms
        assert np.array_equal(early[-1], turn.audio), frame_ms
        assert d.early_audio is None  # cleared when the turn closes


def test_early_audio_is_dropped_when_the_citizen_speaks_again():
    speech = _wav(HERE / "fixtures_voice_en01.wav")[int(0.22 * 16000):int(4.74 * 16000)]
    gap = np.zeros(int(0.35 * 16000), np.float32)  # pause > 128 ms: early audio is offered, then speech resumes
    audio = np.concatenate([np.zeros(8000, np.float32), speech, gap, speech, np.zeros(32000, np.float32)])
    turn, early, events = _stream_events(gateway.TurnDetector(), audio)
    assert turn is not None and "early_cancel" in events
    assert len(early) >= 2
    assert not np.array_equal(early[0], turn.audio)   # the first (mid-complaint) guess is NOT used
    assert np.array_equal(early[-1], turn.audio)      # the last one is exactly the turn


def test_silence_alone_never_makes_a_turn_and_button_ends_one():
    d = gateway.TurnDetector()
    assert _stream(d, np.zeros(16000 * 3, np.float32)) is None
    assert d.force_end() is None                       # nothing said: nothing to send
    speech = _wav(HERE / "fixtures_voice_en01.wav")[:16000]
    pcm = (speech * 32767).astype("<i2").tobytes()
    d.feed(pcm)
    turn = d.force_end()
    assert turn is not None and turn.reason == "button"


AI = dialogue_manager.AI_CHECK
OK_DRAFT = {"missing": [], "needs_category_choice": False, "problem_since": "5 days"}


@pytest.mark.parametrize("lang,turns,expected", [
    ("mr", ["रस्त्यावर मोठा खड्डा पडला आहे सगळे पडत आहेत"], "ask_taluka"),
    ("mr", ["आमच्या गावात रस्त्यावर मोठा खड्डा पडला आहे"], "ask_taluka"),          # "our village" is not a place
    ("mr", ["कापशी गावात रस्त्यावर मोठा खड्डा पडला आहे"], "ask_taluka"),          # village named, taluka not
    ("hi", ["लोहा तालुका में हमारे गाँव में पानी नहीं आ रहा है"], "ask_village"),  # taluka named, village not
    ("mr", ["लोहा तालुक्यात रस्त्यावर मोठा खड्डा पडला आहे"], "ask_village"),        # taluka heard: which village?
    ("mr", ["लोहा तालुक्यातील कापशी गावात रस्त्यावर मोठा खड्डा पडला आहे"], "ask_name"),
    ("hi", ["पानी नहीं आ रहा", "देगलूर तालुका के हिप्परगा गाँव में पानी नहीं आ रहा है"], "ask_name"),
    ("en", ["pothole"], "ask_problem"),
    ("en", ["A big pothole near the bus stand in Hadgaon"], "ask_village"),
    ("en", ["A big pothole near the bus stand in Hadgaon", "Tamsa village"], "ask_name"),
])
def test_dialogue_asks_only_for_what_is_missing(lang, turns, expected):
    d = dialogue_manager.Dialogue(lang)
    key = None
    for t in turns:
        key = d.next_prompt(t)
    assert key == expected


def test_ai_starts_as_soon_as_the_problem_is_clear_not_before():
    d = dialogue_manager.Dialogue("en")
    assert d.next_prompt("pothole") == "ask_problem" and not d.ai_ready
    assert d.next_prompt("a big pothole on the main road, two bikes fell") == "ask_taluka"
    assert d.ai_ready                              # the AI works while taluka / village / name are asked
    assert d.next_prompt("Loha taluka") == "ask_village"
    assert d.next_prompt("Kapshi village") == "ask_name"
    assert d.complaint == "pothole a big pothole on the main road, two bikes fell"  # the AI reads only the problem
    assert "Loha taluka" in d.text and "Kapshi village" in d.text                   # the ticket gets everything


def test_after_the_name_the_ai_answer_decides_the_last_questions():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("A big pothole near the bus stand in Hadgaon, Tamsa village")
    assert d.next_prompt("Asha") == AI and d.name == "Asha"
    assert d.after_ai(OK_DRAFT) == "please_wait" and d.finished


def test_unclear_problem_is_asked_once_and_the_ai_runs_again():
    d = dialogue_manager.Dialogue("en")
    assert d.next_prompt("Something is wrong near our house in Loha, Kapshi village") == "ask_problem"
    assert d.next_prompt("it is just a normal problem sir") == "ask_name"  # asked once; the AI judges the rest
    d.next_prompt("Asha")
    assert d.after_ai({"needs_category_choice": True, "missing": []}) == "ask_problem"
    assert d.next_prompt("the drain is blocked and dirty water is on the road") == AI and d.redo_ai
    assert "drain is blocked" in d.complaint
    # still unclear after the second try: not asked again (the citizen picks the category on screen);
    # no time was said, so "since when" comes next, then the end
    assert d.after_ai({"needs_category_choice": True, "missing": []}) == "ask_since"
    assert d.next_prompt("two days") == AI
    assert d.after_ai({"needs_category_choice": True, "missing": []}) == "please_wait"


def test_since_when_is_asked_only_if_the_ai_says_it_is_missing():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("No water from the tap in Loha, Kapshi village")
    d.next_prompt("Asha")
    assert d.after_ai({"missing": [], "problem_since": None}) == "ask_since"   # truly missing, even if the AI forgot
    assert d.next_prompt("for five days") == AI
    assert d.after_ai({"missing": ["since_when"], "problem_since": None}) == "please_wait"
    assert d.spoken_details() == {"taluka": "Loha", "locality": "Kapshi", "problem_since": "5 days"}  # values only


def test_since_when_is_not_asked_when_already_said():
    d = dialogue_manager.Dialogue("mr")
    d.next_prompt("लोहा तालुक्यातील कापशी गावात पाच दिवसांपासून नळाला पाणी येत नाही")
    d.next_prompt("सुनील")
    assert d.after_ai({"missing": ["since_when"], "problem_since": None}) == "please_wait"


def test_spoken_details_taluka_by_code_village_as_said():
    d = dialogue_manager.Dialogue("mr")
    d.next_prompt("रस्त्यावर मोठा खड्डा पडला आहे सगळे पडत आहेत")
    assert d.next_prompt("किनवट तालुका") == "ask_village"   # first the taluka, then the village
    assert d.next_prompt("बोधडी गाव") == "ask_name"
    assert d.spoken_details() == {"taluka": "Kinwat", "locality": "बोधडी", "problem_since": None}  # value only


def test_village_answer_without_the_word_village_is_used_as_said():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("In our village the drain is blocked and dirty water is on the road")
    assert d.next_prompt("Loha") == "ask_village"
    assert d.next_prompt("Kapshi") == "ask_name"
    assert d.spoken_details()["locality"] == "Kapshi" and d.spoken_details()["taluka"] == "Loha"


@pytest.mark.parametrize("said,name", [
    ("In our village the tap is dry", None), ("आमच्या गावात पाणी नाही", None), ("हमारे गाँव में पानी नहीं", None),
    ("the whole village is suffering", None), ("Kapshi village", "kapshi village"),
    ("कापशी गावात पाणी नाही", "कापशी गावात"),
    ("हिप्परगा गाँव में", "हिप्परगा गाँव"), ("ward 4 of Loha", "ward 4"), ("प्रभाग 12 मध्ये", "प्रभाग 12"),
    ("Shivaji nagar in Nanded", "shivaji nagar"),
])
def test_only_a_named_village_counts(said, name):
    assert dialogue_manager.village_phrase(said) == name


def test_fixed_order_and_unclear_answers_are_asked_again_at_most_twice():
    d = dialogue_manager.Dialogue("en")
    said = [("problem", "ask_problem"),              # names nothing: what exactly is the problem?
            ("please", "again:ask_problem"),         # still unclear: say it again (1)
            ("help", "again:ask_problem"),           # (2)
            ("tap dry", "ask_taluka"),               # names the problem now -> the order goes on
            ("umm", "again:ask_taluka"), ("hmm", "again:ask_taluka"),
            ("ok", "ask_village"),                   # given up on the taluka after two repeats
            ("Kapshi", "ask_name"),
            ("Ravi", AI)]
    for words, expected in said:
        assert d.next_prompt(words) == expected, words
    assert not d.finished


def test_unclear_taluka_is_asked_again_then_the_order_goes_on():
    d = dialogue_manager.Dialogue("mr")
    assert d.next_prompt("आमच्या गावात पाच दिवसांपासून नळाला पाणी येत नाही") == "ask_taluka"
    assert d.next_prompt("माहीत नाही") == "again:ask_taluka"        # not a Nanded taluka: say it again
    assert d.next_prompt("लोहा") == "ask_village"                    # clear -> next question in the order
    assert d.next_prompt("आमचे गाव") == "again:ask_village"         # "our village" is not a name
    assert d.next_prompt("कापशी") == "ask_name"
    assert d.next_prompt("") == "again:ask_name"                     # nothing heard: say it again
    assert d.next_prompt("माझे नाव सुनील पाटील आहे") == AI
    assert d.spoken_details()["taluka"] == "Loha" and d.spoken_details()["locality"] == "कापशी"


def test_since_answer_must_say_a_time():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("No water from the tap in Loha, Kapshi village")
    d.next_prompt("Meena")
    assert d.after_ai({"missing": [], "problem_since": None}) == "ask_since"
    assert d.next_prompt("I am not sure") == "again:ask_since"
    assert d.next_prompt("since 3 weeks") == AI
    assert d.since == "since 3 weeks"


def test_nothing_clear_after_two_repeats_goes_on_and_never_traps_the_citizen():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("No water from the public tap in our area since a week")
    assert [d.next_prompt("hmm") for _ in range(3)] == ["again:ask_taluka", "again:ask_taluka", "ask_village"]


@pytest.mark.parametrize("lang,said,name", [
    ("mr", "माझे नाव सुनील पाटील आहे.", "सुनील पाटील"),
    ("hi", "मेरा नाम सुनील पाटिल है", "सुनील पाटिल"),
    ("en", "My name is Sunil Patil.", "Sunil Patil"),
    ("en", "Asha", "Asha"),
])
def test_name_is_asked_once_and_kept_out_of_the_complaint_text(lang, said, name):
    d = dialogue_manager.Dialogue(lang)
    complaint = {"mr": "लोहा तालुक्यातील कापशी गावात रस्त्यावर मोठा खड्डा पडला आहे पाच दिवसांपासून",
                 "hi": "देगलूर तालुका के हिप्परगा गाँव में तीन दिन से पानी नहीं आ रहा है",
                 "en": "A big pothole near the bus stand in Hadgaon, Tamsa village, for two weeks"}[lang]
    assert d.next_prompt(complaint) == "ask_name"
    assert d.next_prompt(said) == AI
    assert d.name == name
    assert d.text == complaint and d.complaint == complaint   # the name never reaches the complaint text


def test_a_bare_greeting_gets_a_greeting_back_once():
    d = dialogue_manager.Dialogue("mr")
    assert d.next_prompt("नमस्कार साहेब") == "greet_back"
    assert d.text == ""                     # the greeting is not part of the complaint
    assert d.next_prompt("नमस्कार") == "ask_problem"   # a second bare greeting is treated as the complaint
    e = dialogue_manager.Dialogue("en")
    assert e.next_prompt("Hello madam") == "greet_back"
    assert e.next_prompt("Hello, the streetlight in Kinwat Bodhadi village is off for a week") == "ask_name"


def test_greeting_inside_a_complaint_is_not_a_bare_greeting():
    d = dialogue_manager.Dialogue("hi")
    assert d.next_prompt("नमस्ते, देगलूर तालुका के हिप्परगा गाँव में तीन दिन से पानी नहीं आ रहा है") == "ask_name"


def test_name_not_heard_twice_still_builds_the_draft():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("A big pothole near the bus stand in Hadgaon, Tamsa village, for two weeks")
    assert [d.next_prompt("") for _ in range(3)] == ["again:ask_name", "again:ask_name", AI]
    assert d.after_ai(OK_DRAFT) == "please_wait"
    assert d.finished and d.name is None    # the citizen types the name on screen


def test_not_heard_then_typing():
    d = dialogue_manager.Dialogue("mr")
    assert [d.next_prompt("") for _ in range(3)] == ["not_heard", "not_heard", "type_instead"]


def test_every_prompt_has_a_recorded_clip_in_all_three_languages():
    for lang, items in PROMPTS.items():
        assert set(items) == set(PROMPTS["en"])
        for key in items:
            p = audio_cache.path_for(lang, key)
            assert p is not None, f"{lang}/{key}.wav missing"
            with wave.open(str(p)) as w:
                assert 0.3 < w.getnframes() / w.getframerate() < 8
    assert audio_cache.path_for("mr", "../../etc/passwd") is None  # only known prompt names


def test_voice_origin_check():
    from app.voice.websocket import origin_allowed

    assert origin_allowed(None) and origin_allowed("https://localhost")
    assert not origin_allowed("https://evil.example.com")


def test_session_uses_early_speech_to_text_only_for_the_same_audio(monkeypatch):
    """The early result is used for an identical turn; a changed turn (citizen spoke again) gets a fresh call."""
    import asyncio

    from app.voice import stt, websocket

    calls = []

    async def fake_transcribe(audio, lang):
        calls.append(len(audio))
        return {"text": f"heard {len(audio)}", "ms": 5}

    monkeypatch.setattr(stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(stt, "early_allowed", lambda: True)

    async def go():
        s = websocket.Session(ws=None, lang="en")
        a = np.ones(1600, np.float32)
        s.detector.early_audio = a
        s.sync_early()                                   # early call starts on `a`
        turn = gateway.Turn(a.copy(), "smart_turn", 0.0, 608)
        s.attach_early(turn)
        assert (await s.transcribe(turn)) == ({"text": "heard 1600", "ms": 5}, True)

        s.detector.early_audio = a
        s.sync_early()
        other = gateway.Turn(np.ones(3200, np.float32), "smart_turn", 0.0, 608)  # more speech came after
        s.attach_early(other)
        assert other.early is None
        s.detector.early_audio = None
        s.sync_early()                                   # stale early call is cancelled
        assert s.early is None
        assert (await s.transcribe(other)) == ({"text": "heard 3200", "ms": 5}, False)
        s.consumer.cancel()

    asyncio.run(go())
    assert calls[0] == 1600 and calls[-1] == 3200


def test_early_speech_to_text_only_on_the_laptop_gpu_worker(monkeypatch):
    from types import SimpleNamespace

    from app.voice import stt

    monkeypatch.setattr(stt.hub, "pick", lambda cap, exclude=frozenset(): SimpleNamespace(backup=True))
    assert not stt.early_allowed()
    monkeypatch.setattr(stt.hub, "pick", lambda cap, exclude=frozenset(): SimpleNamespace(backup=False))
    assert stt.early_allowed()
    monkeypatch.setattr(stt.hub, "pick", lambda cap, exclude=frozenset(): None)
    assert not stt.early_allowed()


def test_a_complaint_said_in_two_parts_is_kept_when_it_lands_on_the_taluka_question():
    d = dialogue_manager.Dialogue("mr")
    assert d.next_prompt("आमच्या गल्लीतील पथदिवा दहा दिवसांपासून बंद आहे") == "ask_taluka"
    assert d.next_prompt("रात्री खूप अंधार असतो") == "again:ask_taluka"   # more complaint, not a taluka
    assert "रात्री खूप अंधार असतो" in d.complaint                          # kept, not lost
    assert d.next_prompt("लोहा तालुका") == "ask_village"


def test_little_words_are_never_a_village_name():
    assert dialogue_manager.village_phrase("नळाला पाणी येत नाही गाव लोहा तालुक्यातील कापशी आहे") is None
    assert dialogue_manager.village_phrase("पानी नहीं गाँव में") is None
    assert dialogue_manager.village_phrase("there is no village road") is None


def test_spoken_place_answers_lose_trailing_punctuation():
    d = dialogue_manager.Dialogue("en")
    d.next_prompt("No water in our ward for four days. Ardhapur, Taluka.")
    d.next_prompt("Kapshi village.")
    assert d.spoken_details()["locality"] == "Kapshi"  # value only
