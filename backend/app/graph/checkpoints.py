"""Saves workflow progress in Postgres so a paused flow (waiting for the citizen) resumes later.

Setup (once, by the migrate job):  python -m app.graph.checkpoints --setup
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from contextlib import AsyncExitStack

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.config import get_settings

_stack: AsyncExitStack | None = None
_saver: AsyncPostgresSaver | None = None


def _conn_string() -> str:
    # The checkpointer uses psycopg 3, not asyncpg.
    return get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")


async def open_saver() -> AsyncPostgresSaver:
    global _stack, _saver
    if _saver is None:
        _stack = AsyncExitStack()
        _saver = await _stack.enter_async_context(AsyncPostgresSaver.from_conn_string(_conn_string()))
    return _saver


async def close_saver() -> None:
    global _stack, _saver
    if _stack is not None:
        await _stack.aclose()
    _stack, _saver = None, None


async def _setup() -> int:
    async with AsyncPostgresSaver.from_conn_string(_conn_string()) as saver:
        await saver.setup()
    print("LangGraph checkpoint tables ready")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup", action="store_true", required=True)
    parser.parse_args()
    sys.exit(asyncio.run(_setup()))
