"""B7: the Trust Centre shows when the CPU backup last gave a REAL answer, not only that it is reachable."""
import asyncio

from app.api.v1 import health
from app.config import get_settings
from app.services import inference_gateway as g


class Resp:
    def raise_for_status(self):
        return None

    def json(self):
        return {"message": {"content": '{"category_id": "C009"}'}}


class BackupClient:
    def __init__(self, base_url, timeout):
        self.url = base_url

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, path, json):
        if "backup" not in self.url:
            raise g.httpx.ConnectError("primary down")
        return Resp()


def test_backup_answer_is_recorded_and_shown(monkeypatch):
    async def offline(*a, **k):
        raise g.WorkerUnavailable("off")

    async def ready():
        return {"ready": True}

    s = get_settings()
    monkeypatch.setattr(s, "llm_primary_url", "http://primary:11434")
    monkeypatch.setattr(s, "llm_backup_url", "http://backup:11434")
    monkeypatch.setattr(g.hub, "call", offline)
    monkeypatch.setattr(g.hub, "status", lambda: [])
    monkeypatch.setattr(g.httpx, "AsyncClient", BackupClient)
    monkeypatch.setattr(g, "backup_status", ready)
    monkeypatch.setattr(g, "backup_last_answer", {"at": None, "ms": None})

    before = asyncio.run(health.ai())
    assert before["cpu_backup"] == "ready" and before["cpu_backup_last_answer_at"] is None  # old value kept

    answer = asyncio.run(g.generate_json("sys", "user", {"type": "object"}))
    assert answer.endpoint == "backup"

    after = asyncio.run(health.ai())
    assert after["cpu_backup"] == "ready" and after["mode"] == "cpu-backup"
    assert after["cpu_backup_text"] == "running, but slower than the GPU"
    assert after["cpu_backup_last_answer_at"] is not None and after["cpu_backup_last_answer_ms"] is not None
