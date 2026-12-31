"""Voice evaluation over the 45-clip test set (plan section 5: p50/p95, "not marketing numbers").

Each clip is streamed to the live voice WebSocket in REAL TIME (20 ms PCM16 frames + 2 s of trailing silence),
exactly like a phone. Per clip it records the first transcript, the server's latency event and, for complaint
clips that reach the end of the dialogue, the AI draft's category.

    backend/.venv/Scripts/python tests/voice/run_voice_eval.py [https://localhost] [--limit N]
Writes tests/voice/results/voice_eval.json and prints a summary table.
Accuracy: WER/CER on the 30 real human FLEURS clips; category match on the 15 synthetic complaint clips.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import ssl
import statistics
import time
import unicodedata
import wave
from pathlib import Path

import websockets

HERE = Path(__file__).parent
FRAME_MS = 20


def norm(text: str) -> list[str]:
    t = unicodedata.normalize("NFC", text.lower())
    t = "".join(c if (c.isalnum() or c.isspace() or 0x0900 <= ord(c) <= 0x097F) else " " for c in t)
    t = t.replace("\u0964", " ")  # danda
    return t.split()


def edit_distance(a: list, b: list) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1]


def load_pcm(path: Path) -> bytes:
    with wave.open(str(path)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        audio = w.readframes(w.getnframes())
    return audio + bytes(16000 * 2 * 2)  # + 2 s silence so end-of-speech is detected by the server


async def run_clip(base: str, row: dict, ctx) -> dict:
    ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
    url = f"{ws_base}/api/v1/voice/session?lang={row['language']}"
    pcm = load_pcm(HERE / "clips" / f"{row['id']}.wav")
    out = {"id": row["id"], "language": row["language"], "real": row["source"].startswith("FLEURS"),
           "reference": row["text"], "expected_category": row["expected_category"]}
    async with websockets.connect(url, ssl=ctx, max_size=8 * 1024 * 1024, open_timeout=20) as ws:
        msgs: list[dict] = []

        async def reader():
            async for m in ws:
                if isinstance(m, str):
                    msgs.append(json.loads(m))

        rt = asyncio.create_task(reader())
        step = 16 * FRAME_MS * 2
        t0 = time.perf_counter()
        for i in range(0, len(pcm), step):  # real time
            await ws.send(pcm[i:i + step])
            await asyncio.sleep(max(0, t0 + (i // step + 1) * FRAME_MS / 1000 - time.perf_counter()))
            if any(m.get("type") == "latency" for m in msgs):
                break
        deadline = time.perf_counter() + 90
        name_sent = False
        while time.perf_counter() < deadline:
            if any(m.get("type") == "draft" for m in msgs):
                break
            lat = [m for m in msgs if m.get("type") == "latency"]
            say = [m for m in msgs if m.get("type") == "say" and m.get("key") not in ("greet", "ack")]
            if say and say[-1].get("key") == "ask_name" and not name_sent:
                name_sent = True  # complete complaint: answer the name question, then the draft is built + read back
                name_pcm = load_pcm(HERE / "clips" / f"name_{row['language']}.wav")
                t1 = time.perf_counter()
                for i in range(0, len(name_pcm), step):
                    await ws.send(name_pcm[i:i + step])
                    await asyncio.sleep(max(0, t1 + (i // step + 1) * FRAME_MS / 1000 - time.perf_counter()))
                continue
            if lat and say and say[-1].get("key") not in ("ask_name", "please_wait"):
                break  # the assistant asked a follow-up question: one turn measured
            if any(m.get("type") == "mode" and m.get("value") == "text-only" for m in msgs):
                break
            await asyncio.sleep(0.1)
        await ws.send(json.dumps({"type": "stop"}))
        rt.cancel()
    tr = next((m for m in msgs if m.get("type") == "transcript"), {})
    lat = next((m for m in msgs if m.get("type") == "latency"), {})
    draft_msg = next((m for m in msgs if m.get("type") == "draft"), None)
    draft = draft_msg["draft"] if draft_msg else None
    hyp = tr.get("text", "")
    ref_w, hyp_w = norm(out["reference"]), norm(hyp)
    out.update({
        "transcript": hyp, "engine": tr.get("engine"), "stt_ms": tr.get("stt_ms"),
        "wer": edit_distance(ref_w, hyp_w) / max(1, len(ref_w)),
        "cer": edit_distance(list("".join(ref_w)), list("".join(hyp_w))) / max(1, len("".join(ref_w))),
        "first_audio_ms": lat.get("end_of_speech_to_first_audio_ms"),
        "question_ms": lat.get("end_of_speech_to_question_ms"), "silence_wait_ms": lat.get("silence_wait_ms"),
        "end_reason": lat.get("end_reason"), "stt_worker": lat.get("stt_worker"), "early_stt": lat.get("early_stt"),
        "next_prompt": next((m.get("key") for m in msgs
                             if m.get("type") == "say" and m.get("key") not in ("greet", "ack")), None),
        "draft_category": draft.get("category_id") if draft else None,
        "citizen_name": draft_msg.get("citizen_name") if draft_msg else None,
        "readback_text": (draft_msg.get("readback") or {}).get("text") if draft_msg else None,
        "readback_audio": bool((draft_msg.get("readback") or {}).get("audio_b64")) if draft_msg else None,
        "mode": next((m.get("value") for m in msgs if m.get("type") == "mode"), None),
    })
    return out


def pct(values: list[float], q: float) -> float | None:
    v = sorted(x for x in values if x is not None)
    return round(v[min(len(v) - 1, int(round(q * (len(v) - 1))))], 1) if v else None


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="https://localhost")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    ctx = ssl.create_default_context()
    if "localhost" in args.base:  # Caddy's local self-signed certificate
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    rows = list(csv.DictReader(open(HERE / "manifest.csv", encoding="utf-8")))
    if args.limit:
        rows = rows[: args.limit]
    results = []
    for row in rows:
        try:
            r = await run_clip(args.base, row, ctx)
        except Exception as exc:  # noqa: BLE001 - record and continue
            r = {"id": row["id"], "language": row["language"], "error": f"{type(exc).__name__}: {exc}"}
        results.append(r)
        print(f"{r['id']:<16} {r.get('first_audio_ms')!s:>5} ms first / {r.get('question_ms')!s:>5} ms question  "
              f"wer={r.get('wer', float('nan')):.2f}  {r.get('transcript', r.get('error', ''))[:70]}", flush=True)
        await asyncio.sleep(0.5)
    (HERE / "results").mkdir(exist_ok=True)
    summary = {}
    for group, sel in (("real", lambda r: r.get("real")), ("synthetic", lambda r: r.get("real") is False)):
        for lang in ("mr", "hi", "en"):
            rs = [r for r in results if sel(r) and r.get("language") == lang and "error" not in r]
            if not rs:
                continue
            s = {"clips": len(rs), "wer_mean": round(statistics.mean(r["wer"] for r in rs), 3),
                 "cer_mean": round(statistics.mean(r["cer"] for r in rs), 3),
                 "first_audio_p50": pct([r["first_audio_ms"] for r in rs], 0.5),
                 "first_audio_p95": pct([r["first_audio_ms"] for r in rs], 0.95),
                 "question_p50": pct([r["question_ms"] for r in rs], 0.5),
                 "question_p95": pct([r["question_ms"] for r in rs], 0.95),
                 "stt_ms_p50": pct([r["stt_ms"] for r in rs], 0.5)}
            if group == "synthetic":
                drafted = [r for r in rs if r["draft_category"]]
                s["drafts"] = len(drafted)
                s["category_correct"] = sum(r["draft_category"] == r["expected_category"] for r in drafted)
            summary[f"{group}_{lang}"] = s
    errors = [r for r in results if "error" in r]
    report = {"base": args.base, "clips": len(results), "errors": len(errors), "summary": summary, "results": results}
    out_file = HERE / "results" / "voice_eval.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nSUMMARY", json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"errors: {len(errors)}")


if __name__ == "__main__":
    asyncio.run(main())
