"""Live voice: real-time streaming over the voice WebSocket in Marathi, Hindi and English.

Needs a speech-to-text worker on the worker hub (laptop GPU worker or the server CPU worker); otherwise the
transcription tests skip (CI has no models) and only the text-only fallback is checked.
Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_voice.py -q
"""
import asyncio
import json
import ssl
import time
import wave
from pathlib import Path

import pytest
import websockets

from tests.scenarios.test_live_core import client

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")

WS = "wss://localhost/api/v1/voice/session"
CLIPS = Path(__file__).resolve().parents[1] / "voice" / "clips"
FIXTURE = Path(__file__).resolve().parents[1] / "unit" / "fixtures_voice_en01.wav"


def _ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    return ctx


async def _talk(lang: str, wav: Path, wait_for: str = "latency", timeout: float = 60) -> list[dict]:
    with wave.open(str(wav)) as w:
        pcm = w.readframes(w.getnframes()) + bytes(16000 * 2 * 2)
    msgs: list[dict] = []
    async with websockets.connect(f"{WS}?lang={lang}", ssl=_ctx(), max_size=8 << 20) as ws:
        async def reader():
            async for m in ws:
                msgs.append(json.loads(m))
        task = asyncio.create_task(reader())
        t0 = time.perf_counter()
        for i in range(0, len(pcm), 640):  # real time, 20 ms frames
            await ws.send(pcm[i:i + 640])
            await asyncio.sleep(max(0, t0 + (i // 640 + 1) * 0.02 - time.perf_counter()))
        end = time.perf_counter() + timeout
        while time.perf_counter() < end and not any(m.get("type") in (wait_for, "error") for m in msgs):
            if any(m.get("type") == "mode" and m.get("value") == "text-only" for m in msgs[2:]):
                break
            await asyncio.sleep(0.1)
        await ws.send(json.dumps({"type": "stop"}))
        task.cancel()
    return msgs


def test_greeting_and_prompt_audio_are_instant():
    msgs = asyncio.run(_talk("mr", FIXTURE, wait_for="say", timeout=5))
    assert msgs[0]["type"] == "ready"
    greet = next(m for m in msgs if m.get("type") == "say")
    assert greet["key"] == "greet" and greet["audio_url"].endswith("/mr/greet.wav")
    r = client.get(greet["audio_url"].removeprefix("/api/v1"))
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"


def test_other_websites_cannot_use_the_voice_line():
    async def go():
        async with websockets.connect(f"{WS}?lang=mr", ssl=_ctx(),
                                      additional_headers={"Origin": "https://evil.example"}):
            pass
    with pytest.raises(websockets.exceptions.InvalidStatus):
        asyncio.run(go())


@pytest.mark.parametrize("lang,clip", [("mr", "tts_mr02"), ("hi", "tts_hi03"), ("en", "tts_en02")])
def test_spoken_complaint_is_transcribed_and_answered_fast(lang, clip):
    if not (CLIPS / f"{clip}.wav").exists():
        pytest.skip("voice test clips not built (scripts/voice_testset/build_testset.py)")
    msgs = asyncio.run(_talk(lang, CLIPS / f"{clip}.wav"))
    if any(m.get("type") == "mode" and m.get("value") == "text-only" for m in msgs):
        pytest.skip("no speech-to-text worker connected (CI): text-only fallback worked")
    tr = next(m for m in msgs if m.get("type") == "transcript")
    lat = next(m for m in msgs if m.get("type") == "latency")
    assert len(tr["text"].split()) >= 3, tr
    assert lat["end_of_speech_to_first_audio_ms"] <= 1000      # plan: first sound of the reply within 1 s
    says = [m["key"] for m in msgs if m.get("type") == "say"]
    assert says[:2] == ["greet", "ack"] and says[2] in ("ask_place", "ask_since", "ask_problem", "check_screen")
