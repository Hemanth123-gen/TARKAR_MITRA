"""Pre-recorded prompts (Indic Parler-TTS, generated once): played in 0 ms, no model on the reply path."""
from __future__ import annotations

from pathlib import Path

from app.voice.prompts import PROMPTS

DIR = Path(__file__).parent / "audio_cache"


def path_for(lang: str, key: str) -> Path | None:
    if lang not in PROMPTS or key not in PROMPTS[lang]:
        return None
    p = DIR / lang / f"{key}.wav"
    return p if p.exists() else None


def url_for(lang: str, key: str) -> str | None:
    return f"/api/v1/voice/audio/{lang}/{key}.wav" if path_for(lang, key) else None


def text_for(lang: str, key: str) -> str:
    return PROMPTS.get(lang, PROMPTS["en"]).get(key, "")
