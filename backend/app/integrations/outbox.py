"""Stores outbound events reliably before delivery, then delivers them (at-least-once, 3 retries).

The worker checks every second. Each event is claimed with SKIP LOCKED, so several API copies
can run the worker without sending anything twice at the same time.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.action import notifications
from app.agents.policy import service as policy
from app.config import get_settings
from app.core.clock import utc_now
from app.database.connection import get_sessionmaker
from app.database.models import Citizen, Grievance, OutboxEvent
from app.integrations import mock_inbox, n8n_client
from app.security import encryption

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
WEBHOOK_TYPES = ["grievance.routed", "grievance.human_review", "grievance.assigned", "grievance.resolved",
                 "grievance.closed", "grievance.reopened", "grievance.escalated"]


def handled_types() -> list[str]:
    """Webhook events are delivered only when n8n is configured; otherwise they wait (nothing is lost)."""
    return ["notify.citizen", "notify.email", "notify.signup_code"] + (WEBHOOK_TYPES if get_settings().n8n_webhook_url
                                                                      else [])


class PermanentFailure(Exception):
    """Do not retry (e.g. blocked by policy)."""


async def _deliver_citizen_message(db: AsyncSession, event: OutboxEvent) -> None:
    p = event.payload
    if not p.get("citizen_id"):
        raise PermanentFailure("no citizen to notify")
    citizen = await db.get(Citizen, uuid.UUID(p["citizen_id"]))
    if citizen is None:
        raise PermanentFailure("citizen not found")
    grievance = await db.get(Grievance, event.aggregate_id)
    ticket = {"category_id": grievance.category_id, "sensitive": grievance.sensitive} if grievance else {}
    address = mock_inbox.sms_address(encryption.mask_mobile(encryption.decrypt(citizen.mobile_enc)))
    decision = await policy.may_notify(ticket, address, bool(p.get("includes_details")))
    if decision.outcome is not True:
        if "OPA-UNAVAILABLE" in decision.reasons:
            raise RuntimeError("OPA unavailable; will retry")
        raise PermanentFailure(f"blocked by policy: {', '.join(decision.reasons)}")
    values = json.loads(encryption.decrypt(p["values_enc"]))
    body = notifications.render(p["template"], p.get("language", "en"), **values)
    await mock_inbox.send(address, f"Takrar Mitra {p['template']}", body, channel="SMS")


async def _deliver_signup_code(db: AsyncSession, event: OutboxEvent) -> None:
    """Sign-up code for a NEW number (no citizen record yet): the encrypted mobile travels in the event and is
    scrubbed once sent. OPA checks the recipient as for every message."""
    p = event.payload
    if not p.get("mobile_enc"):
        raise PermanentFailure("no mobile to send the code to")
    address = mock_inbox.sms_address(encryption.mask_mobile(encryption.decrypt(p["mobile_enc"])))
    decision = await policy.may_notify({}, address, False)
    if decision.outcome is not True:
        if "OPA-UNAVAILABLE" in decision.reasons:
            raise RuntimeError("OPA unavailable; will retry")
        raise PermanentFailure(f"blocked by policy: {', '.join(decision.reasons)}")
    values = json.loads(encryption.decrypt(p["values_enc"]))
    body = notifications.render("otp", p.get("language", "en"), **values)
    await mock_inbox.send(address, "Takrar Mitra otp", body, channel="SMS")


async def _deliver_email_code(db: AsyncSession, event: OutboxEvent) -> None:
    """E-mail check code -> the address the citizen typed (Mailpit in demo). OPA checks the recipient first."""
    p = event.payload
    citizen = await db.get(Citizen, uuid.UUID(p["citizen_id"])) if p.get("citizen_id") else None
    if citizen is None or not citizen.email_enc:
        raise PermanentFailure("no e-mail to check")
    address = encryption.decrypt(citizen.email_enc)
    decision = await policy.may_notify({}, address, False)
    if decision.outcome is not True:
        if "OPA-UNAVAILABLE" in decision.reasons:
            raise RuntimeError("OPA unavailable; will retry")
        raise PermanentFailure(f"blocked by policy: {', '.join(decision.reasons)}")
    values = json.loads(encryption.decrypt(p["values_enc"]))
    body = notifications.render("email_code", p.get("language", "en"), **values)
    await mock_inbox.send(address, "Takrar Mitra e-mail check", body, channel="EMAIL")


async def process_one(db: AsyncSession) -> bool:
    """Deliver one due event. Returns False when nothing is due."""
    async with db.begin():
        event = await db.scalar(
            select(OutboxEvent)
            .where(OutboxEvent.status == "PENDING", OutboxEvent.next_attempt_at <= utc_now(),
                   OutboxEvent.event_type.in_(handled_types()))
            .order_by(OutboxEvent.id).limit(1).with_for_update(skip_locked=True)
        )
        if event is None:
            return False
        event.attempts += 1
        try:
            if event.event_type == "notify.citizen":
                await _deliver_citizen_message(db, event)
            elif event.event_type == "notify.email":
                await _deliver_email_code(db, event)
            elif event.event_type == "notify.signup_code":
                await _deliver_signup_code(db, event)
            else:
                await n8n_client.deliver(db, event)
        except PermanentFailure as exc:
            event.status, event.last_error = "FAILED", str(exc)[:500]
        except Exception as exc:  # noqa: BLE001 - any delivery error is retried, never lost
            event.last_error = f"{type(exc).__name__}: {exc}"[:500]
            if event.attempts >= MAX_ATTEMPTS:
                event.status = "FAILED"
            else:
                event.next_attempt_at = utc_now() + timedelta(seconds=2 ** event.attempts)
        else:
            event.status, event.sent_at, event.last_error = "SENT", utc_now(), None
        if event.status in ("SENT", "FAILED") and ({"values_enc", "mobile_enc"} & set(event.payload)):
            event.payload = {k: v for k, v in event.payload.items()
                             if k not in ("values_enc", "mobile_enc")}  # scrub secrets
    return True


async def run_forever(stop: asyncio.Event, interval: float = 1.0) -> None:
    log.info("outbox worker started")
    while not stop.is_set():
        try:
            async with get_sessionmaker()() as db:
                while await process_one(db):
                    pass
        except Exception:  # noqa: BLE001 - keep the worker alive; next tick retries
            log.exception("outbox worker error")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except TimeoutError:
            pass
