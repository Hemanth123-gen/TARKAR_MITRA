"""Delivers grievance webhook events (routed / assigned / resolved / escalated / ...) to n8n.

n8n turns each event into a work order and posts it to the department system (our mock: POST /webhooks/{dept}).
Every request is signed: X-Takrar-Signature = HMAC-SHA256 over "timestamp.body" (n8n checks it before acting).
Payload is minimal on purpose: ticket ID, category, department, priority, deadline, escalation level.
No complaint text and no citizen data ever leave in a webhook; sensitive tickets also hide the place.
"""
from __future__ import annotations

import json

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import Grievance, OutboxEvent
from app.security import webhook_signing


def body_for(event: OutboxEvent, g: Grievance | None) -> bytes:
    data = {k: event.payload.get(k) for k in ("grievance_id", "from", "to", "department_id", "reason")
            if event.payload.get(k) is not None}
    if g is not None:
        data.update({
            "category_id": g.category_id, "department_id": g.department_id, "priority": g.priority,
            "status": g.status, "escalation_level": int(g.escalation_level),
            "sla_due_at": g.sla_due_at.isoformat() if g.sla_due_at else None, "sensitive": bool(g.sensitive),
            "taluka": None if g.sensitive else g.taluka,
        })
    doc = {"event_id": event.idempotency_key, "event_type": event.event_type,
           "occurred_at": event.created_at.isoformat() if event.created_at else None, "data": data}
    # compact, key order kept, no floats: n8n re-serialises with JSON.stringify and must get the same bytes
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()


async def deliver(db: AsyncSession, event: OutboxEvent) -> None:
    s = get_settings()
    g = await db.get(Grievance, event.aggregate_id)
    body = body_for(event, g)
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(s.n8n_webhook_url, content=body, headers={
            "Content-Type": "application/json",
            "X-Takrar-Signature": webhook_signing.sign(body, s.webhook_secret)})
    r.raise_for_status()  # any failure -> outbox retries with backoff
