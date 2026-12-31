"""Embedding handler: bge-m3 vectors from the local Ollama."""
from __future__ import annotations

import httpx

MAX_TEXTS = 64


async def run(ollama_url: str, body: dict) -> dict:
    texts = body.get("input") or []
    if not isinstance(texts, list) or not 0 < len(texts) <= MAX_TEXTS:
        raise ValueError("input must be a list of 1-64 texts")
    async with httpx.AsyncClient(base_url=ollama_url, timeout=60) as client:
        r = await client.post("/api/embed", json={"model": body.get("model", "bge-m3"), "input": texts,
                                                  "keep_alive": body.get("keep_alive", "30m")})
    r.raise_for_status()
    return {"embeddings": r.json()["embeddings"]}
