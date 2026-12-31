"""Reply voice for DYNAMIC text (Piper VITS voices on the server CPU through sherpa-onnx, Apache-2.0).

Fixed questions never come here: they are pre-recorded (audio_cache). This is only for text that changes,
e.g. reading a ticket number. First audio ~50-150 ms on CPU (measured in tests/scenarios/test_live_voice.py).
Voices live in VOICE_MODELS_DIR/<lang>/ (scripts/fetch_voice_models.py). If a voice is missing, callers fall
back to showing the text only - the conversation never breaks.
"""
from __future__ import annotations

import io
import os
import threading
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

_lock = threading.Lock()  # sherpa OfflineTts is not guaranteed thread-safe


def voices_dir() -> Path:
    return Path(os.environ.get("VOICE_MODELS_DIR", "/models/voice"))


@lru_cache(maxsize=3)
def _engine(lang: str):
    import sherpa_onnx

    d = voices_dir()
    model = d / lang / "model.onnx"
    if not model.exists():
        return None
    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=str(model), tokens=str(d / lang / "tokens.txt"),
                                                       data_dir=str(d / "espeak-ng-data")),
            num_threads=2, provider="cpu"),
        max_num_sentences=1)
    return sherpa_onnx.OfflineTts(cfg)


def available(lang: str) -> bool:
    return (voices_dir() / lang / "model.onnx").exists()


def to_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def synthesize(text: str, lang: str) -> bytes | None:
    """WAV bytes, or None when no voice is installed for this language."""
    eng = _engine(lang)
    if eng is None or not text.strip():
        return None
    with _lock:
        audio = eng.generate(text, sid=0, speed=1.0)
    return to_wav(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
