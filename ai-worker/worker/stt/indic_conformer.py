"""Marathi + Hindi speech-to-text: AI4Bharat IndicConformer 600M multilingual (MIT), CTC decoding.

We do NOT use the model's `trust_remote_code` loader: it loads ONNX parts for all 22 languages and the full
fp32 encoder onto the GPU (does not fit beside the LLM on a 6 GB laptop GPU) and it runs downloaded code.
This loader reads only the files it needs from the pinned snapshot:
  assets/preprocessor.ts (TorchScript log-mel), the encoder ONNX (int8 copy made by quantize_indic.py when
  present, else the original), assets/ctc_decoder.onnx, assets/vocab.json, assets/language_masks.json
The CTC decode below follows the model's own model_onnx.py (MIT) for one utterance.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import numpy as np

REPO = "ai4bharat/indic-conformer-600m-multilingual"
REVISION = "2a77d305038dfc502fd9464e7d028b90381976cb"  # pinned snapshot (reviewed)
BLANK_ID = 256
LANGS = ("mr", "hi")


def snapshot_dir() -> Path:
    """INDIC_MODEL_DIR (server CPU worker: a copy of the needed files) or the pinned Hugging Face snapshot."""
    local = os.environ.get("INDIC_MODEL_DIR")
    if local:
        return Path(local)
    from huggingface_hub import snapshot_download

    try:  # the downloaded copy first: no internet call at start-up (venue Wi-Fi may be poor)
        return Path(snapshot_download(REPO, revision=REVISION, local_files_only=True))
    except Exception:  # noqa: BLE001 - not downloaded yet
        return Path(snapshot_download(REPO, revision=REVISION))


def int8_encoder_path(snapshot: Path) -> Path:
    return snapshot / "indic_encoder_int8.onnx" if os.environ.get("INDIC_MODEL_DIR") \
        else snapshot.parent.parent / "indic_encoder_int8.onnx"


class IndicConformer:
    def __init__(self, device: str | None = None, threads: int | None = None) -> None:
        import onnxruntime as ort
        ort.disable_telemetry_events()  # nothing about our usage leaves the server
        import torch

        self.dir = snapshot_dir()
        a = self.dir / "assets"
        self.torch = torch
        self.device = torch.device("cpu")  # preprocessor is tiny; keep it on CPU
        self.pre = torch.jit.load(str(a / "preprocessor.ts"), map_location=self.device).eval()
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads or max(2, (os.cpu_count() or 4) // 2)
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        enc = int8_encoder_path(self.dir)  # made once by quantize_indic.py
        enc_path = enc if enc.exists() else a / "encoder.onnx"
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if device == "cuda" else ["CPUExecutionProvider"]
        self.encoder = ort.InferenceSession(str(enc_path), sess_options=so, providers=providers)
        self.ctc = ort.InferenceSession(str(a / "ctc_decoder.onnx"), sess_options=so,
                                        providers=["CPUExecutionProvider"])
        self.vocab = json.loads((a / "vocab.json").read_text(encoding="utf-8"))
        masks = json.loads((a / "language_masks.json").read_text(encoding="utf-8"))
        self.masks = {lang: np.array(masks[lang]) for lang in LANGS}
        self.encoder_name = enc_path.name
        self._lock = threading.Lock()

    def transcribe(self, audio16k: np.ndarray, lang: str) -> dict:
        if lang not in LANGS:
            raise ValueError(f"IndicConformer here serves {LANGS}, not {lang}")
        t0 = time.perf_counter()
        torch = self.torch
        wav = torch.from_numpy(audio16k.astype(np.float32))[None, :]
        with self._lock, torch.inference_mode():
            sig, length = self.pre(input_signal=wav, length=torch.tensor([wav.shape[-1]]))
            out, _ = self.encoder.run(["outputs", "encoded_lengths"],
                                      {"audio_signal": sig.numpy(), "length": length.numpy()})
            logits = self.ctc.run(["logprobs"], {"encoder_output": out})[0][0][:, self.masks[lang]]
        ids = logits.argmax(axis=-1)
        collapsed = [int(i) for k, i in enumerate(ids) if (k == 0 or i != ids[k - 1]) and i != BLANK_ID]
        text = "".join(self.vocab[lang][i] for i in collapsed).replace("\u2581", " ").strip()
        return {"text": text, "lang": lang, "engine": f"indic-conformer-ctc ({self.encoder_name})",
                "ms": round((time.perf_counter() - t0) * 1000)}
