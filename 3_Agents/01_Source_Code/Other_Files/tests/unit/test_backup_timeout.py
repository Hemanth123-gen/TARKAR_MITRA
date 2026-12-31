"""A2: the server CPU backup gets its own, longer time limit; the fast paths keep 25 s."""
import asyncio

import pytest

from app.config import get_settings
from app.services import inference_gateway as g


class FakeClient:
    seen: list[tuple[str, float]] = []

    def __init__(self, base_url, timeout):
        self.url, self.timeout = base_url, timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, path, json):
        FakeClient.seen.append((self.url, self.timeout))
        raise g.httpx.ConnectError("no model in this test")


@pytest.fixture
def no_worker(monkeypatch):
    async def offline(*a, **k):
        raise g.WorkerUnavailable("off")
    monkeypatch.setattr(g.hub, "call", offline)
    monkeypatch.setattr(g.httpx, "AsyncClient", FakeClient)
    FakeClient.seen = []


def test_backup_has_its_own_limit_and_primary_keeps_the_fast_one(no_worker, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_primary_url", "http://primary:11434")
    monkeypatch.setattr(s, "llm_backup_url", "http://backup:11434")
    with pytest.raises(g.InferenceUnavailable):
        asyncio.run(g.generate_json("sys", "user", {"type": "object"}))
    limits = dict(FakeClient.seen)
    assert limits["http://primary:11434"] == s.llm_timeout_seconds == 25.0
    assert limits["http://backup:11434"] == s.llm_backup_timeout_seconds == 90.0
