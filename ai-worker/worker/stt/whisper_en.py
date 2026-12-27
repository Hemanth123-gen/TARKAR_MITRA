"""English speech-to-text: faster-whisper small (MIT), on the laptop GPU when it can, else int8 on the CPU.

Measured on the 15 English test clips (tests/voice, 27 Dec): GPU float16 = SAME words as CPU int8 (WER real 0.061,
synthetic 0.046) but ~160 ms instead of ~1.7 s. beam_size 5 was tried and was worse (0.071), so greedy stays.
A short hint with Nanded taluka names and civic words fixes local names ("Hadgaon", "pothole").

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

HINT = ("Nanded district complaint. Talukas: Ardhapur, Bhokar, Biloli, Deglur, Dharmabad, Hadgaon, Himayatnagar, "
        "Kandhar, Kinwat, Loha, Mahur, Mudkhed, Mukhed, Naigaon, Umri. Pothole, streetlight, garbage, drainage, "
        "water supply, gram panchayat, ward, bus stand.")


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


class WhisperEnglish:
    def __init__(self) -> None:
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
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, initial_prompt=HINT,
                                            vad_filter=False, condition_on_previous_text=False,
                                            without_timestamps=True)
        return " ".join(s.text.strip() for s in segments).strip()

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
