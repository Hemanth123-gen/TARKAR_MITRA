"""Make the 3 "my name is ..." clips the voice tests answer the name question with (AI voices, Indic Parler-TTS).

Output: tests/voice/clips/name_{mr,hi,en}.wav (16 kHz mono, git-ignored like the other clips).
Run after build_testset.py:
    scripts/voice_testset/.venv/Scripts/python -I scripts/voice_testset/make_name_clips.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from parler_tts import ParlerTTSForConditionalGeneration
from transformers import AutoTokenizer

OUT = Path(__file__).resolve().parents[2] / "tests" / "voice" / "clips"
ITEMS = {"mr": ("Rohit", "माझे नाव सुनील पाटील आहे."),
         "hi": ("Rohit", "मेरा नाम सुनील पाटिल है."),
         "en": ("Thoma", "My name is Sunil Patil.")}


def main() -> None:
    name = "ai4bharat/indic-parler-tts"
    model = ParlerTTSForConditionalGeneration.from_pretrained(name).eval()
    tok = AutoTokenizer.from_pretrained(name)
    desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    sr = model.config.sampling_rate
    OUT.mkdir(parents=True, exist_ok=True)
    for lang, (speaker, text) in ITEMS.items():
        d = desc_tok(f"{speaker} speaks at a moderate pace with a clear voice. The recording is of very high quality.",
                     return_tensors="pt")
        torch.manual_seed(5)
        p = tok(text, return_tensors="pt")
        with torch.inference_mode():
            wav = model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                 prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
        a = wav.cpu().numpy().squeeze().astype(np.float32)
        a = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a)
        a = np.concatenate([np.zeros(4800), a / np.abs(a).max() * 0.8])  # 0.3 s lead-in, like a real caller
        sf.write(OUT / f"name_{lang}.wav", a, 16000, subtype="PCM_16")
        print(f"name_{lang}.wav ({len(a) / 16000:.1f} s)")


if __name__ == "__main__":
    main()
