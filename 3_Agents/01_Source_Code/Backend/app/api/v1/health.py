"""Readiness and liveness checks for deployment."""
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Response

from app.config import get_settings
from app.database.connection import check_database
from app.services import inference_gateway
from app.services.worker_hub import hub

router = APIRouter(prefix="/health", tags=["health"])


async def check_opa() -> dict:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=settings.opa_timeout_seconds * 5) as client:
            r = await client.get(f"{settings.opa_url}/health")
        return {"ok": r.status_code == 200}
    except httpx.HTTPError as exc:
        return {"ok": False, "error": type(exc).__name__}


@router.get("/live")
async def live() -> dict:
    """The API process is running."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response) -> dict:
    """All core services the API depends on are reachable."""
    db = await check_database()
    opa = await check_opa()
    ok = db["ok"] and opa["ok"]
    response.status_code = 200 if ok else 503
    return {"status": "ok" if ok else "degraded", "database": db, "opa": opa}


@router.get("/ai")
async def ai() -> dict:
    """Which AI path is live right now (public, no details): laptop GPU worker, CPU backup, or human review only."""
    gpu = any(w["online"] and not w.get("backup") for w in hub.status())  # the server CPU worker is not the GPU
    backup = await inference_gateway.backup_status()
    mode = "gpu" if gpu else "cpu-backup" if backup["ready"] else "human-review-only"
    last = inference_gateway.backup_last_answer
    return {"gpu_worker": "online" if gpu else "offline", "cpu_backup": "ready" if backup["ready"] else "offline",
            "mode": mode,
            # B7 (added fields only): "ready" means reachable with its models; it is much slower than the GPU.
            "cpu_backup_text": "running, but slower than the GPU" if backup["ready"] else "offline",
            "cpu_backup_last_answer_at": datetime.fromtimestamp(last["at"], UTC).isoformat() if last["at"] else None,
            "cpu_backup_last_answer_ms": last["ms"]}
