"""Tracks locally available Ollama models and keeps the important ones loaded (warm) on the GPU."""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)


class ModelManager:
    def __init__(self, ollama_url: str, wanted: tuple[str, ...]) -> None:
        self.ollama_url = ollama_url
        self.wanted = wanted
        self.available: list[str] = []
        self.stt_ready = False  # set after speech-to-text models load (warm_stt)

    def warm_stt(self) -> None:
        """Load + warm speech-to-text once (slow: ~10-30 s). Without it the worker still serves the LLM."""
        from worker import stt

        stt.warm()
        self.stt_ready = stt.ready()

    async def refresh(self) -> list[str]:
        async with httpx.AsyncClient(base_url=self.ollama_url, timeout=5) as client:
            r = await client.get("/api/tags")
        r.raise_for_status()
        self.available = [m["name"] for m in r.json().get("models", [])]
        missing = [m for m in self.wanted if not any(a.startswith(m) for a in self.available)]
        if missing:
            log.warning("models missing locally (run: ollama pull <name>): %s", missing)
        return self.available

    async def warm(self) -> None:
        """Load the wanted models once so the first real job is fast (plan demo checklist)."""
        async with httpx.AsyncClient(base_url=self.ollama_url, timeout=120) as client:
            for name in self.wanted:
                try:
                    if name.startswith("bge"):
                        await client.post("/api/embed", json={"model": name, "input": ["warm up"], "keep_alive": "30m"})
                    else:
                        await client.post("/api/generate", json={"model": name, "prompt": "", "keep_alive": "30m"})
                    log.info("warmed %s", name)
                except httpx.HTTPError as exc:
                    log.warning("could not warm %s: %s", name, type(exc).__name__)

    def capabilities(self) -> list[str]:
        caps = []
        if any(not a.startswith("bge") for a in self.available):
            caps.append("chat")
        if any(a.startswith("bge-m3") for a in self.available):
            caps.append("embed")
        if self.stt_ready:
            caps.append("stt")
        return caps
