"""Connects the laptop worker OUT to the server over mTLS + token, and reconnects automatically.

No port is opened on the laptop, so it works behind venue Wi-Fi or a phone hotspot.
"""
from __future__ import annotations

import asyncio
import json
import logging
import ssl

import websockets

from worker import health
from worker.config import Config
from worker.model_manager import ModelManager
from worker.task_receiver import TaskReceiver

log = logging.getLogger(__name__)
HEALTH_EVERY = 5


def tls_context(cfg: Config) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=str(cfg.server_ca) if cfg.server_ca else None)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cfg.client_cert), keyfile=str(cfg.client_key))
    return ctx


async def run_forever(cfg: Config, models: ModelManager) -> None:
    backoff = 1
    while True:
        try:
            await _session(cfg, models)
            backoff = 1
        except (TimeoutError, OSError, websockets.WebSocketException, ssl.SSLError) as exc:
            log.warning("connection lost (%s); retrying in %ss", type(exc).__name__, backoff)
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)


async def _session(cfg: Config, models: ModelManager) -> None:
    await models.refresh()
    # ping_timeout 60 s: a busy laptop (speech-to-text + LLM on the CPU) must not drop the link mid-job
    async with websockets.connect(cfg.server_url, ssl=tls_context(cfg), open_timeout=15, ping_interval=20,
                                  ping_timeout=60, max_size=16 * 1024 * 1024,
                                  additional_headers={"Authorization": f"Bearer {cfg.token}"}) as ws:
        lock = asyncio.Lock()

        async def send(msg: dict) -> None:
            async with lock:
                await ws.send(json.dumps(msg))

        await send({"type": "hello", "worker_id": cfg.worker_id, "capabilities": models.capabilities(),
                    "role": cfg.role,
                    "models": models.available, "gpu": health.gpu()})
        welcome = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        log.info("connected to server as %s", welcome.get("worker_id"))
        receiver = TaskReceiver(send, cfg.ollama_url)

        async def heartbeat() -> None:
            while True:
                await asyncio.sleep(HEALTH_EVERY)
                await send({"type": "health", "gpu": health.gpu(), "busy": receiver.busy})

        beat = asyncio.create_task(heartbeat())
        try:
            async for raw in ws:
                await receiver.handle(raw)
        finally:
            beat.cancel()
