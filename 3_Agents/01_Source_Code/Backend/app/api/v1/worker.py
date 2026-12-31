"""AI worker link: the laptop GPU worker connects OUT to this WebSocket (no open ports on the laptop).

Two locks before a worker is accepted:
  1. mTLS - Caddy's port 8443 accepts only a client certificate signed by our private CA and passes the verified
     certificate's SHA-256 fingerprint in X-Worker-Cert (Caddy strips that header on the public port 443).
  2. WORKER_TOKEN - a secret sent in the Authorization header, compared in constant time.
Every connect / disconnect is written to the audit log.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.config import get_settings
from app.core.unit_of_work import UnitOfWork
from app.database.connection import get_sessionmaker
from app.dependencies import require_roles
from app.services import inference_gateway
from app.services.worker_hub import Worker, hub

log = logging.getLogger(__name__)
router = APIRouter(prefix="/worker", tags=["ai worker"])
ALLOWED_CAPABILITIES = {"chat", "embed", "stt"}
MAX_MESSAGE_BYTES = 8 * 1024 * 1024  # embeddings for a batch fit easily; anything bigger is refused


def _authorised(ws: WebSocket) -> tuple[bool, str]:
    s = get_settings()
    fingerprint = ws.headers.get("x-worker-cert", "").strip()
    token = ws.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not s.worker_token:
        return False, "worker link disabled (WORKER_TOKEN empty)"
    if not fingerprint:
        return False, "no verified client certificate (must come through the mTLS port)"
    if not hmac.compare_digest(token.encode(), s.worker_token.encode()):
        return False, "bad worker token"
    return True, fingerprint


async def _audit(action: str, worker_id: str, summary: str) -> None:
    async with get_sessionmaker()() as db, UnitOfWork(db) as uow:
        await uow.audit(actor_type="SYSTEM", actor_id=f"worker:{worker_id}"[:64], action=action,
                        record_type="ai_worker", record_id=worker_id[:64], summary=summary[:500])


@router.websocket("/connect")
async def connect(ws: WebSocket):
    ok, detail = _authorised(ws)
    if not ok:
        log.warning("AI worker refused: %s", detail)
        await ws.close(code=4401, reason="unauthorised")
        return
    fingerprint = detail
    await ws.accept()
    worker: Worker | None = None
    send_lock = asyncio.Lock()

    async def send(msg: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(msg))

    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        caps = set(hello.get("capabilities") or []) & ALLOWED_CAPABILITIES
        worker_id = str(hello.get("worker_id") or "worker")[:40]
        if hello.get("type") != "hello" or not caps:
            await ws.close(code=4400, reason="hello expected")
            return
        worker = Worker(worker_id=worker_id, send=send, capabilities=caps,
                        models=[str(m)[:80] for m in (hello.get("models") or [])][:20],
                        cert_fingerprint=fingerprint, gpu=hello.get("gpu") or {},
                        backup=hello.get("role") == "cpu-backup")
        hub.register(worker)
        await _audit("AI_WORKER_CONNECTED", worker_id,
                     f"{'CPU backup' if worker.backup else 'GPU'} worker {worker_id} connected "
                     f"(cert {fingerprint[:16]}..., capabilities {sorted(caps)})")
        await send({"type": "welcome", "worker_id": worker_id})
        while True:
            raw = await ws.receive_text()
            if len(raw) > MAX_MESSAGE_BYTES:
                await ws.close(code=4413, reason="message too large")
                break
            hub.on_message(worker, json.loads(raw))
    except (WebSocketDisconnect, TimeoutError, json.JSONDecodeError, RuntimeError):
        pass
    finally:
        if worker is not None:
            hub.unregister(worker.worker_id, worker)
            await _audit("AI_WORKER_DISCONNECTED", worker.worker_id,
                         f"{'CPU backup' if worker.backup else 'GPU'} worker {worker.worker_id} "
                         f"disconnected after {worker.done} jobs")
        if ws.client_state != WebSocketState.DISCONNECTED:
            try:
                await ws.close()
            except RuntimeError:
                pass


@router.get("/status")
async def status(_: Annotated[dict, Depends(require_roles("SUPERVISOR", "ADMIN"))]) -> dict:
    """Detailed view for the officer dashboard / Trust & Scale Centre."""
    return {"workers": hub.status(), "cpu_backup": await inference_gateway.backup_status()}
