"""Voice clarity fixes (29 Dec live test): echo/noise never becomes an answer, unclear answers are never saved,
mixed-language turns go to the right speech model, phantom Whisper phrases are dropped."""
import importlib.util
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from app.voice import dialogue_manager as dm
from app.voice.gateway import TurnDetector

AI = dm.AI_CHECK
ROOT = Path(__file__).resolve().parents[2]


def _worker_module(name: str, rel: str):
    """Load an ai-worker module without the worker's heavy packages (pure functions only)."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "ai-worker" / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("numpy", np)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- unclear answers are never saved
def test_the_29_dec_failure_village_and_since_from_noise_are_not_saved():
    d = dm.Dialogue("en")
    assert d.next_prompt("No water is coming from the tap in Ardhapur") == "ask_village"
    assert d.next_prompt("You want it?") == "again:ask_village"        # not a place
    assert d.next_prompt("Thank you.") == "again:ask_village"
    assert d.next_prompt("Thank you for joining") == "ask_name"         # gave up: field left for the screen
    assert "ask_village" not in d.places
    assert d.next_prompt("Sunil Patil") == AI
    assert d.after_ai({"problem_since": None}) == "ask_since"
    assert d.next_prompt("Thank you.") == "again:ask_since"
    assert d.next_prompt("okay") == "again:ask_since"
    assert d.next_prompt("hmm") == AI
    assert d.since is None                                               # never "Thank you"
    details = d.spoken_details()
    assert details["locality"] is None and details["problem_since"] is None and details["taluka"] == "Ardhapur"


@pytest.mark.parametrize("answer", ["You want it?", "thank you", "okay", "hello sir", "हो", "धन्यवाद", "our village",
                                    "it is in that place where we go every day near the old road and so on"])
def test_chatter_is_not_a_village(answer):
    assert not dm.village_answer_ok(answer)


@pytest.mark.parametrize("answer", ["Kapshi", "Kapshi village", "ward 12", "कापशी गाव", "कौपशी गाँव", "Shivaji Nagar"])
def test_real_village_answers(answer):
    assert dm.village_answer_ok(answer)


def test_more_detail_that_is_still_unclear_is_not_added_to_the_complaint():
    d = dm.Dialogue("en")
    d.next_prompt("No water from the tap in Loha, Kapshi village")
    d.next_prompt("Asha")
    assert d.after_ai({"needs_detail": True}) == "ask_problem"
    for said in ("yes", "ok", "hmm"):
        d.next_prompt(said)
    assert d.complaint == "No water from the tap in Loha, Kapshi village" and not d.redo_ai


# ---------------------------------------------------------------- echo guard (server)
class _Ws:
    headers: dict = {}


def _session():
    from app.voice.websocket import Session
    s = Session.__new__(Session)  # no event loop / socket needed for the echo rules
    s.playing, s.barged, s.quiet_until = False, False, 0.0
    s.detector = TurnDetector.__new__(TurnDetector)
    s.detector.reset = lambda: None
    return s


def test_sound_while_the_officer_speaks_is_not_a_turn():
    s = _session()
    s.set_playing(True)
    assert not s.accept(object())                 # echo of the officer's own voice
    s.set_playing(False)
    assert not s.accept(object())                 # echo tail just after
    s.quiet_until = time.monotonic() - 1
    assert s.accept(object())                     # the citizen's answer afterwards


def test_a_real_barge_in_is_kept():
    s = _session()
    s.set_playing(True)
    s.playing, s.barged = False, True             # the browser saw the citizen clearly talk over the officer
    assert s.accept(object())
    assert not s.barged                           # only that one turn


def test_detector_reset_forgets_the_echo():
    det = TurnDetector.__new__(TurnDetector)
    det.speaking, det._turn, det._pre, det.early_audio = True, [np.zeros(10)], [np.zeros(10)], np.zeros(5)
    det._speech_run, det._silence_ms, det._checked = 3, 100, {600}
    det.reset()
    assert not det.speaking and det._turn == [] and det._pre == [] and det.early_audio is None


# ---------------------------------------------------------------- speech-to-text routing (worker)
@pytest.fixture(scope="module")
def stt_route():
    src = (ROOT / "ai-worker/worker/stt/__init__.py").read_text(encoding="utf-8")
    ns: dict = {}
    start = src.index("INDIAN = ")
    end = src.index("def transcribe_sync")
    exec(src[start:end], ns)  # noqa: S102 - our own source: the pure routing rule only
    return ns["route"]


@pytest.mark.parametrize(("chosen", "detected", "prob", "use"), [
    ("en", "hi", 0.97, "hi"),    # English chosen, Hindi spoken
    ("en", "mr", 0.93, "mr"),    # English chosen, Marathi spoken
    ("en", "ur", 0.6, "hi"),     # Marathi/Hindi often detected as a neighbour language
    ("en", "hi", 0.3, "en"),     # not sure: keep what the citizen chose
    ("mr", "en", 0.98, "en"),    # Marathi chosen, English spoken
    ("mr", "en", 0.6, "mr"),     # names / mixed speech often look "en": keep Marathi
    ("hi", "hi", 0.9, "hi"),
    ("mr", "pt", 0.56, "mr"),    # nonsense guess on a short word: keep Marathi
])
def test_each_turn_goes_to_the_right_speech_model(stt_route, chosen, detected, prob, use):
    assert stt_route(chosen, detected, prob) == use


def test_phantom_whisper_phrases_are_dropped():
    src = (ROOT / "ai-worker/worker/stt/whisper_en.py").read_text(encoding="utf-8")
    ns: dict = {}
    exec(src[src.index("PHANTOM = "):src.index("class WhisperEnglish")], ns)  # noqa: S102
    drop, noise = ns["drop_phantom"], ns["_is_noise"]
    for said in ("Thank you.", "Thank you very much.", "you", "Thanks for watching!"):
        assert drop(said) == ""
    assert drop("Thank you, the road near the school is broken") != ""

    class Seg:
        def __init__(self, ns_, lp):
            self.no_speech_prob, self.avg_logprob = ns_, lp
    assert noise(Seg(0.67, -0.87)) and noise(Seg(0.45, -0.84)) and noise(Seg(0.1, -1.3))   # measured noise turns
    assert not noise(Seg(0.02, -0.21)) and not noise(Seg(0.0, -0.04))                      # measured real speech
