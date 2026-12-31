"""AI worker hub: jobs go to a live worker; disconnects and timeouts fail fast so the gateway can fall back."""
import asyncio

import pytest

from app.services.worker_hub import Hub, Worker, WorkerUnavailable


def make_worker(hub: Hub, wid: str = "w1", caps=("chat", "embed"), reply=None):
    sent = []

    async def send(msg):
        sent.append(msg)
        if reply is not None:
            asyncio.get_running_loop().call_soon(hub.on_message, w, reply(msg))

    w = Worker(worker_id=wid, send=send, capabilities=set(caps), models=[], cert_fingerprint="ab" * 32)
    hub.register(w)
    return w, sent


def test_job_is_answered_by_worker():
    async def go():
        hub = Hub()
        make_worker(hub, reply=lambda m: {"type": "result", "id": m["id"], "ok": True, "data": {"x": 1}})
        data, wid = await hub.call("chat", {"q": 1}, timeout=2)
        assert data == {"x": 1} and wid == "w1"
    asyncio.run(go())


def test_no_worker_raises_immediately():
    async def go():
        with pytest.raises(WorkerUnavailable):
            await Hub().call("chat", {}, timeout=2)
    asyncio.run(go())


def test_capability_is_respected():
    async def go():
        hub = Hub()
        make_worker(hub, caps=("embed",))
        with pytest.raises(WorkerUnavailable):
            await hub.call("chat", {}, timeout=1)
    asyncio.run(go())


def test_timeout_fails_fast():
    async def go():
        hub = Hub()
        make_worker(hub)  # never replies
        with pytest.raises(WorkerUnavailable):
            await hub.call("chat", {}, timeout=0.2)
    asyncio.run(go())


def test_disconnect_fails_in_flight_jobs():
    async def go():
        hub = Hub()
        w, _ = make_worker(hub)
        task = asyncio.create_task(hub.call("chat", {}, timeout=5))
        await asyncio.sleep(0.05)
        hub.unregister("w1", w)
        with pytest.raises(WorkerUnavailable):
            await task
        assert hub.status() == []
    asyncio.run(go())


def test_worker_error_is_reported_not_hidden():
    async def go():
        hub = Hub()
        make_worker(hub, reply=lambda m: {"type": "result", "id": m["id"], "ok": False, "error": "OOM"})
        with pytest.raises(WorkerUnavailable, match="OOM"):
            await hub.call("chat", {}, timeout=2)
    asyncio.run(go())


def test_least_busy_worker_is_chosen():
    hub = Hub()
    a, _ = make_worker(hub, "a")
    b, _ = make_worker(hub, "b")
    a.pending["x"] = asyncio.Future(loop=asyncio.new_event_loop())
    assert hub.pick("chat").worker_id == "b"
