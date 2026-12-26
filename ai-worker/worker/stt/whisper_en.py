"""English speech-to-text: faster-whisper (MIT), int8 on CPU so the GPU stays free for the LLM.

STT_EN_MODEL=small (default, accurate, ~1.8 s for 5 s audio on the laptop CPU) or base (~0.5 s, a few more errors).
A short hint with Nanded taluka names and civic words fixes local names ("Hadgaon", "pothole") - measured on the
voice test set. STT_EN_DEVICE=cuda uses the GPU when it has room.
"""
from __future__ import annotations

import os
import threading
import time

import numpy as np

HINT = ("Nanded district complaint. Talukas: Ardhapur, Bhokar, Biloli, Deglur, Dharmabad, Hadgaon, Himayatnagar, "
        "Kandhar, Kinwat, Loha, Mahur, Mudkhed, Mukhed, Naigaon, Umri. Pothole, streetlight, garbage, drainage, "
        "water supply, gram panchayat, ward, bus stand.")


class WhisperEnglish:
    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        device = os.environ.get("STT_EN_DEVICE", "cpu")
        compute = "int8_float16" if device == "cuda" else "int8"
        threads = max(2, (os.cpu_count() or 4) // 2)
        size = os.environ.get("STT_EN_MODEL", "small")
        try:  # the downloaded copy first: no internet call at start-up
            self.model = WhisperModel(size, device=device, compute_type=compute, cpu_threads=threads,
                                      local_files_only=True)
        except Exception:  # noqa: BLE001 - not downloaded yet
            self.model = WhisperModel(size, device=device, compute_type=compute, cpu_threads=threads)
        self.name = f"faster-whisper-{size} ({device}, {compute})"
        self._lock = threading.Lock()

    def transcribe(self, audio16k: np.ndarray, lang: str = "en") -> dict:
        t0 = time.perf_counter()
        with self._lock:
            segments, _ = self.model.transcribe(audio16k.astype(np.float32), language="en", beam_size=1,
                                                initial_prompt=HINT,
                                                vad_filter=False, condition_on_previous_text=False,
                                                without_timestamps=True)
            text = " ".join(s.text.strip() for s in segments).strip()
        return {"text": text, "lang": "en", "engine": self.name, "ms": round((time.perf_counter() - t0) * 1000)}
