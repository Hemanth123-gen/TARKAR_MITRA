"""Starts the server CPU backup worker (Docker service `cpu-worker`, server only).

It connects to the API's worker hub exactly like the laptop: outbound wss to Caddy :8443 with its OWN client
certificate (signed by our private CA) + the WORKER_TOKEN, and announces role "cpu-backup", so the hub uses it
only when no laptop GPU worker can take a speech-to-text job.
"""
from __future__ import annotations

import asyncio
import logging
import os

os.environ.setdefault("WORKER_ROLE", "cpu-backup")
os.environ.setdefault("WORKER_ID", "server-cpu")

from worker_shared import config, connection  # noqa: E402 - role must be set before config loads

from worker.model_manager import CpuModels  # noqa: E402


async def main() -> None:
    cfg = config.load()
    models = CpuModels()
    await asyncio.to_thread(models.warm_stt)
    await connection.run_forever(cfg, models)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(main())
