"""Sends AI jobs to the best available model. Order (plan section 4, "inference gateway"):

    1. laptop GPU worker (connected out to us over mTLS + token; see services/worker_hub.py)
    2. primary Ollama URL (laptop development only; empty on the server)
    3. CPU backup Ollama on the server (smaller model)
    4. nothing answered -> InferenceUnavailable -> the caller falls back safely (keyword prior / human review)

Talks Ollama's API:  /api/chat (strict JSON via a JSON schema, thinking off)  and  /api/embed.
"""
from __future__ import annotations

import json
import logging
import time
from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.services.worker_hub import WorkerUnavailable, hub

log = logging.getLogger(__name__)

# Failure tests (Trust & Scale Centre button 5) switch paths off for ONE request only; real traffic is unaffected.
simulate_gpu_off: ContextVar[bool] = ContextVar("simulate_gpu_off", default=False)
# B7: when the CPU backup last gave a REAL answer (not just "reachable"). In memory: resets on restart.
backup_last_answer: dict = {"at": None, "ms": None}
simulate_all_off: ContextVar[bool] = ContextVar("simulate_all_off", default=False)


class InferenceUnavailable(Exception):
    """No model could answer. Callers must fall back safely (keyword search / human review)."""


@dataclass
class LlmAnswer:
    data: dict
    model: str
    endpoint: str  # "gpu-worker:<id>" | "primary" | "backup"
    ms: int


def _chat_body(model: str, system: str, user: str, schema: dict) -> dict:
    return {"model": model, "stream": False, "think": False, "format": schema, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}


def _http_targets(primary_model: str) -> list[tuple[str, str, str]]:
    s = get_settings()
    out = []
    if s.llm_primary_url:
        out.append(("primary", s.llm_primary_url, primary_model))
    if s.llm_backup_url:
        out.append(("backup", s.llm_backup_url, s.llm_backup_model))
    return out


def _parse_chat(payload: dict) -> dict:
    data = json.loads(payload["message"]["content"])
    if not isinstance(data, dict):
        raise ValueError("model did not return a JSON object")
    return data


async def generate_json(system: str, user: str, schema: dict) -> LlmAnswer:
    """Ask the LLM for JSON matching `schema`. Tries the GPU worker, then primary, then backup."""
    s = get_settings()
    errors = []
    if simulate_all_off.get():
        raise InferenceUnavailable("simulated: every model offline")
    started = time.perf_counter()
    try:
        if simulate_gpu_off.get():
            raise WorkerUnavailable("simulated: laptop GPU worker off")
        payload, wid = await hub.call("chat", _chat_body(s.llm_primary_model, system, user, schema),
                                      timeout=s.llm_timeout_seconds)
        return LlmAnswer(_parse_chat(payload), s.llm_primary_model, f"gpu-worker:{wid}",
                         int((time.perf_counter() - started) * 1000))
    except (WorkerUnavailable, ValueError, KeyError, TypeError) as exc:
        errors.append(f"gpu-worker: {type(exc).__name__}")
    for name, url, model in _http_targets(s.llm_primary_model):
        started = time.perf_counter()
        limit = s.llm_backup_timeout_seconds if name == "backup" else s.llm_timeout_seconds
        try:
            async with httpx.AsyncClient(base_url=url, timeout=limit) as client:
                r = await client.post("/api/chat", json=_chat_body(model, system, user, schema))
            r.raise_for_status()
            answer = LlmAnswer(_parse_chat(r.json()), model, name, int((time.perf_counter() - started) * 1000))
            if name == "backup":
                backup_last_answer.update(at=time.time(), ms=answer.ms)
            return answer
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{name}/{model}: {type(exc).__name__}")
            log.warning("LLM %s/%s failed: %s", name, model, type(exc).__name__)
    raise InferenceUnavailable("; ".join(errors))


async def describe_images(system: str, user: str, images_b64: list[str], schema: dict) -> LlmAnswer:
    """Extension 04: ask the small vision model about photos (JSON answer). GPU worker, then primary Ollama.
    The CPU backup has no vision model, so it is never asked; no answer -> InferenceUnavailable."""
    s = get_settings()
    if simulate_all_off.get():
        raise InferenceUnavailable("simulated: every model offline")
    # keep_alive 0: unload at once, so the 6 GB laptop GPU stays free for the complaint model
    body = {"model": s.vision_model, "stream": False, "format": schema, "keep_alive": 0,
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user, "images": images_b64}]}
    errors = []
    started = time.perf_counter()
    try:
        if simulate_gpu_off.get():
            raise WorkerUnavailable("simulated: laptop GPU worker off")
        payload, wid = await hub.call("chat", body, timeout=s.vision_timeout_seconds)
        return LlmAnswer(_parse_chat(payload), s.vision_model, f"gpu-worker:{wid}",
                         int((time.perf_counter() - started) * 1000))
    except (WorkerUnavailable, ValueError, KeyError, TypeError) as exc:
        errors.append(f"gpu-worker: {type(exc).__name__}")
    if s.llm_primary_url:
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(base_url=s.llm_primary_url, timeout=s.vision_timeout_seconds) as client:
                r = await client.post("/api/chat", json=body)
            r.raise_for_status()
            return LlmAnswer(_parse_chat(r.json()), s.vision_model, "primary",
                             int((time.perf_counter() - started) * 1000))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"primary: {type(exc).__name__}")
    raise InferenceUnavailable("; ".join(errors))


def _check_vectors(vectors: list, n: int) -> list[list[float]]:
    if len(vectors) != n or any(len(v) != 1024 for v in vectors):
        raise ValueError("unexpected embedding shape")
    return vectors


async def embed(texts: list[str]) -> tuple[list[list[float]], str]:
    """bge-m3 embeddings (1024 numbers each). GPU worker, then primary, then backup (same model everywhere,
    so vectors from any of them can be compared)."""
    s = get_settings()
    errors = []
    body = {"model": s.embed_model, "input": texts, "keep_alive": "30m"}
    if simulate_all_off.get():
        raise InferenceUnavailable("simulated: every model offline")
    try:
        if simulate_gpu_off.get():
            raise WorkerUnavailable("simulated: laptop GPU worker off")
        payload, wid = await hub.call("embed", body, timeout=s.embed_timeout_seconds)
        return _check_vectors(payload["embeddings"], len(texts)), f"gpu-worker:{wid}"
    except (WorkerUnavailable, ValueError, KeyError, TypeError) as exc:
        errors.append(f"gpu-worker: {type(exc).__name__}")
    seen = set()
    for name, url, _ in _http_targets(s.llm_primary_model):
        if url in seen:
            continue
        seen.add(url)
        try:
            async with httpx.AsyncClient(base_url=url, timeout=s.embed_timeout_seconds) as client:
                r = await client.post("/api/embed", json=body)
            r.raise_for_status()
            return _check_vectors(r.json()["embeddings"], len(texts)), name
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{name}: {type(exc).__name__}")
    raise InferenceUnavailable("; ".join(errors))


_backup_cache: dict = {"at": 0.0, "value": None}


async def backup_status() -> dict:
    """Is the CPU backup reachable, and does it have its models? Cached for 5 s (health checks are frequent)."""
    s = get_settings()
    if time.time() - _backup_cache["at"] < 5 and _backup_cache["value"] is not None:
        return _backup_cache["value"]
    value: dict = {"configured": bool(s.llm_backup_url), "online": False, "ready": False, "models": []}
    if s.llm_backup_url:
        try:
            async with httpx.AsyncClient(base_url=s.llm_backup_url, timeout=2.0) as client:
                r = await client.get("/api/tags")
            r.raise_for_status()
            names = [m["name"] for m in r.json().get("models", [])]
            value.update(online=True, models=names,
                         ready=any(n.startswith(s.llm_backup_model) for n in names)
                         and any(n.startswith(s.embed_model) for n in names))
        except (httpx.HTTPError, ValueError, KeyError):
            pass
    _backup_cache.update(at=time.time(), value=value)
    return value


async def warm_backup() -> bool:
    """Keep the CPU backup models loaded so the first request after the laptop disconnects is fast
    (a cold CPU load takes ~30 s, longer than the LLM timeout). Cheap when already loaded."""
    s = get_settings()
    if not s.llm_backup_url:
        return False
    try:
        async with httpx.AsyncClient(base_url=s.llm_backup_url, timeout=120) as client:
            await client.post("/api/generate", json={"model": s.llm_backup_model, "prompt": "", "keep_alive": "24h"})
            await client.post("/api/embed", json={"model": s.embed_model, "input": ["warm"], "keep_alive": "24h"})
        return True
    except httpx.HTTPError:
        return False
