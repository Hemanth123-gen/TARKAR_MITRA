"""Smart Turn v3.2 (pipecat-ai, BSD-2, 8 MB ONNX, CPU ~12-65 ms): has the citizen FINISHED their sentence?

Supports 23 languages including Marathi and Hindi. Input = the whole current turn (last 8 s, zero-padded at the
front), turned into Whisper log-mel features exactly like the official WhisperFeatureExtractor(chunk_length=8)
does (checked against it in tests/unit/test_voice.py), so the backend does not need transformers/torch.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 16_000
N_FFT = 400
HOP = 160
SECONDS = 8
DIR = Path(__file__).parent / "models"


@lru_cache
def _session():
    import onnxruntime as ort
    ort.disable_telemetry_events()  # nothing about our usage leaves the server

    so = ort.SessionOptions()
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(DIR / "smart_turn_v3.2_cpu.onnx"), sess_options=so,
                                providers=["CPUExecutionProvider"])


@lru_cache
def _mel() -> np.ndarray:
    return np.load(DIR / "mel_filters_201x80.npy")  # (201, 80)


def _window() -> np.ndarray:
    n = np.arange(N_FFT)
    return (0.5 - 0.5 * np.cos(2 * np.pi * n / N_FFT)).astype(np.float64)  # periodic Hann


def features(audio: np.ndarray) -> np.ndarray:
    """(80, 800) log-mel features of the last 8 s, as Whisper's feature extractor computes them."""
    n = SR * SECONDS
    x = audio.astype(np.float64)
    x = x[-n:] if len(x) > n else np.pad(x, (n - len(x), 0))
    x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)                 # do_normalize=True
    x = np.pad(x, (N_FFT // 2, N_FFT // 2), mode="reflect")       # center=True
    frames = np.lib.stride_tricks.sliding_window_view(x, N_FFT)[::HOP]
    spec = np.abs(np.fft.rfft(frames * _window(), axis=-1)) ** 2  # (801, 201)
    mel = spec[:-1] @ _mel()                                      # drop last frame -> (800, 80)
    log = np.log10(np.maximum(mel, 1e-10))
    log = np.maximum(log, log.max() - 8.0)
    return ((log + 4.0) / 4.0).T.astype(np.float32)               # (80, 800)


def turn_complete_probability(audio: np.ndarray) -> float:
    feats = features(audio)[None, ...]
    return float(_session().run(None, {"input_features": feats})[0][0][0])
