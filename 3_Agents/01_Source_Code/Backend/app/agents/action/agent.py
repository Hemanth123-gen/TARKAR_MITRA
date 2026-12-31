"""Action Agent: performs the next PERMITTED action through the Core. It has no reject or close tool.

ROUTED -> assign to the department's duty officer (OPA checks the move; the Core writes audit + webhook).
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.action import routing
from app.agents.result import AgentResult
from app.core import state_machine as sm
from app.database.models import Grievance


async def run(db: AsyncSession, g: Grievance, trace_id: str | None) -> AgentResult:
    if g.status != "ROUTED":
        return AgentResult(agent="action", action="NO_ACTION", record_type="grievance", record_id=g.grievance_id,
                           summary=f"Status {g.status}: waiting for an officer", model="rules")
    officer = await routing.duty_officer(db, g.department_id)
    if officer is None:
        return AgentResult(agent="action", action="QUEUED_FOR_DEPARTMENT", record_type="grievance",
                           record_id=g.grievance_id, summary=f"No duty officer configured for {g.department_id}; "
                           "left in the department queue", model="rules")
    gid, officer_id, officer_name = g.grievance_id, officer.id, officer.display_name
    await db.rollback()
    try:
        await sm.transition(db, gid, sm.Status.ASSIGNED, sm.Actor(role="AI_SYSTEM", id="action-agent"),
                            reason=f"Auto-assigned to {officer_name} (department duty officer)",
                            updates={"assigned_to": officer_id},
                            ai=sm.AiContext(agent="action", model="rules", trace_id=trace_id))
    except sm.TransitionDenied as exc:
        return AgentResult(agent="action", action="ACTION_DENIED", record_type="grievance", record_id=gid,
                           summary=f"Assignment refused by policy: {', '.join(exc.reasons)}", model="rules",
                           rule_ids=exc.reasons)
    return AgentResult(agent="action", action="ASSIGNED_TO_DUTY_OFFICER", record_type="grievance",
                       record_id=gid, summary=f"Assigned to {officer_name}; webhook queued", model="rules")
