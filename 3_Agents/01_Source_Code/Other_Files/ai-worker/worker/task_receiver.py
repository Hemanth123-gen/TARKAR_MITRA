"""Receives inference tasks from the server and sends back results (one task never blocks another)."""
from __future__ import annotations

import asyncio
import json
import logging

from worker import task_dispatcher

log = logging.getLogger(__name__)
MAX_PARALLEL = 2  # LLM/embedding jobs: a 6 GB GPU only queues more of them inside Ollama
STT_PARALLEL = 2  # speech-to-text has its OWN slots: a citizen on the voice line never waits behind a draft


class TaskReceiver:
    def __init__(self, send, ollama_url: str) -> None:
        self.send = send
        self.ollama_url = ollama_url
        self.slots = asyncio.Semaphore(MAX_PARALLEL)
        self.stt_slots = asyncio.Semaphore(STT_PARALLEL)
        self.busy = 0

    async def handle(self, raw: str) -> None:
        msg = json.loads(raw)
        if msg.get("type") != "job":
            return
        asyncio.create_task(self._run(msg))

    async def _run(self, msg: dict) -> None:
        async with self.stt_slots if msg.get("kind") == "stt" else self.slots:
            self.busy += 1
            try:
                data = await task_dispatcher.dispatch(msg["kind"], msg.get("body") or {}, self.ollama_url)
                await self.send({"type": "result", "id": msg["id"], "ok": True, "data": data})
            except Exception as exc:  # noqa: BLE001 - every failure is reported; the server falls back
                log.warning("job %s failed: %s", msg.get("kind"), type(exc).__name__)
                await self.send({"type": "result", "id": msg["id"], "ok": False, "error": type(exc).__name__})
            finally:
                self.busy -= 1
