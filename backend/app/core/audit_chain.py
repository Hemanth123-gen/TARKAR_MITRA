"""Append-only hash chain plus Ed25519-signed checkpoints.

Each audit row stores the hash of the previous row. Changing or deleting any row breaks the
chain from that point; deleting the newest rows is caught by the signed checkpoints.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from cryptography.exceptions import InvalidSignature
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import utc_now
from app.database.models import AuditCheckpoint, AuditLog
from app.security import signing_keys

GENESIS = "0" * 64
AUDIT_LOCK_ID = 7_001  # advisory lock: one writer at a time keeps the chain linear

HASHED_FIELDS = (
    "occurred_at",
    "actor_type",
    "actor_id",
    "agent",
    "model",
    "confidence",
    "action",
    "record_type",
    "record_id",
    "rule_ids",
    "policy_version",
    "summary",
    "trace_id",
)

ACTOR_TYPES = {"AI_SYSTEM", "HUMAN", "CITIZEN", "SYSTEM"}


def _norm(name: str, value):
    if value is None:
        return None
    if name == "occurred_at":
        return value.isoformat(timespec="microseconds")
    if name == "confidence":
        return f"{Decimal(str(value)):.3f}"
    return value


def compute_hash(prev_hash: str, fields: dict) -> str:
    canonical = json.dumps(
        {k: _norm(k, fields.get(k)) for k in HASHED_FIELDS},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(f"{prev_hash}|{canonical}".encode()).hexdigest()


async def append(
    db: AsyncSession,
    *,
    actor_type: str,
    action: str,
    record_type: str,
    record_id: str,
    summary: str,
    actor_id: str | None = None,
    agent: str | None = None,
    model: str | None = None,
    confidence: float | None = None,
    rule_ids: list[str] | None = None,
    policy_version: str | None = None,
    trace_id: str | None = None,
) -> AuditLog:
    """Add one audit row. Must be called inside the caller's transaction."""
    if actor_type not in ACTOR_TYPES:
        raise ValueError(f"unknown actor_type {actor_type}")
    await db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": AUDIT_LOCK_ID})
    prev = await db.scalar(select(AuditLog.row_hash).order_by(AuditLog.id.desc()).limit(1))
    fields = {
        "occurred_at": utc_now(),
        "actor_type": actor_type,
        "actor_id": actor_id,
        "agent": agent,
        "model": model,
        "confidence": None if confidence is None else round(float(confidence), 3),
        "action": action,
        "record_type": record_type,
        "record_id": record_id,
        "rule_ids": list(rule_ids or []),
        "policy_version": policy_version,
        "summary": summary[:500],
        "trace_id": trace_id,
    }
    prev_hash = prev or GENESIS
    row = AuditLog(**fields, prev_hash=prev_hash, row_hash=compute_hash(prev_hash, fields))
    db.add(row)
    await db.flush()
    return row


def _checkpoint_message(last_id: int, chain_hash: str, row_count: int) -> bytes:
    return f"takrar-audit|{last_id}|{chain_hash}|{row_count}".encode()


async def create_checkpoint(db: AsyncSession) -> AuditCheckpoint | None:
    """Sign the current chain head. Caller commits. Returns None if the log is empty."""
    await db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": AUDIT_LOCK_ID})
    head = (
        await db.execute(select(AuditLog.id, AuditLog.row_hash).order_by(AuditLog.id.desc()).limit(1))
    ).first()
    if head is None:
        return None
    count = await db.scalar(select(func.count()).select_from(AuditLog))
    signature = signing_keys.private_key().sign(_checkpoint_message(head.id, head.row_hash, count))
    cp = AuditCheckpoint(
        last_audit_id=head.id,
        chain_hash=head.row_hash,
        row_count=count,
        signature=base64.b64encode(signature).decode(),
        key_id=get_settings().token_key_id,
    )
    db.add(cp)
    await db.flush()
    return cp


@dataclass
class VerifyResult:
    ok: bool
    rows_checked: int
    checkpoints_checked: int
    first_bad_record: int | None = None
    problem: str | None = None


async def verify(db: AsyncSession) -> VerifyResult:
    """Recompute the whole chain and check every checkpoint signature."""
    prev_hash, count, hash_at = GENESIS, 0, {}
    result = await db.stream(select(AuditLog).order_by(AuditLog.id).execution_options(yield_per=1000))
    async for row in result.scalars():
        count += 1
        fields = {k: getattr(row, k) for k in HASHED_FIELDS}
        if row.prev_hash != prev_hash:
            return VerifyResult(False, count, 0, row.id, "a row before this one was changed or deleted")
        if compute_hash(prev_hash, fields) != row.row_hash:
            return VerifyResult(False, count, 0, row.id, "this row was changed after it was written")
        prev_hash = row.row_hash
        hash_at[row.id] = (row.row_hash, count)

    checkpoints = (await db.scalars(select(AuditCheckpoint).order_by(AuditCheckpoint.id))).all()
    public = signing_keys.public_key()
    for cp in checkpoints:
        try:
            public.verify(
                base64.b64decode(cp.signature),
                _checkpoint_message(cp.last_audit_id, cp.chain_hash, cp.row_count),
            )
        except InvalidSignature:
            return VerifyResult(
                False, count, len(checkpoints), cp.last_audit_id, "checkpoint signature is invalid"
            )
        seen = hash_at.get(cp.last_audit_id)
        if seen is None or seen != (cp.chain_hash, cp.row_count):
            return VerifyResult(
                False,
                count,
                len(checkpoints),
                cp.last_audit_id,
                "rows covered by a signed checkpoint are missing or changed",
            )
    return VerifyResult(True, count, len(checkpoints))
