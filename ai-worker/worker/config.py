"""Worker settings, read from ai-worker/.env (never committed) or real environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env_file() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


@dataclass(frozen=True)
class Config:
    server_url: str          # wss://<site>:8443/api/v1/worker/connect
    token: str               # WORKER_TOKEN (same value as on the server)
    client_cert: Path        # this laptop's client certificate (signed by our private CA)
    client_key: Path
    server_ca: Path | None   # only for local testing against Caddy's own CA; empty on the real server
    worker_id: str
    ollama_url: str
    models: tuple[str, ...]  # models to keep warm (primary LLM + bge-m3)
    stt: bool = True         # serve speech-to-text (IndicConformer + faster-whisper); WORKER_STT=0 to switch off
    role: str = "gpu"        # "gpu" = laptop (preferred) | "cpu-backup" = the server's CPU worker


def _path(value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def load() -> Config:
    _load_env_file()
    certs = ROOT / "certs"
    ca = os.environ.get("WORKER_SERVER_CA", "").strip()
    return Config(
        server_url=os.environ["WORKER_SERVER_URL"],
        token=os.environ["WORKER_TOKEN"],
        client_cert=_path(os.environ.get("WORKER_CLIENT_CERT", certs / "worker.crt")),
        client_key=_path(os.environ.get("WORKER_CLIENT_KEY", certs / "worker.key")),
        server_ca=_path(ca) if ca else None,
        worker_id=os.environ.get("WORKER_ID", "laptop-rtx4050"),
        ollama_url=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
        models=tuple(m.strip() for m in os.environ.get(
            "WORKER_MODELS", "qwen3:4b-instruct-2507-q4_K_M,bge-m3").split(",") if m.strip()),
        stt=os.environ.get("WORKER_STT", "1") != "0",
        role=os.environ.get("WORKER_ROLE", "gpu"),
    )
