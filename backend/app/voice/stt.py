"""Speech-to-text through the worker hub: laptop GPU worker first, the server's CPU backup worker second.

Audio goes to workers only over the mTLS worker link; it never leaves our own machines.
"""
from __future__ import annotations

import base64
import logging

import numpy as np

from app.services.worker_hub import WorkerUnavailable, hub

log = logging.getLogger(__name__)
TIMEOUT_SECONDS = 10.0


class SttUnavailable(Exception):
    """No worker could transcribe: the session switches to typing."""


def mode() -> str:
    w = hub.pick("stt")
    if w is None:
        return "text-only"
    return "cpu-backup" if w.backup else "gpu"


def early_allowed() -> bool:
    """Early (speculative) speech-to-text only on the laptop GPU worker: on the server's small CPU backup a
    thrown-away job would slow the real one."""
    w = hub.pick("stt")
    return w is not None and not w.backup


async def transcribe(audio16k: np.ndarray, lang: str) -> dict:
    pcm = (np.clip(audio16k, -1, 1) * 32767).astype("<i2").tobytes()
    body = {"audio_b64": base64.b64encode(pcm).decode(), "lang": lang}
    tried: set[str] = set()
    for _ in range(2):  # primary, then the next best (usually the CPU backup) - never the same worker twice
        w = hub.pick("stt", frozenset(tried))
        if w is None:
            break
        tried.add(w.worker_id)
        others = frozenset(set(hub.workers) - {w.worker_id})  # pin this call to exactly worker w
        try:
            data, worker_id = await hub.call("stt", body, timeout=TIMEOUT_SECONDS, exclude=others)
            return {**data, "worker": worker_id}
        except WorkerUnavailable as exc:
            log.warning("speech-to-text on %s failed: %s", w.worker_id, exc)
    raise SttUnavailable("no speech-to-text worker available")
