"""CPU worker models: speech-to-text only (IndicConformer int8 for Marathi/Hindi, faster-whisper small int8 for
English). The LLM backup is the server's Ollama container, which the API's inference gateway calls directly."""
from __future__ import annotations

from worker_shared import stt


class CpuModels:
    def __init__(self) -> None:
        self.available: list[str] = ["indic-conformer-600m (int8, cpu)", "faster-whisper-small (int8, cpu)"]
        self.stt_ready = False

    async def refresh(self) -> list[str]:
        """Called by the shared connection code before each session; CPU models are fixed, nothing to refresh."""
        return self.available

    def warm_stt(self) -> None:
        stt.warm()
        self.stt_ready = stt.ready()

    def capabilities(self) -> list[str]:
        return ["stt"] if self.stt_ready else []
