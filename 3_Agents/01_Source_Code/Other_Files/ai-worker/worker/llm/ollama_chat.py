"""LLM handler: forwards a strict-JSON chat request to the local Ollama (GPU)."""
from __future__ import annotations

import httpx

ALLOWED_KEYS = {"model", "stream", "think", "format", "keep_alive", "options", "messages"}


async def run(ollama_url: str, body: dict) -> dict:
    request = {k: v for k, v in body.items() if k in ALLOWED_KEYS}  # forward only known fields
    request["stream"] = False
    async with httpx.AsyncClient(base_url=ollama_url, timeout=60) as client:
        r = await client.post("/api/chat", json=request)
    r.raise_for_status()
    data = r.json()
    return {"message": {"content": data["message"]["content"]}, "model": data.get("model")}
