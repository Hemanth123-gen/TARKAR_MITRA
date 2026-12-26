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


def test_silence_alone_never_makes_a_turn_and_button_ends_one():
    d = gateway.TurnDetector()
    assert _stream(d, np.zeros(16000 * 3, np.float32)) is None
    assert d.force_end() is None                       # nothing said: nothing to send
    speech = _wav(HERE / "fixtures_voice_en01.wav")[:16000]
    pcm = (speech * 32767).astype("<i2").tobytes()
    d.feed(pcm)
    turn = d.force_end()
    assert turn is not None and turn.reason == "button"


@pytest.mark.parametrize("lang,turns,expected", [
    ("mr", ["रस्त्यावर मोठा खड्डा पडला आहे सगळे पडत आहेत"], "ask_place"),
    ("mr", ["लोहा तालुक्यात रस्त्यावर मोठा खड्डा पडला आहे"], "ask_since"),
    ("mr", ["लोहा तालुक्यात रस्त्यावर मोठा खड्डा पडला आहे पाच दिवसांपासून"], "check_screen"),
    ("hi", ["पानी नहीं आ रहा", "देगलूर तालुका में तीन दिन से पानी नहीं आ रहा है"], "check_screen"),
    ("en", ["pothole"], "ask_problem"),
    ("en", ["A big pothole near the Hadgaon bus stand for two weeks"], "check_screen"),
])
def test_dialogue_asks_only_for_what_is_missing(lang, turns, expected):
    d = dialogue_manager.Dialogue(lang)
    key = None
    for t in turns:
        key = d.next_prompt(t)
    assert key == expected


def test_dialogue_never_repeats_a_question_and_stops_after_max_turns():
    d = dialogue_manager.Dialogue("en")
    keys = [d.next_prompt("it is broken") for _ in range(dialogue_manager.MAX_TURNS)]
    assert len(set(k for k in keys if k.startswith("ask_"))) == len([k for k in keys if k.startswith("ask_")])
    assert keys[-1] == "check_screen" and d.finished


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
