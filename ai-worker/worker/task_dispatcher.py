"""Sends each task to the correct model handler."""
from __future__ import annotations

from worker import stt
from worker.embeddings import ollama_embed
from worker.llm import ollama_chat

HANDLERS = {"chat": ollama_chat.run, "embed": ollama_embed.run, "stt": stt.run}


async def dispatch(kind: str, body: dict, ollama_url: str) -> dict:
    handler = HANDLERS.get(kind)
    if handler is None:
        raise ValueError(f"unknown task kind: {kind}")
    return await handler(ollama_url, body)
