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

import numpy as np

log = logging.getLogger(__name__)
MAX_SECONDS = 30
_engines: dict[str, object] = {}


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


def transcribe_sync(body: dict) -> dict:
    lang = body.get("lang")
    if lang not in ("mr", "hi", "en"):
        raise ValueError("lang must be mr, hi or en")
    return _engine(lang).transcribe(decode_pcm16(body["audio_b64"]), lang)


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
