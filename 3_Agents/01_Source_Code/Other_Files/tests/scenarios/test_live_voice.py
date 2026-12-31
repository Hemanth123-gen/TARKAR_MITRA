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
    assert says[:2] == ["greet", "ack"] and says[2] in ("ask_taluka", "ask_village", "ask_problem", "ask_name")


ANSWER = {"ask_name": "name", "ask_taluka": "taluka", "ask_village": "village", "ask_since": "since"}


async def _talk_turns(lang: str, first: Path, timeout: float = 120) -> list[dict]:
    """A whole call: the complaint clip, then the caller answers WHICHEVER question the officer asks (taluka,
    village, name, since when) with a recorded answer, until "please wait" and the draft arrive."""
    msgs: list[dict] = []
    async with websockets.connect(f"{WS}?lang={lang}", ssl=_ctx(), max_size=8 << 20) as ws:
        async def reader():
            async for m in ws:
                msgs.append(json.loads(m))
        task = asyncio.create_task(reader())
        wav: Path | None = first
        for n in range(1, 8):
            if wav is None:
                break
            with wave.open(str(wav)) as w:
                pcm = w.readframes(w.getnframes()) + bytes(16000 * 2 * 2)
            t0 = time.perf_counter()
            for i in range(0, len(pcm), 640):
                await ws.send(pcm[i:i + 640])
                await asyncio.sleep(max(0, t0 + (i // 640 + 1) * 0.02 - time.perf_counter()))
            end = time.perf_counter() + 30
            while time.perf_counter() < end and sum(m.get("type") == "latency" for m in msgs) < n:
                await asyncio.sleep(0.1)
            await asyncio.sleep(1.5)  # the reply (and an AI question after the name) is said
            says = [m["key"] for m in msgs if m.get("type") == "say"]
            last = says[-1].removeprefix("again:") if says else ""
            wav = CLIPS / f"{ANSWER[last]}_{lang}.wav" if last in ANSWER else None
        end = time.perf_counter() + timeout
        while time.perf_counter() < end and not any(m.get("type") in ("draft", "error") for m in msgs):
            await asyncio.sleep(0.2)
        await ws.send(json.dumps({"type": "stop"}))
        task.cancel()
    return msgs


@pytest.mark.parametrize("lang,clip,dept", [("mr", "tts_mr01", "पाणीपुरवठा विभाग"),
                                            ("hi", "tts_hi05", "स्वच्छता विभाग"),
                                            ("en", "tts_en01", "Water Supply Department")])
def test_spoken_complaint_then_name_gives_a_draft_that_is_read_back(lang, clip, dept):
    """Complaint -> taluka / village (if not said) -> name -> since when (if missing) -> "please wait" ->
    draft + spoken read-back + name."""
    if not (CLIPS / f"{clip}.wav").exists() or not all((CLIPS / f"{k}_{lang}.wav").exists() for k in ANSWER.values()):
        pytest.skip("voice test clips not built (scripts/voice_testset/make_name_clips.py)")
    msgs = asyncio.run(_talk_turns(lang, CLIPS / f"{clip}.wav"))
    if any(m.get("type") == "mode" and m.get("value") == "text-only" for m in msgs):
        pytest.skip("no speech-to-text worker connected (CI): text-only fallback worked")
    says = [m["key"] for m in msgs if m.get("type") == "say"]
    assert "ask_name" in says and says[-1] == "please_wait", says
    order = [k for k in says if k in ("ask_taluka", "ask_village", "ask_name")]
    assert order == sorted(order, key=["ask_taluka", "ask_village", "ask_name"].index), says  # the fixed order
    draft = next(m for m in msgs if m.get("type") == "draft")
    name = draft["citizen_name"] or ""
    assert "सुनील" in name or "Sunil" in name, name
    rb = draft["readback"]
    assert dept in rb["text"], rb["text"]
    assert rb["audio_b64"] or rb["fallback_url"]
    transcripts = " ".join(m["text"] for m in msgs if m.get("type") == "transcript")
    assert draft["draft"]["summary"] and "Sunil" not in draft["draft"]["summary"]   # the name is not in the draft
    assert transcripts  # both turns were heard


async def _stream(ws, pcm: bytes) -> None:
    t0 = time.perf_counter()
    for i in range(0, len(pcm), 640):  # real time, 20 ms frames
        await ws.send(pcm[i:i + 640])
        await asyncio.sleep(max(0, t0 + (i // 640 + 1) * 0.02 - time.perf_counter()))


def _room_noise(seconds: float = 2.5) -> bytes:
    """Fan hum + hiss at the loudness measured in the 29 Dec room (rms ~0.06): no words."""
    import numpy as np
    t = np.arange(int(16000 * seconds)) / 16000
    rng = np.random.default_rng(7)
    a = 0.05 * rng.standard_normal(len(t)) + 0.03 * np.sin(2 * np.pi * 150 * t)
    return (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes() + bytes(16000 * 2 * 2)


def test_room_noise_and_echo_are_never_saved_as_an_answer():
    """29 Dec: noise and the officer's own voice became village "You want it" and since "Thank you"."""
    clip = CLIPS / "tts_en05.wav"   # "The drain is blocked ... in Bhokar" -> the officer asks for the village
    if not clip.exists():
        pytest.skip("voice test clips not built")

    async def run() -> list[dict]:
        msgs: list[dict] = []
        async with websockets.connect(f"{WS}?lang=en", ssl=_ctx(), max_size=8 << 20) as ws:
            async def reader():
                async for m in ws:
                    msgs.append(json.loads(m))
            task = asyncio.create_task(reader())
            with wave.open(str(clip)) as w:
                await _stream(ws, w.readframes(w.getnframes()) + bytes(16000 * 2 * 2))
            end = time.perf_counter() + 30
            while time.perf_counter() < end and not any(m.get("key") == "ask_village" for m in msgs):
                await asyncio.sleep(0.1)
            await ws.send(json.dumps({"type": "playing", "on": True}))   # the officer's question is playing:
            await _stream(ws, _room_noise(1.5))                             # its echo must be ignored
            await ws.send(json.dumps({"type": "playing", "on": False}))
            await asyncio.sleep(0.6)
            await _stream(ws, _room_noise())                                # then only room noise as the "answer"
            await asyncio.sleep(6)
            await ws.send(json.dumps({"type": "stop"}))
            task.cancel()
        return msgs

    msgs = asyncio.run(run())
    if any(m.get("type") == "mode" and m.get("value") == "text-only" for m in msgs):
        pytest.skip("no speech-to-text worker connected (CI)")
    says = [m["key"] for m in msgs if m.get("type") == "say"]
    assert "ask_village" in says, says
    after = says[says.index("ask_village") + 1:]
    assert "ask_name" not in after, says              # noise did not count as the village answer
    texts = [m["text"] for m in msgs if m.get("type") == "transcript" and m.get("final")]
    assert not any(t.strip() for t in texts[1:]), texts  # nothing was "heard" from noise or echo
