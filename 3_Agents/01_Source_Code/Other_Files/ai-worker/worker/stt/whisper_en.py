"""English speech-to-text: faster-whisper small (MIT), on the laptop GPU when it can, else int8 on the CPU.

Measured on the 15 English test clips (tests/voice, 27 Dec): GPU float16 = SAME words as CPU int8 (WER real 0.061,
synthetic 0.046) but ~160 ms instead of ~1.7 s. beam_size 5 was tried and was worse (0.071), so greedy stays.
No text hint: on short/noisy audio Whisper repeated the hint as the transcript (29 Dec); taluka names
are matched by code afterwards (core/talukas.py).

STT_EN_DEVICE=auto (default: GPU, falls back to the CPU by itself) | cuda | cpu.  STT_EN_MODEL=small (default) | base.
On Windows the GPU needs NVIDIA's cuBLAS 12 DLLs: STT_CUDA_DLL_DIR, else the copy that ships with Ollama (already
installed on the laptop for the LLM). If the GPU fails at load OR during a call, the engine moves to the CPU.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


def cuda_dll_dir() -> Path | None:
    """Folder with cublas64_12.dll (Windows only; on Linux the system libraries are used)."""
    if os.name != "nt":
        return None
    for c in (os.environ.get("STT_CUDA_DLL_DIR", ""),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\lib\ollama\cuda_v12")):
        if c and (Path(c) / "cublas64_12.dll").exists():
            return Path(c)
    return None


def _use_dll_dir(d: Path) -> None:
    if str(d) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = f"{d}{os.pathsep}{os.environ.get('PATH', '')}"  # CTranslate2 loads cuBLAS by name
        os.add_dll_directory(str(d))


# Phrases Whisper writes on silence or noise (well-known hallucinations); a turn that is only this is "not heard".
PHANTOM = {"thank you", "thank you very much", "thanks", "thanks for watching", "thank you for watching", "you",
           "bye", "subscribe", "please subscribe", "so", "the end"}


# Local names and civic words as hotwords (not a prompt): "pothole", "Hadgaon" come out right (29 Dec test clips).
HOTWORDS = ("Nanded Hadgaon Kinwat Loha Mukhed Deglur Biloli Ardhapur Bhokar Kandhar Mahur Mudkhed Naigaon Umri "
            "Dharmabad Himayatnagar pothole streetlight garbage drainage harassed harassment girls women "
            "eve-teasing stalking unsafe")


def _is_noise(seg) -> bool:
    """Measured 29 Dec: real speech no_speech <= 0.02 and avg_logprob > -0.25; room noise / echo turns
    no_speech >= 0.45 and avg_logprob <= -0.66. The line sits between the two."""
    no_speech, logprob = getattr(seg, "no_speech_prob", 0.0), getattr(seg, "avg_logprob", 0.0)
    return (no_speech > 0.4 and logprob < -0.5) or logprob < -1.0


def drop_phantom(text: str) -> str:
    plain = " ".join(text.lower().replace(".", " ").replace(",", " ").replace("!", " ").replace("?", " ").split())
    return "" if plain in PHANTOM else text


class WhisperEnglish:
    def __init__(self) -> None:
        # the laptop GPU uses "small"; the server CPU backup sets STT_EN_MODEL=base (measured 30 Dec on 2 CPU
        # threads: small 4.2-4.8 s, base ~1.4 s for a 4-8 s turn)
        self.size = os.environ.get("STT_EN_MODEL", "small")
        self.threads = max(2, (os.cpu_count() or 4) // 2)
        self._lock = threading.Lock()
        self.model = None
        want = os.environ.get("STT_EN_DEVICE", "auto")
        if want in ("auto", "cuda"):
            try:
                d = cuda_dll_dir()
                if d is not None:
                    _use_dll_dir(d)
                self._load("cuda", "float16")
                self._run(np.zeros(16_000, dtype=np.float32))  # proves cuBLAS really loads
            except Exception as exc:  # noqa: BLE001 - no GPU / no DLLs: the CPU still works
                if want == "cuda":
                    raise
                log.warning("English speech-to-text: GPU not usable (%s); using the CPU", type(exc).__name__)
                self.model = None
        if self.model is None:
            self._load("cpu", "int8")

    def _load(self, device: str, compute: str) -> None:
        from faster_whisper import WhisperModel

        try:  # the downloaded copy first: no internet call at start-up
            self.model = WhisperModel(self.size, device=device, compute_type=compute, cpu_threads=self.threads,
                                      local_files_only=True)
        except Exception:  # noqa: BLE001 - not downloaded yet
            self.model = WhisperModel(self.size, device=device, compute_type=compute, cpu_threads=self.threads)
        self.device = device
        self.name = f"faster-whisper-{self.size} ({device}, {compute})"

    def _run(self, audio: np.ndarray) -> str:
        # No text prompt: on short or noisy audio Whisper wrote the prompt itself back as the "transcript"
        # (measured 29 Dec: 7 of 10 noise turns came back as "Nanded district complaint..." / "Thank you").
        # Silero VAD inside faster-whisper skips non-speech; segments the model marks as non-speech are dropped.
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=True, hotwords=HOTWORDS,
                                            condition_on_previous_text=False, without_timestamps=True)
        kept = [s.text.strip() for s in segments if not _is_noise(s)]
        return drop_phantom(" ".join(kept).strip())

    def spoken_language(self, audio: np.ndarray) -> tuple[str, float]:
        """Which language is spoken in this turn (Whisper's language ID): ("hi", 0.83), ("en", 0.71)..."""
        with self._lock:
            lang, prob, _ = self.model.detect_language(audio.astype(np.float32))
        return lang, float(prob)

    def transcribe(self, audio16k: np.ndarray, lang: str = "en") -> dict:
        t0 = time.perf_counter()
        audio = audio16k.astype(np.float32)
        with self._lock:
            try:
                text = self._run(audio)
            except RuntimeError as exc:
                if self.device != "cuda":
                    raise
                log.warning("English speech-to-text: GPU failed (%s); moving to the CPU", exc)
                self._load("cpu", "int8")
                text = self._run(audio)
        return {"text": text, "lang": "en", "engine": self.name, "ms": round((time.perf_counter() - t0) * 1000)}
