"""Creates the FastAPI app and registers middleware, security headers, routers and background workers."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agents.policy import opa_client
from app.api.router import api_router
from app.config import get_settings
from app.database.connection import dispose_engine
from app.graph import checkpoints
from app.integrations import outbox
from app.scheduler.jobs import build_scheduler
from app.security import headers
from app.services import job_runner

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = asyncio.Event()
    worker = asyncio.create_task(outbox.run_forever(stop))
    jobs = asyncio.create_task(job_runner.run_forever(stop))
    scheduler = build_scheduler()
    scheduler.start()
    await checkpoints.open_saver()
    yield
    scheduler.shutdown(wait=False)
    await checkpoints.close_saver()
    stop.set()
    await worker
    await jobs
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
