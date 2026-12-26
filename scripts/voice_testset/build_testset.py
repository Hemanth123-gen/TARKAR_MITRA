"""Build the 45-clip voice test set (no teammate recordings needed).

A) 30 REAL human clips: Google FLEURS validation split (CC-BY 4.0), 10 each for Marathi, Hindi, English,
   4-12 s, alternating speaker gender. Exact transcripts -> honest word error rate (WER).
B) 15 complaint clips: tests/voice/complaints.csv spoken by AI4Bharat Indic Parler-TTS (several named
   speakers), some mixed with synthetic road / fan noise at ~15 dB SNR. These test the full complaint flow
   (speech -> text -> category). They are AI voices, so they are labelled "synthetic" in every report.

Output: tests/voice/clips/*.wav (16 kHz mono, git-ignored) + tests/voice/manifest.csv (committed).
Run (CPU is fine; ~1 min per generated clip):
    scripts/voice_testset/.venv/Scripts/python scripts/voice_testset/build_testset.py
Needs: `hf auth login` done and the Indic Parler-TTS terms accepted on Hugging Face.
"""
from __future__ import annotations

import csv
import glob
import io
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "voice"
CLIPS = OUT / "clips"
SR = 16_000
FLEURS = {"mr": "mr_in", "hi": "hi_in", "en": "en_us"}
PER_LANG = 10
rng = np.random.default_rng(20261229)  # fixed seed: the same test set every time

# Indic Parler-TTS named speakers (model card) + the style for each speaker label in complaints.csv
SPEAKERS = {"mr": {"female": "Sunita", "male": "Sanjay"}, "hi": {"female": "Divya", "male": "Rohit"},
            "en": {"female": "Mary", "male": "Thoma"}}
STYLE = {"calm": "speaks at a moderate pace with a calm, clear voice",
         "loud": "speaks loudly and a little angrily at a moderate pace",
         "old": "is an elderly person who speaks slowly with a slightly shaky voice",
         "fast": "speaks quickly with an anxious tone"}


def to_16k_mono(audio: np.ndarray, sr: int) -> np.ndarray:
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SR:
        n = int(round(len(audio) * SR / sr))
        audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
    return audio.astype(np.float32)


def fleurs_clips() -> list[dict]:
    rows = []
    for lang, code in FLEURS.items():
        files = glob.glob(str(Path.home() / ".cache/huggingface/hub/datasets--google--fleurs/snapshots/*/"
                              f"parquet-data/{code}/validation-00000-of-00001.parquet"))
        if not files:
            sys.exit(f"FLEURS {code} not downloaded (see docs: hf_hub_download google/fleurs)")
        table = pq.read_table(files[0]).to_pylist()
        seen, picked = set(), []
        for gender in (0, 1) * PER_LANG:  # alternate male / female speakers
            for r in table:
                secs = r["num_samples"] / SR
                if r["id"] in seen or r["gender"] != gender or not 4 <= secs <= 12:
                    continue
                seen.add(r["id"])
                picked.append(r)
                break
            if len(picked) == PER_LANG:
                break
        for i, r in enumerate(picked, 1):
            audio, sr = sf.read(io.BytesIO(r["audio"]["bytes"]))
            cid = f"fleurs_{lang}{i:02d}"
            sf.write(CLIPS / f"{cid}.wav", to_16k_mono(audio, sr), SR)
            rows.append({"id": cid, "language": lang, "source": "FLEURS (real human, CC-BY 4.0)",
                         "noise": "none", "expected_category": "", "text": r["transcription"],
                         "seconds": round(r["num_samples"] / SR, 2)})
        print(f"FLEURS {lang}: {len(picked)} real clips")
    return rows


def noise(kind: str, n: int) -> np.ndarray:
    white = rng.standard_normal(n)
    if kind == "road":  # brown-ish rumble of traffic
        x = np.cumsum(white)
        x -= np.convolve(x, np.ones(800) / 800, mode="same")
    else:  # ceiling fan: 50 Hz hum + harmonics + soft hiss
        t = np.arange(n) / SR
        x = sum(np.sin(2 * np.pi * f * t) / k for k, f in enumerate((50, 100, 150, 200), 1)) + 0.3 * white
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def mix(speech: np.ndarray, kind: str, snr_db: float = 15.0) -> np.ndarray:
    if kind == "none":
        return speech
    nz = noise(kind, len(speech))
    p_s, p_n = np.mean(speech**2), np.mean(nz**2) + 1e-12
    out = speech + nz * np.sqrt(p_s / (p_n * 10 ** (snr_db / 10)))
    return (out / max(1.0, np.abs(out).max())).astype(np.float32)


def synthetic_clips() -> list[dict]:
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    name = "ai4bharat/indic-parler-tts"
    model = ParlerTTSForConditionalGeneration.from_pretrained(name).eval()
    tok = AutoTokenizer.from_pretrained(name)
    desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    rows = []
    with open(OUT / "complaints.csv", encoding="utf-8") as f:
        items = list(csv.DictReader(f))
    for item in items:
        cid = f"tts_{item['id']}"
        path = CLIPS / f"{cid}.wav"
        gender, style = item["speaker"].split("_")
        who = SPEAKERS[item["language"]][gender]
        desc = f"{who} {STYLE[style]}. The recording is very clear with no background noise."
        if not path.exists():  # generating is slow: keep clips already made
            torch.manual_seed(7)
            d = desc_tok(desc, return_tensors="pt")
            p = tok(item["text"], return_tensors="pt")
            with torch.inference_mode():
                wav = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                     prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
            speech = to_16k_mono(wav.cpu().numpy().squeeze(), model.config.sampling_rate)
            sf.write(path, mix(speech, item["noise"]), SR)
            print(f"generated {cid} ({who}, {style}, noise={item['noise']})", flush=True)
        secs = round(sf.info(path).duration, 2)
        rows.append({"id": cid, "language": item["language"],
                     "source": f"synthetic (Indic Parler-TTS, speaker {who})", "noise": item["noise"],
                     "expected_category": item["expected_category"], "text": item["text"], "seconds": secs})
    return rows


def main() -> None:
    CLIPS.mkdir(parents=True, exist_ok=True)
    rows = fleurs_clips() + synthetic_clips()
    with open(OUT / "manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "language", "source", "noise", "expected_category", "seconds", "text"])
        w.writeheader()
        w.writerows(rows)
    print(f"manifest: {len(rows)} clips -> {OUT / 'manifest.csv'}")


if __name__ == "__main__":
    main()
