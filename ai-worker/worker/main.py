"""Starts the laptop GPU worker:  python -m worker.main   (from the ai-worker folder)."""
from __future__ import annotations

import asyncio
import logging

from worker import config, connection
from worker.model_manager import ModelManager


async def main() -> None:
    cfg = config.load()
    models = ModelManager(cfg.ollama_url, cfg.models)
    await models.refresh()
    await models.warm()
    if cfg.stt:  # speech-to-text loads before connecting, so "stt" is announced in the hello message
        await asyncio.to_thread(models.warm_stt)
    await connection.run_forever(cfg, models)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
