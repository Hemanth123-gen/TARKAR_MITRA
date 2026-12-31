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
import re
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
from app.voice import audio_cache, policy_questions, readback, stt, tts
from app.voice.dialogue_manager import AGAIN, AI_CHECK, NOT_A_NAME, POLICY, Dialogue, has_since
from app.voice.gateway import TurnDetector

log = logging.getLogger(__name__)
LANGS = ("mr", "hi", "en")
MAX_FRAME_BYTES = 64 * 1024
MAX_SESSION_SECONDS = 420  # 7 min: room for a few "please say it again" repeats
MAX_TURNS = 20  # all turns, repeats included (abuse guard)
MIN_TURN_SECONDS = 0.5    # shorter sounds are clicks, coughs or noise, not an answer
ECHO_TAIL_S = 0.4         # after the officer stops, the room echo dies away
ALMOST_READY_S = 4.0  # "please wait" lasts ~4 s; still writing after that -> "almost ready"
AI_CHECK_WAIT_S = 2.0  # after the name: AI not done within 2 s -> say "please wait" instead of silence


def origin_allowed(origin: str | None) -> bool:
    """Browsers always send Origin: only our own site may use the voice line (stops other sites using it)."""
    if not origin:
        return True  # non-browser clients (tests, monitoring); still rate-limited
    host = urlparse(origin).hostname or ""
    allowed = {urlparse(get_settings().public_base_url).hostname or "", "localhost", "127.0.0.1"}
    return host in allowed


def _same_place(ai_place: str, village: str) -> bool:
    """The AI's place adds nothing new: it repeats the village, or is only a word like 'गाव' / 'village'."""
    a, v = ai_place.lower(), village.lower()
    words = set(re.findall(r"[\w\u0900-\u097F]+", a))
    return a in v or v in a or not (words - NOT_A_NAME)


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
        self.draft_task: asyncio.Task | None = None  # the AI draft, written WHILE the place/name questions run
        self.first_draft: dict | None = None         # what the AI said the first time (missing / unclear)
        self.said_wait = False                        # "please wait" already played
        # Echo guard: while the officer's voice plays in the browser, the microphone also hears it. Sound in that
        # time counts only if the browser saw the citizen really talk over it ("barge_in": clearly louder than
        # the echo for 0.3 s). Measured 29 Dec: echo + room noise became turns like "Thank you" and cut the
        # officer off mid-sentence.
        self.playing = False
        self.barged = False
        self.quiet_until = 0.0                       # a short echo tail after the officer stops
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

    def set_playing(self, on: bool) -> None:
        self.playing = on
        if on:
            self.barged = False
        else:
            self.quiet_until = time.monotonic() + ECHO_TAIL_S
            if not self.barged:
                self.detector.reset()  # whatever it was hearing was the officer's voice

    def accept(self, turn) -> bool:
        """A finished turn is the citizen's: not while the officer was talking (unless they barged in)."""
        if self.barged:
            self.barged = False
            return True
        return not self.playing and time.monotonic() >= self.quiet_until

    async def send(self, msg: dict) -> None:
        async with self._send_lock:
            await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    async def say(self, key: str) -> None:
        await self.send({"type": "say", "key": key, "text": audio_cache.text_for(self.lang, key),
                         "audio_url": audio_cache.url_for(self.lang, key), "audio_b64": None})

    async def say_policy(self, key: str) -> None:
        """Extension 01: a question of the active district rules. Not pre-recorded (the rules change while the
        system runs), so Piper speaks it; without a voice the text is shown and the citizen answers anyway."""
        spec = self.dialogue._spec(key[len(POLICY):]) or {}
        text = policy_questions.spoken(spec.get("field_id", ""), spec.get("prompt", ""), self.lang)
        wav = await asyncio.to_thread(tts.synthesize, text, self.lang) if tts.available(self.lang) else None
        await self.send({"type": "say", "key": key, "text": text, "audio_url": None,
                         "audio_b64": base64.b64encode(wav).decode() if wav else None})

    async def load_policy(self, draft: dict | None) -> None:
        """Extension 01: which questions the ACTIVE rules ask for the drafted problem in this taluka (once)."""
        if self.dialogue.policy is not None or not draft:
            return
        from app import policy_updates
        from app.policy_updates import snapshot as ps

        cat = draft.get("category_id")
        if not cat or cat in readback.SENSITIVE or draft.get("needs_category_choice"):
            self.dialogue.policy = []  # private problems / unsure category: questions only on the letter
            return
        try:
            async with get_sessionmaker()() as db:
                snap = await policy_updates.active(db)
            eff = ps.effective(snap, cat, self.dialogue.spoken_details()["taluka"] or draft.get("taluka"))
            self.dialogue.policy = [{"field_id": f, **snap.fields[f]} for f in eff.required_fields
                                    if f in snap.fields] if eff else []
        except Exception:  # noqa: BLE001 - the letter still shows the questions
            log.exception("could not load the district questions")
            self.dialogue.policy = []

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
            if self.dialogue.ai_ready:
                self.start_draft()  # the problem is clear: the AI writes the draft while we ask taluka/village/name
            if key == AI_CHECK:
                key = await self.ai_check()
            if key.startswith(AGAIN):  # unclear answer: "sorry, please say it again", then the same question
                await self.say("not_heard")
                key = key[len(AGAIN):]
            if key.startswith(POLICY):
                await self.say_policy(key)
            elif not (key == "please_wait" and self.said_wait):
                await self.say(key)
            if key != "please_wait":
                self.said_wait = False  # a follow-up question came after "please wait": say it again at the end
            await self.send({"type": "latency", "turn": self.turn_no, "end_reason": turn.reason,
                             "end_of_speech_to_first_audio_ms": first_audio_ms,
                             "end_of_speech_to_question_ms": round((time.perf_counter() - turn.last_speech_at) * 1000),
                             "silence_wait_ms": turn.silence_ms, "stt_ms": result.get("ms"),
                             "stt_worker": result.get("worker"), "early_stt": early})
            if key == "please_wait":
                await self.make_draft()
        finally:
            self.busy = False

    def start_draft(self, again: bool = False) -> None:
        """Begin writing the draft from the complaint words (taluka/village/name answers are not needed by the AI).
        again=True: the citizen added detail about the problem after the AI found it unclear: write it once more."""
        if self.draft_task is None or again:
            self.draft_task = asyncio.create_task(self._write_draft(self.dialogue.complaint))
            self.tasks.add(self.draft_task)  # cancelled if the citizen hangs up
            self.draft_task.add_done_callback(self.tasks.discard)

    async def _write_draft(self, text: str) -> dict:
        from app.api.v1.grievances import draft_out  # same draft as a typed complaint
        from app.services import confirmation_service as confirmation

        view = await confirmation.start_draft(text, self.lang, "VOICE")
        async with get_sessionmaker()() as db:
            out = await draft_out(db, view)
            async with UnitOfWork(db):
                await db.execute(update(VoiceRecording).where(VoiceRecording.session_id == self.id)
                                 .values(draft_id=view.draft_id))
        return out.model_dump(mode="json")

    async def ai_check(self) -> str:
        """The code questions are done: ask the AI draft what is still unclear or missing (dialogue.after_ai).
        Usually it is already written (it ran during the taluka/village/name turns); if not, "please wait" plays."""
        if self.dialogue.redo_ai and self.first_draft is not None:
            self.dialogue.redo_ai = False
            self.start_draft(again=True)  # the new detail goes into the final draft; questions use the first answer
            await self.load_policy(self.first_draft)
            return self.dialogue.after_ai(self.first_draft)
        self.start_draft()
        try:
            try:
                self.first_draft = await asyncio.wait_for(asyncio.shield(self.draft_task), AI_CHECK_WAIT_S)
            except TimeoutError:
                await self.say("please_wait")
                self.said_wait = True
                self.first_draft = await self.draft_task
        except Exception:  # noqa: BLE001 - no AI answer: finish; make_draft writes it once more
            log.exception("draft for the AI check failed")
            return self.dialogue.after_ai(None)
        await self.load_policy(self.first_draft)
        return self.dialogue.after_ai(self.first_draft)

    async def make_draft(self) -> None:
        """Called after "please wait": use the draft started during the name question (or start it now).
        If it is still being written ALMOST_READY_S later, say "almost ready" so the line never goes quiet."""
        self.start_draft()
        task = self.draft_task
        try:
            try:
                draft = await asyncio.wait_for(asyncio.shield(task), ALMOST_READY_S)
            except TimeoutError:
                await self.say("almost_ready")
                draft = await task
        except Exception:  # noqa: BLE001 - the early draft failed: write it once more, now
            log.exception("early draft failed; retrying")
            draft = await self._write_draft(self.dialogue.complaint)
        draft = await self._add_spoken_details(draft)
        if self.dialogue.answers:  # Extension 01: spoken answers to the district questions, shown on the letter
            draft["answers"] = dict(self.dialogue.answers)
        await self.send({"type": "draft", "draft": draft, "citizen_name": self.dialogue.name,
                         "readback": await readback.build(draft, self.lang)})

    async def _add_spoken_details(self, draft: dict) -> dict:
        """Put the taluka / village / since-when answers into the draft (shown to the citizen) and into the
        stored draft (the ticket gets them, and the full spoken text, when the citizen confirms)."""
        from app.services import confirmation_service as confirmation

        spoken = self.dialogue.spoken_details()
        details: dict[str, str] = {}
        if spoken["taluka"]:  # matched by code to the Nanded list: more reliable than the model's guess
            details["taluka"] = spoken["taluka"]
        village, ai_place = spoken["locality"], (draft.get("locality") or "").strip()
        if village:  # the citizen named it: it comes first; the AI's extra detail ("near the school") is kept after it
            taluka = (details.get("taluka") or draft.get("taluka") or "").lower()
            extra = ai_place and not _same_place(ai_place, village) and ai_place.strip(" .,").lower() != taluka
            details["locality"] = (f"{village}, {ai_place}" if extra else village)[:120]
        if spoken["problem_since"] and not draft.get("problem_since"):
            details["problem_since"] = spoken["problem_since"]
        draft.update(details)
        gone = set()
        if draft.get("taluka") and draft.get("locality"):
            gone.add("place")
        if draft.get("problem_since") or has_since(self.dialogue.text):
            gone.add("since_when")
        draft["missing"] = [m for m in draft.get("missing", []) if m not in gone]
        try:
            await confirmation.add_spoken_details(draft["draft_id"], self.dialogue.text, details)
        except Exception:  # noqa: BLE001 - the citizen still sees and can correct everything on the letter
            log.exception("could not add the spoken details to the stored draft")
        return draft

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
                if turn is not None and not s.accept(turn):
                    turn = None  # the officer's own voice (echo) or a tiny noise: not a citizen turn
                if turn is not None:
                    s.attach_early(turn)
                s.sync_early()
                if (s.detector.speaking != was or events) and not s.playing:
                    await s.send({"type": "vad", "speaking": s.detector.speaking})
            elif msg.get("text"):
                body = json.loads(msg["text"]) or {}
                kind = body.get("type")
                if kind == "stop":
                    break
                if kind == "playing":
                    s.set_playing(bool(body.get("on")))
                    continue
                if kind == "barge_in":  # the citizen really talked over the officer: this speech counts
                    s.playing, s.barged = False, True
                    continue
                if kind == "end":
                    turn = s.detector.force_end()
                    if turn is not None:
                        s.attach_early(turn)
                    s.sync_early()
            if turn is not None and turn.seconds >= MIN_TURN_SECONDS and not s.dialogue.finished:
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
