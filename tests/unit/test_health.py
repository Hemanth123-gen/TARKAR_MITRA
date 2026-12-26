"""Health endpoints: live always OK; ready reports DB/OPA honestly and returns 503 when down."""
from fastapi.testclient import TestClient

from app.api.v1 import health
from app.main import app

client = TestClient(app)


def test_live_is_ok():
    r = client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_ok_when_db_and_opa_up(monkeypatch):
    async def db_ok():
        return {"ok": True, "pgvector": "0.8.0"}

    async def opa_ok():
        return {"ok": True}

    monkeypatch.setattr(health, "check_database", db_ok)
    monkeypatch.setattr(health, "check_opa", opa_ok)
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready_503_when_opa_down(monkeypatch):
    async def db_ok():
        return {"ok": True, "pgvector": "0.8.0"}

    async def opa_down():
        return {"ok": False, "error": "ConnectError"}

    monkeypatch.setattr(health, "check_database", db_ok)
    monkeypatch.setattr(health, "check_opa", opa_down)
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 503
    assert r.json()["status"] == "degraded"
