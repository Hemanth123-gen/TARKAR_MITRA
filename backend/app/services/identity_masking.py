"""Masks identifying details before text reaches the AI, Langfuse traces or restricted screens."""
from __future__ import annotations

import re

_PATTERNS = [
    (re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "[MOBILE]"),
    (re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"), "[AADHAAR]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])"), "[PAN]"),
]


def mask_text(text: str, names: list[str] | None = None) -> str:
    out = text
    for pattern, label in _PATTERNS:
        out = pattern.sub(label, out)
    for name in names or []:
        if name and len(name.strip()) >= 2:
            out = re.sub(re.escape(name.strip()), "[NAME]", out, flags=re.IGNORECASE)
    return out


def mask_name(name: str) -> str:
    parts = name.split()
    return " ".join(p[0] + "*" * (len(p) - 1) for p in parts) if parts else ""
