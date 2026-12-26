"""Loads Ed25519 signing keys from the environment (never from Git).

Generate all local secrets into .env (values are never printed):
    python -m app.security.signing_keys --write-env ../.env
"""
from __future__ import annotations

import argparse
import base64
import secrets
import sys
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.config import get_settings


class MissingSecretError(RuntimeError):
    pass


@lru_cache
def private_key() -> Ed25519PrivateKey:
    raw = get_settings().token_signing_key
    if not raw:
        raise MissingSecretError("TOKEN_SIGNING_KEY is not set")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw))


def public_key() -> Ed25519PublicKey:
    return private_key().public_key()


def public_key_b64() -> str:
    raw = public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def new_env_values() -> dict[str, str]:
    key = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    return {
        "TOKEN_SIGNING_KEY": base64.b64encode(key).decode(),
        "FIELD_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
        "LOOKUP_HASH_KEY": secrets.token_urlsafe(32),
        "WEBHOOK_SECRET": secrets.token_urlsafe(32),
        "WORKER_TOKEN": secrets.token_urlsafe(32),
        "APP_DB_PASSWORD": secrets.token_urlsafe(32),  # least-privilege database user the API connects as
    }


def write_env(path: Path) -> list[str]:
    """Add any missing secret to the .env file. Existing values are kept. Nothing is printed."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    values = new_env_values()
    filled = {ln.split("=", 1)[0] for ln in lines if "=" in ln and ln.split("=", 1)[1].strip()}
    # drop empty placeholders like "TOKEN_SIGNING_KEY=" so they can be filled
    lines = [ln for ln in lines if not (ln.split("=", 1)[0] in values and ln.split("=", 1)[0] not in filled)]
    added = [name for name in values if name not in filled]
    lines += [f"{name}={values[name]}" for name in added]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")  # LF: the file is used on Linux
    return added


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-env", type=Path, required=True)
    added = write_env(parser.parse_args().write_env)
    print(f"Secrets added to env file: {added or 'none (all present)'}")
    sys.exit(0)
