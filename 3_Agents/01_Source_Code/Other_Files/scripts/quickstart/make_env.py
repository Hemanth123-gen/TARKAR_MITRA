"""Fill .env.example with FRESH random secrets for one laptop (used by start.sh / start.ps1). Standard library only.

    python make_env.py < .env.example > .env          (start.sh runs it inside a python:3.12-alpine container)

Each laptop gets its own keys; nothing secret is in the repo and nothing is printed except the finished file
(which goes straight into the git-ignored .env). Same formats as backend/app/security/signing_keys.py:
TOKEN_SIGNING_KEY = 32 random bytes (an Ed25519 private key seed, base64); FIELD_ENCRYPTION_KEYS = a Fernet key
(32 random bytes, url-safe base64). OPS_PASSWORD_HASH is added by the start script (Caddy's bcrypt).
HOST_OLLAMA=1: the laptop already runs Ollama (use it); otherwise the stack's own Ollama container is used.
"""
from __future__ import annotations

import base64
import os
import secrets
import sys


def values(host_ollama: bool) -> dict[str, str]:
    llm = "http://host.docker.internal:11434"
    return {
        "POSTGRES_PASSWORD": secrets.token_urlsafe(24),
        "TOKEN_SIGNING_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
        "FIELD_ENCRYPTION_KEYS": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "LOOKUP_HASH_KEY": secrets.token_urlsafe(32),
        "WEBHOOK_SECRET": secrets.token_urlsafe(32),
        "WORKER_TOKEN": secrets.token_urlsafe(32),
        "APP_DB_PASSWORD": secrets.token_urlsafe(32),
        "LLM_PRIMARY_URL": llm if host_ollama else "",
        "LLM_BACKUP_URL": llm if host_ollama else "http://ollama:11434",
    }


def fill(example: str, host_ollama: bool) -> str:
    new = values(host_ollama)
    out = []
    for line in example.splitlines():
        key = line.split("=", 1)[0].strip()
        if key in new and "=" in line and not line.lstrip().startswith("#"):
            out.append(f"{key}={new.pop(key)}")
        elif key == "OPS_PASSWORD_HASH":
            continue  # the start script appends the real bcrypt hash
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in new.items()]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(fill(sys.stdin.read(), os.environ.get("HOST_OLLAMA") == "1"))
