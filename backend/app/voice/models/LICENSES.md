# Bundled voice models (small, CPU)

| File | Source | Licence |
|---|---|---|
| silero_vad.onnx | github.com/snakers4/silero-vad tag v6.3, `src/silero_vad/data/silero_vad.onnx` | MIT |
| smart_turn_v3.2_cpu.onnx | huggingface.co/pipecat-ai/smart-turn-v3 `smart-turn-v3.2-cpu.onnx` | BSD-2-Clause |
| mel_filters_201x80.npy | Whisper log-mel filter bank (transformers WhisperFeatureExtractor) used to feed Smart Turn | Apache-2.0 |

SHA-256 values are checked by tests/unit/test_voice.py.
