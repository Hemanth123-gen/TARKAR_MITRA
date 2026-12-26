"""One voice conversation: turns raw audio into turns, decides end-of-speech, and measures latency.

End of a turn (plan section 5): Silero VAD marks speech; after a short silence Smart Turn v3 checks whether the
sentence is finished (checked at 600 / 800 ms of silence; forced at 900 ms). The citizen can also press
"done". All timing uses AUDIO time, so it is independent of how fast frames arrive.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from app.voice import smart_turn
from app.voice.vad import SileroVAD

SR = 16_000
WIN_MS = 32                       # one Silero window
SPEECH_ON = 0.5
SPEECH_OFF = 0.35
START_WINDOWS = 2                 # 64 ms of speech starts a turn
# Smart Turn checks during silence, and how sure it must be at each check. People pause ~0.3 s between two
# sentences of ONE complaint; checking at 200 ms cut 22 of 45 test clips mid-complaint, 600 ms cut 1 of 45
# (tests/voice, measured 30 Dec). Forced end at 900 ms keeps the first reply sound within 1 s even when Smart Turn
# is unsure (same 1/45 split rate as forcing at 1500 ms). The "done" button still ends a turn at once.
TURN_DONE_AT = {600: 0.5, 800: 0.4}
CHECK_AT_MS = tuple(TURN_DONE_AT)
FORCE_END_MS = 900
PREROLL_MS = 300
MAX_TURN_SECONDS = 15


@dataclass
class Turn:
    audio: np.ndarray
    reason: str                   # "smart_turn" | "silence" | "button" | "max_length"
    last_speech_at: float         # perf_counter() when the last speech window arrived
    silence_ms: int

    @property
    def seconds(self) -> float:
        return len(self.audio) / SR


@dataclass
class TurnDetector:
    vad: SileroVAD = field(default_factory=SileroVAD)
    speaking: bool = False
    _pre: list[np.ndarray] = field(default_factory=list)
    _turn: list[np.ndarray] = field(default_factory=list)
    _speech_run: int = 0
    _silence_ms: int = 0
    _checked: set[int] = field(default_factory=set)
    _last_speech_at: float = 0.0
    _pending: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float32))

    def feed(self, pcm16: bytes) -> tuple[list[str], Turn | None]:
        """Add audio. Returns (events, finished turn or None). events: 'speech_start' / 'speech_end'."""
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        self._pending = np.concatenate([self._pending, audio])
        events: list[str] = []
        win = SR * WIN_MS // 1000
        probs = self.vad.probabilities(audio)
        for p in probs:
            chunk, self._pending = self._pending[:win], self._pending[win:]
            if not self.speaking:
                self._pre = (self._pre + [chunk])[-(PREROLL_MS // WIN_MS):]
                self._speech_run = self._speech_run + 1 if p >= SPEECH_ON else 0
                if self._speech_run >= START_WINDOWS:
                    self.speaking, self._turn = True, list(self._pre)
                    self._silence_ms, self._checked = 0, set()
                    self._last_speech_at = time.perf_counter()
                    events.append("speech_start")
                continue
            self._turn.append(chunk)
            if p >= SPEECH_OFF:
                self._silence_ms, self._checked = 0, set()
                self._last_speech_at = time.perf_counter()
            else:
                self._silence_ms += WIN_MS
            turn = self._maybe_end()
            if turn is not None:
                events.append("speech_end")
                return events, turn
        return events, None

    def _maybe_end(self) -> Turn | None:
        audio = np.concatenate(self._turn) if self._turn else np.zeros(0, dtype=np.float32)
        if len(audio) >= MAX_TURN_SECONDS * SR:
            return self._close(audio, "max_length")
        if self._silence_ms >= FORCE_END_MS:
            return self._close(audio, "silence")
        for at in CHECK_AT_MS:
            if self._silence_ms >= at and at not in self._checked:
                self._checked.add(at)
                if smart_turn.turn_complete_probability(audio) >= TURN_DONE_AT[at]:
                    return self._close(audio, "smart_turn")
        return None

    def force_end(self) -> Turn | None:
        """The citizen pressed 'done speaking'."""
        if not self._turn:
            return None
        return self._close(np.concatenate(self._turn), "button")

    def _close(self, audio: np.ndarray, reason: str) -> Turn:
        keep = max(0, len(audio) - max(0, self._silence_ms - 100) * SR // 1000)  # drop trailing silence
        turn = Turn(audio[:keep], reason, self._last_speech_at or time.perf_counter(), self._silence_ms)
        self.speaking, self._turn, self._pre = False, [], []
        self._speech_run, self._silence_ms, self._checked = 0, 0, set()
        return turn
