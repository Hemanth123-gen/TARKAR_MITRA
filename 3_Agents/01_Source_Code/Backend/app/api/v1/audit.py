"""Authorised audit-log access (supervisor and admin). Summaries never contain personal data."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.database.models import AuditLog
from app.dependencies import DbSession, require_roles

router = APIRouter(prefix="/audit", tags=["audit"])
AUDITORS = require_roles("SUPERVISOR", "ADMIN")


@router.get("")
async def list_audit(
    db: DbSession, _: Annotated[dict, Depends(AUDITORS)],
    record_id: Annotated[str | None, Query(max_length=64)] = None,
    actor_type: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50, offset: Annotated[int, Query(ge=0)] = 0,
):
    query = select(AuditLog)
    if record_id:
        query = query.where(AuditLog.record_id == record_id)
    if actor_type:
        query = query.where(AuditLog.actor_type == actor_type)
    rows = (await db.scalars(query.order_by(AuditLog.id.desc()).limit(limit).offset(offset))).all()
    # The 8 required fields: actor, time, model/agent, confidence, action, record, rule, summary.
    return [{
        "id": r.id, "time": r.occurred_at, "actor_type": r.actor_type, "actor_id": r.actor_id,
        "agent": r.agent, "model": r.model, "confidence": float(r.confidence) if r.confidence is not None else None,
        "action": r.action, "record": f"{r.record_type}:{r.record_id}", "rules": r.rule_ids,
        "policy_version": r.policy_version, "summary": r.summary, "trace_id": r.trace_id, "hash": r.row_hash[:12],
    } for r in rows]
