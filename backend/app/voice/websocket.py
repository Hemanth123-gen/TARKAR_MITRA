"""The voice WebSocket: /api/v1/voice/session?lang=mr|hi|en  (protocol shared with frontend voice.service.ts)

client -> server   binary: 16 kHz mono PCM16 LE frames (~20 ms) | {"type":"end"} | {"type":"stop"} | {"type":"barge_in"}
server -> client   {"type":"ready"} {"type":"mode"} {"type":"vad"} {"type":"transcript"} {"type":"say"}
                   {"type":"latency"} {"type":"draft", "draft", "citizen_name", "readback"} {"type":"error"}

Reply path per turn (no LLM): end-of-speech -> instant cached "ack" -> speech-to-text (worker) -> next question
chosen by code (cached audio). Speech-to-text usually starts EARLY, during the end-of-speech wait, on exactly
the audio the turn will have (gateway.py module doc); its result is used only when the audio matches.
After the last question (the citizen's name) we say "please wait", the Intake agent builds the draft exactly
like a typed complaint, and the draft is sent with a spoken read-back (readback.py) and the name; the citizen
checks it, types the mobile number and taps Submit on screen. Every turn's audio is stored encrypted
and deleted after 30 days.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
import uuid
from urllib.parse import urlparse

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import update

from app.config import get_settings
from app.core.unit_of_work import UnitOfWork
from app.database.connection import get_sessionmaker
from app.database.models import VoiceRecording
from app.security import encryption, rate_limit
from app.voice import audio_cache, readback, stt
from app.voice.dialogue_manager import Dialogue
from app.voice.gateway import TurnDetector

log = logging.getLogger(__name__)
LANGS = ("mr", "hi", "en")
MAX_FRAME_BYTES = 64 * 1024
MAX_SESSION_SECONDS = 240
MAX_TURNS = 8


def origin_allowed(origin: str | None) -> bool:
    """Browsers always send Origin: only our own site may use the voice line (stops other sites using it)."""
    if not origin:
        return True  # non-browser clients (tests, monitoring); still rate-limited
    host = urlparse(origin).hostname or ""
    allowed = {urlparse(get_settings().public_base_url).hostname or "", "localhost", "127.0.0.1"}
    return host in allowed


class Session:
    def __init__(self, ws: WebSocket, lang: str) -> None:
        self.ws, self.lang = ws, lang
        self.id = uuid.uuid4().hex
        self.detector = TurnDetector()
        self.dialogue = Dialogue(lang)
        self.turn_no = 0
        self.busy = False
        self.started = time.monotonic()
        self._send_lock = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()
        self.turns: asyncio.Queue = asyncio.Queue()  # turns are answered in order; none is dropped
        self.early: tuple[np.ndarray, asyncio.Task] | None = None  # early speech-to-text for detector.early_audio
        self.consumer = asyncio.create_task(self._consume())

    async def _consume(self) -> None:
        while True:
            turn = await self.turns.get()
            try:
                if not self.dialogue.finished:
                    await self.handle_turn(turn)
            except Exception:  # noqa: BLE001 - one bad turn must not end the conversation
                log.exception("voice turn failed")
                await self.send({"type": "error", "message": "Sorry, please try again or type."})
            finally:
                self.turns.task_done()

    async def send(self, msg: dict) -> None:
        async with self._send_lock:
            await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    async def say(self, key: str) -> None:
        await self.send({"type": "say", "key": key, "text": audio_cache.text_for(self.lang, key),
                         "audio_url": audio_cache.url_for(self.lang, key), "audio_b64": None})

    # ---- early speech-to-text (gateway.py module doc) ----
    def attach_early(self, turn) -> None:
        """Give a finished turn its early speech-to-text task, but only if it ran on exactly this audio."""
        if self.early is not None and np.array_equal(self.early[0], turn.audio):
            turn.early, self.early = self.early[1], None

    def sync_early(self) -> None:
        """Start early speech-to-text when the detector offers final-looking audio; drop it if speech resumed."""
        audio = self.detector.early_audio
        if self.early is not None and self.early[0] is not audio:
            self.early[1].cancel()
            self.early = None
        if audio is not None and self.early is None and not self.dialogue.finished and stt.early_allowed():
            task = asyncio.create_task(stt.transcribe(audio, self.lang))
            task.add_done_callback(lambda t: t.cancelled() or t.exception())  # an unused failure is not an error
            self.early = (audio, task)

    async def transcribe(self, turn) -> tuple[dict, bool]:
        """(result, used_early). Falls back to a normal call if the early one failed."""
        if turn.early is not None:
            try:
                return await turn.early, True
            except Exception as exc:  # noqa: BLE001 - try once more the normal way
                log.warning("early speech-to-text failed (%s); retrying", type(exc).__name__)
        return await stt.transcribe(turn.audio, self.lang), False

    def spawn(self, coro) -> None:
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)

    # ---- one finished turn ----
    async def handle_turn(self, turn) -> None:
        self.busy = True
        try:
            await self.say("ack")  # first sound of our reply: pre-recorded, no model involved
            first_audio_ms = round((time.perf_counter() - turn.last_speech_at) * 1000)
            self.turn_no += 1
            try:
                result, early = await self.transcribe(turn)
            except stt.SttUnavailable:
                await self.send({"type": "mode", "value": "text-only"})
                await self.say("type_instead")
                return
            text = result.get("text", "")
            await self.send({"type": "transcript", "text": text, "final": True, "turn": self.turn_no,
                             "engine": result.get("engine"), "stt_ms": result.get("ms")})
            self.spawn(self.store(turn, text, result.get("engine")))
            key = self.dialogue.next_prompt(text)
            await self.say(key)
            await self.send({"type": "latency", "turn": self.turn_no, "end_reason": turn.reason,
                             "end_of_speech_to_first_audio_ms": first_audio_ms,
                             "end_of_speech_to_question_ms": round((time.perf_counter() - turn.last_speech_at) * 1000),
                             "silence_wait_ms": turn.silence_ms, "stt_ms": result.get("ms"),
                             "stt_worker": result.get("worker"), "early_stt": early})
            if key == "please_wait":
                await self.make_draft()
        finally:
            self.busy = False

    async def make_draft(self) -> None:
        from app.api.v1.grievances import draft_out  # same draft as a typed complaint
        from app.services import confirmation_service as confirmation

        view = await confirmation.start_draft(self.dialogue.text, self.lang, "VOICE")
        async with get_sessionmaker()() as db:
            out = await draft_out(db, view)
            async with UnitOfWork(db):
                await db.execute(update(VoiceRecording).where(VoiceRecording.session_id == self.id)
                                 .values(draft_id=view.draft_id))
        draft = out.model_dump(mode="json")
        await self.send({"type": "draft", "draft": draft, "citizen_name": self.dialogue.name,
                         "readback": await readback.build(draft, self.lang)})

    async def store(self, turn, text: str, engine: str | None) -> None:
        """Encrypted audio + transcript; removed after 30 days by the voice_retention job."""
        try:
            pcm = (turn.audio.clip(-1, 1) * 32767).astype("<i2").tobytes()
            async with get_sessionmaker()() as db, UnitOfWork(db):
                db.add(VoiceRecording(session_id=self.id, turn=self.turn_no, language=self.lang,
                                      seconds=round(turn.seconds, 2),
                                      audio_enc=encryption.encrypt(base64.b64encode(pcm).decode()),
                                      transcript_enc=encryption.encrypt(text) if text else None,
                                      stt_engine=(engine or "")[:80]))
        except Exception:  # noqa: BLE001 - storage problems must not break the conversation
            log.exception("could not store voice turn")


async def serve(ws: WebSocket, lang: str) -> None:
    if lang not in LANGS or not origin_allowed(ws.headers.get("origin")):
        await ws.close(code=4403)
        return
    async with get_sessionmaker()() as db:
        try:
            await rate_limit.enforce(db, f"voice:ip:{rate_limit.client_ip(ws)}",
                                     get_settings().submit_limit_per_ip, 600)
        except Exception:  # noqa: BLE001 - HTTPException(429) cannot be raised on a WebSocket
            await ws.close(code=4429, reason="too many voice sessions, please wait")
            return
    await ws.accept()
    s = Session(ws, lang)
    await s.send({"type": "ready", "session_id": s.id, "lang": lang})
    await s.send({"type": "mode", "value": stt.mode()})
    await s.say("greet")
    try:
        while time.monotonic() - s.started < MAX_SESSION_SECONDS:
            msg = await asyncio.wait_for(ws.receive(), timeout=MAX_SESSION_SECONDS)
            if msg.get("type") == "websocket.disconnect":
                break
            turn = None
            if msg.get("bytes") is not None:
                data = msg["bytes"]
                if len(data) > MAX_FRAME_BYTES or len(data) % 2:
                    await s.send({"type": "error", "message": "bad audio frame"})
                    continue
                was = s.detector.speaking
                events, turn = await asyncio.to_thread(s.detector.feed, data)
                if turn is not None:
                    s.attach_early(turn)
                s.sync_early()
                if s.detector.speaking != was or events:
                    await s.send({"type": "vad", "speaking": s.detector.speaking})
            elif msg.get("text"):
                kind = (json.loads(msg["text"]) or {}).get("type")
                if kind == "stop":
                    break
                if kind == "end":
                    turn = s.detector.force_end()
                    if turn is not None:
                        s.attach_early(turn)
                    s.sync_early()
            if turn is not None and turn.seconds >= 0.3 and not s.dialogue.finished:
                if s.turn_no + s.turns.qsize() >= MAX_TURNS:
                    break
                s.turns.put_nowait(turn)
    except (WebSocketDisconnect, TimeoutError, json.JSONDecodeError):
        pass
    finally:
        try:  # answer turns already spoken, then let the draft / storage finish (bounded)
            await asyncio.wait_for(s.turns.join(), timeout=60)
        except Exception:  # noqa: BLE001, S110
            pass
        s.consumer.cancel()
        if s.early is not None:
            s.early[1].cancel()
        for t in list(s.tasks):
            try:
                await asyncio.wait_for(asyncio.shield(t), timeout=60)
            except Exception:  # noqa: BLE001, S110
                pass
        try:
            await ws.close()
        except Exception:  # noqa: BLE001, S110 - the citizen already hung up
            pass
