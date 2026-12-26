"""Voice input: the conversation WebSocket and the pre-recorded prompt audio."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, WebSocket
from fastapi.responses import FileResponse

from app.voice import audio_cache
from app.voice import websocket as voice_ws

router = APIRouter(prefix="/voice", tags=["voice"])


@router.websocket("/session")
async def session(ws: WebSocket, lang: str = "mr"):
    await voice_ws.serve(ws, lang)


@router.get("/audio/{lang}/{key}.wav")
async def prompt_audio(lang: str, key: str):
    """Fixed prompt clips only (no user input reaches the file system: lang/key must be known prompt names)."""
    path = audio_cache.path_for(lang, key)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "public, max-age=86400"})
