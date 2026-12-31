"""Generate the fixed voice prompts once with AI4Bharat Indic Parler-TTS (plan: audio cache, played in 0 ms).

Output: backend/app/voice/audio_cache/<lang>/<key>.wav (22.05 kHz mono 16-bit, committed to git, ~2 MB total).
Clips that already exist are kept (generation is slow on CPU: ~1 min each). Delete a file to regenerate it.

Run with the voice tool environment (it has parler-tts):
    scripts/voice_testset/.venv/Scripts/python -I scripts/generate_prompt_audio.py
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "app" / "voice" / "audio_cache"
SR_OUT = 22_050

# load the prompt texts without importing the whole backend package
spec = importlib.util.spec_from_file_location("prompts", ROOT / "backend" / "app" / "voice" / "prompts.py")
prompts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prompts)


def main() -> None:
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    name = "ai4bharat/indic-parler-tts"
    model = ParlerTTSForConditionalGeneration.from_pretrained(name).eval()
    tok = AutoTokenizer.from_pretrained(name)
    desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    sr = model.config.sampling_rate
    made = 0
    for lang, items in prompts.PROMPTS.items():
        (OUT / lang).mkdir(parents=True, exist_ok=True)
        desc = (f"{prompts.SPEAKER[lang]} speaks at a moderate pace with a warm, calm and very clear voice. "
                "The recording is of very high quality with no background noise.")
        d = desc_tok(desc, return_tensors="pt")
        for key, text in items.items():
            path = OUT / lang / f"{key}.wav"
            if path.exists():
                continue
            torch.manual_seed(11)
            p = tok(text, return_tensors="pt")
            with torch.inference_mode():
                wav = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                     prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
            audio = wav.cpu().numpy().squeeze().astype(np.float32)
            n = int(round(len(audio) * SR_OUT / sr))
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
            # trim leading/trailing near-silence so playback starts at once
            idx = np.flatnonzero(np.abs(audio) > 0.02 * np.abs(audio).max())
            if idx.size:
                audio = audio[max(0, idx[0] - 400): idx[-1] + 2200]
            sf.write(path, audio / max(1e-9, np.abs(audio).max()) * 0.9, SR_OUT, subtype="PCM_16")
            made += 1
            print(f"{lang}/{key}.wav ({len(audio) / SR_OUT:.1f} s)", flush=True)
    print(f"done: {made} new clips in {OUT}")


if __name__ == "__main__":
    sys.exit(main())
