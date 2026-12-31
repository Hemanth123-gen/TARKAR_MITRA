"""One transaction: status change + audit row + outbox event, all or nothing.

Usage:
    async with UnitOfWork(db) as uow:
        ... change rows ...
        await uow.audit(actor_type="HUMAN", action="STATUS_CHANGED", ...)
        uow.outbox("grievance.resolved", grievance_id, {...}, idempotency_key="GRV-00801:v4")
    # committed here; any exception rolls everything back
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit_chain
from app.database.models import AuditLog, GrievanceStatusHistory, OutboxEvent


class UnitOfWork:
    def __init__(self, db: AsyncSession):
        self.db = db
        self._tx = None

    async def __aenter__(self) -> UnitOfWork:
        # A unit of work INSIDE another one joins it: only the outermost one commits (all or nothing).
        depth = self.db.info.get("uow_depth", 0)
        self.db.info["uow_depth"] = depth + 1
        self._nested = depth > 0
        if not self._nested:
            # Reads done just before (e.g. loading the category) join the same transaction.
            self._tx = self.db.get_transaction() if self.db.in_transaction() else await self.db.begin()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self.db.info["uow_depth"] -= 1
        if self._nested:
            return  # the outer unit of work commits, or rolls back if this exception reaches it
        if exc_type is None:
            await self._tx.commit()
        else:
            await self._tx.rollback()

    async def audit(self, **fields) -> AuditLog:
        return await audit_chain.append(self.db, **fields)

    def outbox(self, event_type: str, aggregate_id: str, payload: dict, *, idempotency_key: str) -> None:
        self.db.add(OutboxEvent(event_type=event_type, aggregate_id=aggregate_id, payload=payload,
                                idempotency_key=idempotency_key))

    def status_history(self, grievance_id: str, from_status: str | None, to_status: str, *,
                       actor_type: str, actor_id: str | None, reason: str | None, rule_ids: list[str]) -> None:
        self.db.add(GrievanceStatusHistory(grievance_id=grievance_id, from_status=from_status, to_status=to_status,
                                           actor_type=actor_type, actor_id=actor_id, reason=reason,
                                           rule_ids=rule_ids))
