"""Runs the shared speech-to-text code on the CPU (same handler as the laptop worker, int8 models)."""
from worker_shared.stt import run, transcribe_sync, warm  # noqa: F401 - re-exported for the dispatcher
