"""Laptop worker speech-to-text choices: which Marathi/Hindi encoder, GPU fallback for English, own job slots."""
import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-worker"))

from worker import task_receiver  # noqa: E402
from worker.stt import indic_conformer, whisper_en  # noqa: E402


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    snap = tmp_path / "hub" / "snapshots" / "rev"
    (snap / "assets").mkdir(parents=True)
    (snap / "assets" / "encoder.onnx").write_bytes(b"fp32")
    (tmp_path / "hub" / "indic_encoder_int8.onnx").write_bytes(b"int8")
    monkeypatch.delenv("INDIC_MODEL_DIR", raising=False)
    monkeypatch.delenv("INDIC_ENCODER", raising=False)
    return snap


def test_laptop_uses_the_more_accurate_fp32_encoder(snapshot):
    assert indic_conformer.encoder_path(snapshot).name == "encoder.onnx"


def test_int8_when_asked_and_fp32_missing_falls_back(snapshot, monkeypatch):
    monkeypatch.setenv("INDIC_ENCODER", "int8")
    assert indic_conformer.encoder_path(snapshot).name == "indic_encoder_int8.onnx"
    monkeypatch.setenv("INDIC_ENCODER", "fp32")
    (snapshot / "assets" / "encoder.onnx").unlink()
    assert indic_conformer.encoder_path(snapshot).name == "indic_encoder_int8.onnx"


def test_server_cpu_worker_keeps_int8(tmp_path, monkeypatch):
    """The backup container has a 3 GB limit; the fp32 encoder needs ~2.4 GB, so int8 stays the default there."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "encoder.onnx").write_bytes(b"fp32")
    (tmp_path / "indic_encoder_int8.onnx").write_bytes(b"int8")
    monkeypatch.setenv("INDIC_MODEL_DIR", str(tmp_path))
    monkeypatch.delenv("INDIC_ENCODER", raising=False)
    assert indic_conformer.encoder_path(tmp_path).name == "indic_encoder_int8.onnx"


def test_english_moves_to_cpu_when_the_gpu_fails(monkeypatch):
    import numpy as np

    class FakeModel:
        gpu_broken = False

        def __init__(self, size, device, compute_type, cpu_threads, local_files_only=False):
            self.device = device

        def transcribe(self, audio, **kw):
            if self.device == "cuda" and FakeModel.gpu_broken:
                raise RuntimeError("CUDA failed")
            return iter([type("S", (), {"text": " hello"})()]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("STT_EN_DEVICE", "auto")
    eng = whisper_en.WhisperEnglish()
    assert eng.device == "cuda" and "cuda" in eng.name
    FakeModel.gpu_broken = True                      # e.g. the GPU driver resets mid-demo
    out = eng.transcribe(np.zeros(8000, np.float32))
    assert out["text"] == "hello" and eng.device == "cpu" and "cpu" in out["engine"]


def test_english_cpu_when_no_gpu(monkeypatch):
    class FakeModel:
        def __init__(self, size, device, compute_type, cpu_threads, local_files_only=False):
            if device == "cuda":
                raise RuntimeError("no CUDA device")
            self.device = device

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setenv("STT_EN_DEVICE", "auto")
    assert whisper_en.WhisperEnglish().device == "cpu"


def test_speech_to_text_never_waits_behind_llm_jobs(monkeypatch):
    """Two long LLM jobs fill the LLM slots; a speech-to-text job must still start at once."""
    started = []

    async def fake_dispatch(kind, body, url):
        started.append(kind)
        await asyncio.sleep(0.5 if kind == "chat" else 0)
        return {}

    monkeypatch.setattr(task_receiver.task_dispatcher, "dispatch", fake_dispatch)

    async def go():
        sent = []

        async def send(m):
            sent.append(m)

        r = task_receiver.TaskReceiver(send, "http://x")
        for i, kind in enumerate(["chat", "chat", "chat", "stt"]):
            await r.handle(json.dumps({"type": "job", "id": str(i), "kind": kind, "body": {}}))
        await asyncio.sleep(0.1)
        assert started.count("stt") == 1 and started.count("chat") == task_receiver.MAX_PARALLEL
        assert any(m["id"] == "3" for m in sent)  # speech-to-text already answered

    asyncio.run(go())
