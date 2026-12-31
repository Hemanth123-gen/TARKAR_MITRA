"""Speech-to-text: IndicConformer for Marathi/Hindi, faster-whisper small for English.

Task body: {"audio_b64": base64 of 16 kHz mono PCM16 little-endian, "lang": "mr"|"hi"|"en"}
Result:    {"text", "lang", "engine", "ms"}
Models load lazily on first use (or at start with warm()), once per process; calls run in a thread so the
WebSocket keeps answering health pings.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

log = logging.getLogger(__name__)
MAX_SECONDS = 30
_engines: dict[str, object] = {}
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lid")


def _engine(lang: str):
    key = "en" if lang == "en" else "indic"
    if key not in _engines:
        if key == "en":
            from worker.stt.whisper_en import WhisperEnglish
            _engines[key] = WhisperEnglish()
        else:
            from worker.stt.indic_conformer import IndicConformer
            _engines[key] = IndicConformer()
        log.info("speech-to-text ready: %s", key)
    return _engines[key]


def decode_pcm16(b64: str) -> np.ndarray:
    raw = base64.b64decode(b64, validate=True)
    if len(raw) % 2:
        raise ValueError("PCM16 audio must have an even number of bytes")
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if len(audio) > MAX_SECONDS * 16_000:
        raise ValueError(f"audio longer than {MAX_SECONDS} s")
    return audio


INDIAN = {"hi", "mr", "ur", "ne", "sa", "pa", "gu", "bn"}  # Whisper's language ID often names a neighbour of Marathi
SWITCH_TO_INDIAN = 0.5    # English chosen, but the turn is clearly Hindi/Marathi
SWITCH_TO_ENGLISH = 0.75  # Marathi/Hindi chosen, but the turn is clearly English (Indian names are often "en")


def route(chosen: str, detected: str, prob: float) -> str:
    """Engine language for this turn: what the citizen chose, unless the audio is clearly another language.
    Mixed speech ("माझ्या गावात road खराब आहे") is mostly Marathi/Hindi and goes to the Indian-language model."""
    if chosen == "en" and detected in INDIAN and prob >= SWITCH_TO_INDIAN:
        return "mr" if detected == "mr" else "hi"
    if chosen in ("mr", "hi") and detected == "en" and prob >= SWITCH_TO_ENGLISH:
        return "en"
    return chosen


def transcribe_sync(body: dict) -> dict:
    lang = body.get("lang")
    if lang not in ("mr", "hi", "en"):
        raise ValueError("lang must be mr, hi or en")
    audio = decode_pcm16(body["audio_b64"])
    # Language ID only when English was chosen: Hindi/Marathi speech would otherwise go to the English model.
    # With Marathi/Hindi chosen, mixed or English words are already handled by the Indian-language model, and
    # skipping the check keeps the reply within 1 s (measured 29 Dec: 1.06-1.08 s with it on every turn).
    # It runs AT THE SAME TIME as the English transcription; the other model runs only if the audio is clearly
    # Hindi/Marathi.
    # The server CPU backup skips it (STT_SKIP_LID=1): on 2 CPU threads it doubled the English time (measured
    # 30 Dec: whisper small 4.4 s + language check 3.8 s at the same time -> over the 10 s limit).
    check = lang == "en" and os.environ.get("STT_SKIP_LID") != "1"
    lid = _POOL.submit(_engine("en").spoken_language, audio) if check else None
    out = _engine(lang).transcribe(audio, lang)
    detected, prob, use = "", 0.0, lang
    if lid is not None:
        try:
            detected, prob = lid.result(timeout=5)
            use = route(lang, detected, prob)
        except Exception:  # noqa: BLE001 - language ID is a help, never a reason to fail
            use = lang
    if use != lang:
        out = _engine(use).transcribe(audio, use)
    out.update({"chosen_lang": lang, "detected_lang": detected, "detected_prob": round(prob, 2)})
    return out


async def run(_ollama_url: str, body: dict) -> dict:
    return await asyncio.to_thread(transcribe_sync, body)


def warm() -> None:
    """Load both engines and run one silent second through each, so the first citizen is not slow."""
    silence = base64.b64encode(np.zeros(16_000, dtype="<i2").tobytes()).decode()
    for lang in ("mr", "en"):
        try:
            transcribe_sync({"audio_b64": silence, "lang": lang})
        except Exception as exc:  # noqa: BLE001 - a missing model must not stop the LLM worker
            log.warning("speech-to-text warm-up failed for %s: %s", lang, exc)


def ready() -> bool:
    return "indic" in _engines or "en" in _engines
