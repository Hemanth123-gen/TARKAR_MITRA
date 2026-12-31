"""Hub for AI workers that connect OUT to the server (laptop GPU now; more GPUs later, no code change).

Security: the worker reaches us only through Caddy's mTLS port (client certificate signed by our private CA),
then proves itself again with WORKER_TOKEN. Caddy passes the verified certificate fingerprint in a header that
it strips on the public port, so it cannot be faked from the internet.

Protocol (JSON over WebSocket):
    worker -> hub   {"type": "hello", "worker_id", "capabilities": ["chat", "embed"], "models": [...], "gpu": {...}}
    hub -> worker   {"type": "job", "id", "kind": "chat"|"embed", "body": {...Ollama request...}}
    worker -> hub   {"type": "result", "id", "ok": true, "data": {...}}  or  {..., "ok": false, "error"}
    worker -> hub   {"type": "health", "gpu": {...}, "busy": n}          (every few seconds)

Jobs go to the least busy worker that has the capability. A worker that stops sending health for 30 s is dropped.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)
STALE_SECONDS = 30  # a busy laptop may delay its health message; 30 s avoids false "offline"


class WorkerUnavailable(Exception):
    """No connected worker could do the job (caller moves on to the CPU backup)."""


@dataclass
class Worker:
    worker_id: str
    send: Any  # async callable(dict)
    capabilities: set[str]
    models: list[str]
    cert_fingerprint: str
    gpu: dict = field(default_factory=dict)
    connected_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    pending: dict[str, asyncio.Future] = field(default_factory=dict)
    done: int = 0
    failed: int = 0
    backup: bool = False  # the server's CPU worker: used only when no laptop GPU worker can take the job

    @property
    def alive(self) -> bool:
        return time.time() - self.last_seen < STALE_SECONDS


class Hub:
    def __init__(self) -> None:
        self.workers: dict[str, Worker] = {}

    # ---- connection lifecycle ----
    def register(self, w: Worker) -> None:
        old = self.workers.get(w.worker_id)
        if old is not None:  # same worker reconnected: fail its old in-flight jobs so callers fall back
            self._fail_pending(old, "worker reconnected")
        self.workers[w.worker_id] = w
        log.info("AI worker online: %s %s", w.worker_id, sorted(w.capabilities))

    def unregister(self, worker_id: str, w: Worker | None = None) -> None:
        current = self.workers.get(worker_id)
        if current is not None and (w is None or current is w):
            del self.workers[worker_id]
            self._fail_pending(current, "worker disconnected")
            log.info("AI worker offline: %s", worker_id)

    def on_message(self, w: Worker, msg: dict) -> None:
        w.last_seen = time.time()
        kind = msg.get("type")
        if kind == "health":
            w.gpu = msg.get("gpu") or {}
        elif kind == "result":
            fut = w.pending.pop(str(msg.get("id")), None)
            if fut is not None and not fut.done():
                if msg.get("ok"):
                    w.done += 1
                    fut.set_result(msg.get("data") or {})
                else:
                    w.failed += 1
                    fut.set_exception(WorkerUnavailable(str(msg.get("error", "worker error"))[:200]))

    @staticmethod
    def _fail_pending(w: Worker, reason: str) -> None:
        for fut in w.pending.values():
            if not fut.done():
                fut.set_exception(WorkerUnavailable(reason))
        w.pending.clear()

    # ---- jobs ----
    def pick(self, capability: str, exclude: frozenset[str] = frozenset()) -> Worker | None:
        """Laptop GPU workers first (least busy), the server CPU backup worker only after them."""
        ready = [w for w in self.workers.values()
                 if w.alive and capability in w.capabilities and w.worker_id not in exclude]
        return min(ready, key=lambda w: (w.backup, len(w.pending))) if ready else None

    async def call(self, capability: str, body: dict, timeout: float,
                   exclude: frozenset[str] = frozenset()) -> tuple[dict, str]:
        w = self.pick(capability, exclude)
        if w is None:
            raise WorkerUnavailable(f"no worker online for {capability}")
        job_id = uuid.uuid4().hex
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        w.pending[job_id] = fut
        try:
            await w.send({"type": "job", "id": job_id, "kind": capability, "body": body})
            return await asyncio.wait_for(fut, timeout=timeout), w.worker_id
        except TimeoutError as exc:
            w.failed += 1
            raise WorkerUnavailable(f"worker {w.worker_id} timed out") from exc
        except WorkerUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - socket already closed etc.
            raise WorkerUnavailable(f"send failed: {type(exc).__name__}") from exc
        finally:
            w.pending.pop(job_id, None)

    def status(self) -> list[dict]:
        return [{"worker_id": w.worker_id, "online": w.alive, "backup": w.backup,
                 "capabilities": sorted(w.capabilities),
                 "models": w.models, "gpu": w.gpu, "busy": len(w.pending), "done": w.done, "failed": w.failed,
                 "connected_seconds": int(time.time() - w.connected_at),
                 "cert_fingerprint": (w.cert_fingerprint[:16] + "...") if w.cert_fingerprint else None}
                for w in self.workers.values()]


hub = Hub()
