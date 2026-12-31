"""Download the Piper reply voices for the server (run once; also used by the voice-models init container).

Layout written to <dest>/<lang>/{model.onnx, tokens.txt} plus one shared <dest>/espeak-ng-data/:
  hi: Piper hi_IN rohan medium (sherpa-onnx package)       en: Piper en_US lessac medium (sherpa-onnx package)
  mr: Piper mr_IN google medium (rhasspy/piper-voices) converted once for sherpa-onnx: tokens.txt is built from
      the voice's phoneme_id_map and the sherpa metadata is added to the ONNX file (same steps as sherpa-onnx's
      own piper conversion script).
Engine: sherpa-onnx 1.13.8 (Apache-2.0; 2.x dropped the built-in eSpeak frontend Piper voices need).
Voices: see each voice's MODEL_CARD (rohan/lessac/google datasets).
Every download is checked against a pinned SHA-256.

    python scripts/fetch_voice_models.py /models/voice        (needs: onnx, requests-free: urllib only)
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/{rev}/mr/mr_IN/google/medium/"
PIPER_REV = "main"  # file content is pinned by SHA-256 below
# SHA-256 of each download (filled from the first verified download; a changed file is refused)
PINNED = {
    "vits-piper-hi_IN-rohan-medium.tar.bz2": "f0bb7781724951e9c90c49f68abfe821cffcbc198a9ae0031366d045a6ad5488",
    "vits-piper-en_US-lessac-medium.tar.bz2": "9e3febfacf0abf4270172d2958bcec246032b7e88efc2720840cc80c93de334e",
    "mr_IN-google-medium.onnx": "c6a6e32a2e0791e0651a2df6758c46d06f1edf7c7041a0c2671657836343ccf0",
    "mr_IN-google-medium.onnx.json": "69f67397abae6715d0f44366437817d7cbf8b3d72fe293be07d712f5979b05cc",
}


def fetch(url: str, dest: Path) -> Path:
    name = dest.name
    if not dest.exists():
        print("downloading", name, flush=True)
        with urllib.request.urlopen(url, timeout=600) as r, open(dest, "wb") as f:  # noqa: S310 - fixed https URLs
            shutil.copyfileobj(r, f)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    want = PINNED.get(name)
    if want and digest != want:
        dest.unlink()
        sys.exit(f"checksum mismatch for {name}: refusing to use it")
    print(f"  {name} sha256={digest}")
    return dest


def sherpa_voice(archive: str, lang: str, dest: Path, tmp: Path) -> None:
    out = dest / lang
    if (out / "model.onnx").exists():
        return
    tar = fetch(SHERPA + archive, tmp / archive)
    with tarfile.open(tar, "r:bz2") as t:
        t.extractall(tmp, filter="data")
    src = tmp / archive.removesuffix(".tar.bz2")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(next(src.glob("*.onnx")), out / "model.onnx")
    shutil.copy(src / "tokens.txt", out / "tokens.txt")
    if not (dest / "espeak-ng-data").exists():
        shutil.copytree(src / "espeak-ng-data", dest / "espeak-ng-data")


def marathi_voice(dest: Path, tmp: Path) -> None:
    out = dest / "mr"
    if (out / "model.onnx").exists():
        return
    import onnx

    base = PIPER.format(rev=PIPER_REV)
    model = fetch(base + "mr_IN-google-medium.onnx", tmp / "mr_IN-google-medium.onnx")
    cfg_path = fetch(base + "mr_IN-google-medium.onnx.json", tmp / "mr_IN-google-medium.onnx.json")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "tokens.txt", "w", encoding="utf-8") as f:
        for sym, ids in cfg["phoneme_id_map"].items():
            if len(sym) == 1:  # Piper maps ONE codepoint per id; multi-char keys are never used and break sherpa
                f.write(f"{sym} {ids[0]}\n")
    m = onnx.load(str(model))
    meta = {"model_type": "vits", "comment": "piper", "language": cfg["language"]["name_english"],
            "voice": cfg["espeak"]["voice"], "has_espeak": "1", "n_speakers": str(cfg["num_speakers"]),
            "sample_rate": str(cfg["audio"]["sample_rate"])}
    for k, v in meta.items():
        p = m.metadata_props.add()
        p.key, p.value = k, v
    onnx.save(m, str(out / "model.onnx"))


def main(dest_arg: str) -> None:
    dest = Path(dest_arg)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        sherpa_voice("vits-piper-hi_IN-rohan-medium.tar.bz2", "hi", dest, tmp)
        sherpa_voice("vits-piper-en_US-lessac-medium.tar.bz2", "en", dest, tmp)
        marathi_voice(dest, tmp)
    print("voices ready:", sorted(p.name for p in dest.iterdir()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "models/voice")
