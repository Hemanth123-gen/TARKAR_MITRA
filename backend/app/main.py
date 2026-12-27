"""Creates the FastAPI app and registers middleware, security headers, routers and background workers."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agents.policy import opa_client
from app.api.router import api_router
from app.config import get_settings
from app.core import live_events
from app.database.connection import dispose_engine
from app.graph import checkpoints
from app.integrations import outbox
from app.scheduler.jobs import build_scheduler
from app.security import headers
from app.services import job_runner

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def _warm_voice() -> None:
    """Load the voice models once so the first caller does not wait ~1 s (a missing voice is simply skipped)."""
    try:
        import numpy as np

        from app.voice import smart_turn, tts, vad

        vad.SileroVAD().probabilities(np.zeros(1024, dtype=np.float32))
        smart_turn.turn_complete_probability(np.zeros(16000, dtype=np.float32))
        for lang in ("mr", "hi", "en"):
            if tts.available(lang):
                tts.synthesize("नमस्कार", lang)
    except Exception:  # noqa: BLE001 - voice is optional; typing always works
        logging.getLogger(__name__).warning("voice warm-up failed", exc_info=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = asyncio.Event()
    worker = asyncio.create_task(outbox.run_forever(stop))
    jobs = asyncio.create_task(job_runner.run_forever(stop))
    live = asyncio.create_task(live_events.run_forever(stop))
    scheduler = build_scheduler()
    scheduler.start()
    await checkpoints.open_saver()
    asyncio.create_task(asyncio.to_thread(_warm_voice))  # voices + VAD/turn models load in the background
    yield
    scheduler.shutdown(wait=False)
    await checkpoints.close_saver()
    stop.set()
    await worker
    await jobs
    await live
    await opa_client.close()
    await dispose_engine()


settings = get_settings()
app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.3.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
headers.install(app)
app.include_router(api_router)
