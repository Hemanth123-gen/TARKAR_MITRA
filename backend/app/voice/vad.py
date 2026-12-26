"""Silero VAD (v6.3, ONNX, CPU): is the citizen speaking right now? < 1 ms per 32 ms frame.

Feed 16 kHz mono float32 audio in any chunk size; it is processed in 512-sample windows (Silero's size)
with the 64-sample context Silero v5+ expects. One SileroVAD object per voice session (it keeps state).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 16_000
WINDOW = 512          # 32 ms
CONTEXT = 64
MODEL = Path(__file__).parent / "models" / "silero_vad.onnx"


@lru_cache
def _session():
    import onnxruntime as ort
    ort.disable_telemetry_events()  # nothing about our usage leaves the server

    so = ort.SessionOptions()
    so.inter_op_num_threads = 1
    so.intra_op_num_threads = 1
    return ort.InferenceSession(str(MODEL), sess_options=so, providers=["CPUExecutionProvider"])


class SileroVAD:
    def __init__(self, threshold: float = 0.5) -> None:
        self.threshold = threshold
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros((1, CONTEXT), dtype=np.float32)
        self.buf = np.zeros(0, dtype=np.float32)
        self.sr = np.array(SR, dtype=np.int64)

    def probabilities(self, audio: np.ndarray) -> list[float]:
        """Speech probability for every complete 32 ms window in the new audio."""
        self.buf = np.concatenate([self.buf, audio.astype(np.float32)])
        out = []
        sess = _session()
        while len(self.buf) >= WINDOW:
            frame, self.buf = self.buf[:WINDOW], self.buf[WINDOW:]
            x = np.concatenate([self.context, frame[None, :]], axis=1)
            prob, self.state = sess.run(None, {"input": x, "state": self.state, "sr": self.sr})
            self.context = x[:, -CONTEXT:]
            out.append(float(prob[0][0]))
        return out
