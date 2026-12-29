"""Extension 03: one complaint, several departments. Linked tasks under the same grievance.

Each task has a department (owner = that department's duty officer), a deadline and a status. A task may wait for
earlier tasks (e.g. road repair waits for the pipe repair); it can start only when all of them are DONE. Tasks
without a dependency run in parallel.

Transfers: a department may send its task to another department (with a reason). Every transfer is kept. If the task
comes back to a department that already had it, with no progress since it left (no start, note or finish), it is a
hand-off loop: the transfer is stopped, the task is frozen (STOPPED) and handed to the senior officer, who is alerted
and must assign it. The grievance cannot be marked resolved while a required task is not DONE.

OPA (takrar.tasks) decides who may create, work on, transfer or assign; this module only does what was allowed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.policy import service as policy
from app.core import state_machine as sm
from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Alert, Department, Grievance, GrievanceTask, StaffUser, TaskTransfer

SENIOR = "senior.officer"
OPEN_CASE = ("ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "REOPENED")
MAX_TASKS = 12


class TaskError(Exception):
    def __init__(self, status_code: int, detail: str | dict):
        super().__init__(str(detail))
        self.status_code, self.detail = status_code, detail


@dataclass
class NewTask:
    title: str
    department_id: str
    due_hours: int
    depends_on: list[int]
    required: bool = True


async def _allowed(actor: sm.Actor, action: str, g: Grievance, task: GrievanceTask | None = None) -> None:
    t = {"department_id": task.department_id, "stopped": task.status == "STOPPED"} if task else None
    d = await policy.task_action(actor.as_opa(), action, sm.ticket_for_opa(g), t)
    if d.outcome is not True:
        msg = ("This task was stopped because of a hand-off loop. A senior officer must assign it first."
               if "K-LOOP-STOPPED" in d.reasons else "You may not do this for this task.")
        raise TaskError(403, {"message": msg, "rules": d.reasons})


async def _duty_officer(db: AsyncSession, department_id: str) -> StaffUser | None:
    return await db.scalar(select(StaffUser).where(StaffUser.department_id == department_id,
                                                   StaffUser.role == "OFFICER", StaffUser.is_active.is_(True))
                           .order_by(StaffUser.username).limit(1))


async def _senior(db: AsyncSession) -> StaffUser | None:
    return await db.scalar(select(StaffUser).where(StaffUser.username == SENIOR, StaffUser.is_active.is_(True)))


async def _case(db: AsyncSession, gid: str, lock: bool = False) -> Grievance:
    q = select(Grievance).where(Grievance.grievance_id == gid)
    g = await db.scalar(q.with_for_update() if lock else q)
    if g is None:
        raise TaskError(404, "Not found")
    return g


async def _task(db: AsyncSession, task_id: int) -> tuple[GrievanceTask, Grievance]:
    t = await db.scalar(select(GrievanceTask).where(GrievanceTask.id == task_id).with_for_update()
                        .execution_options(populate_existing=True))
    if t is None:
        raise TaskError(404, "Task not found")
    return t, await _case(db, t.grievance_id)


def state(task: GrievanceTask, done_numbers: set[int]) -> tuple[str, list[int]]:
    """Pure rule (unit-tested): READY / WAITING (with the task numbers it waits for) / IN_PROGRESS / DONE / STOPPED."""
    if task.status != "OPEN":
        return task.status, []
    waiting = [n for n in task.depends_on if n not in done_numbers]
    return ("WAITING", waiting) if waiting else ("READY", [])


def is_loop(start_department: str, transfers: list[TaskTransfer], to_department: str,
            progress_at: datetime | None) -> bool:
    """Pure rule (unit-tested): the task goes back to a department that already held it, and nothing happened on it
    since it left that department (no start, note or finish)."""
    held = [(start_department, None)]  # (department, when it left)
    for tr in transfers:
        if tr.kind in ("TRANSFER", "ASSIGNED"):
            held[-1] = (held[-1][0], tr.at)
            held.append((tr.to_department, None))
    left_at = [left for dept, left in held if dept == to_department and left is not None]
    if not left_at:
        return False
    last_left = max(left_at)
    return progress_at is None or progress_at <= last_left


async def create(db: AsyncSession, gid: str, actor: sm.Actor, items: list[NewTask]) -> list[GrievanceTask]:
    now = await business_now(db)
    async with UnitOfWork(db) as uow:
        g = await _case(db, gid, lock=True)
        await _allowed(actor, "create", g)
        if g.status not in OPEN_CASE:
            raise TaskError(409, "Tasks can be added only while the complaint is open.")
        have = await db.scalar(select(func.coalesce(func.max(GrievanceTask.task_no), 0))
                               .where(GrievanceTask.grievance_id == gid)) or 0
        if have + len(items) > MAX_TASKS:
            raise TaskError(422, f"At most {MAX_TASKS} tasks per complaint.")
        made: list[GrievanceTask] = []
        for i, item in enumerate(items):
            number = have + i + 1
            if await db.get(Department, item.department_id) is None:
                raise TaskError(422, f"Unknown department {item.department_id}")
            # a task may wait only for EARLIER tasks of the same complaint, so the dependencies can never loop
            if any(not 1 <= n < number for n in item.depends_on):
                raise TaskError(422, f"Task {number} may only wait for earlier tasks (1..{number - 1}).")
            owner = await _duty_officer(db, item.department_id)
            t = GrievanceTask(grievance_id=gid, task_no=number, title=item.title.strip()[:200],
                              department_id=item.department_id, owner_id=owner.id if owner else None,
                              due_at=now + timedelta(hours=item.due_hours), status="OPEN",
                              depends_on=sorted(set(item.depends_on)), required=item.required, notes=[])
            db.add(t)
            made.append(t)
        await db.flush()
        await uow.audit(actor_type="HUMAN", actor_id=actor.id, action="TASKS_CREATED", record_type="grievance",
                        record_id=gid, summary="; ".join(
                            f"Task {t.task_no} {t.department_id}: {t.title}"
                            + (f" (waits for {', '.join(map(str, t.depends_on))})" if t.depends_on else "")
                            for t in made))
    return made


async def _done_numbers(db: AsyncSession, gid: str) -> set[int]:
    return set((await db.scalars(select(GrievanceTask.task_no).where(GrievanceTask.grievance_id == gid,
                                                                     GrievanceTask.status == "DONE"))).all())


async def work(db: AsyncSession, task_id: int, actor: sm.Actor, action: str, note: str | None = None) -> GrievanceTask:
    """action: start | done | note."""
    now = await business_now(db)
    async with UnitOfWork(db) as uow:
        t, g = await _task(db, task_id)
        await _allowed(actor, "work", g, t)
        if action == "start":
            if t.status != "OPEN":
                raise TaskError(409, f"Task {t.task_no} is {t.status}, it cannot be started.")
            current, waiting = state(t, await _done_numbers(db, t.grievance_id))
            if current == "WAITING":
                raise TaskError(409, {"message": f"Task {t.task_no} must wait for task(s) "
                                                 f"{', '.join(map(str, waiting))} to be finished first.",
                                      "rules": ["K-MUST-WAIT"], "waiting_for": waiting})
            t.status = "IN_PROGRESS"
        elif action == "done":
            if t.status not in ("OPEN", "IN_PROGRESS"):
                raise TaskError(409, f"Task {t.task_no} is {t.status}.")
            if state(t, await _done_numbers(db, t.grievance_id))[0] == "WAITING":
                raise TaskError(409, {"message": f"Task {t.task_no} is still waiting for earlier tasks.",
                                      "rules": ["K-MUST-WAIT"]})
            t.status, t.done_at = "DONE", now
        elif action != "note":
            raise TaskError(422, "Unknown action")
        if note:
            t.notes = [*t.notes, {"at": now.isoformat(), "by": actor.id, "text": note.strip()[:500]}]
        t.progress_at, t.version = now, t.version + 1
        await uow.audit(actor_type="HUMAN", actor_id=actor.id, action=f"TASK_{action.upper()}",
                        record_type="grievance", record_id=t.grievance_id,
                        summary=f"Task {t.task_no} ({t.department_id}) {action}" + (": note added" if note else ""))
    return t


async def transfer(db: AsyncSession, task_id: int, actor: sm.Actor, to_department: str, reason: str) -> dict:
    now = await business_now(db)
    async with UnitOfWork(db) as uow:
        t, g = await _task(db, task_id)
        await _allowed(actor, "transfer", g, t)
        if t.status == "DONE":
            raise TaskError(409, "A finished task cannot be transferred.")
        if to_department == t.department_id:
            raise TaskError(422, "The task is already with this department.")
        if await db.get(Department, to_department) is None:
            raise TaskError(422, f"Unknown department {to_department}")
        history = (await db.scalars(select(TaskTransfer).where(TaskTransfer.task_id == t.id)
                                    .order_by(TaskTransfer.id))).all()
        first = history[0].from_department if history else t.department_id
        if is_loop(first or t.department_id, list(history), to_department, t.progress_at):
            senior = await _senior(db)
            db.add(TaskTransfer(task_id=t.id, kind="LOOP_STOPPED", from_department=t.department_id,
                                to_department=to_department, actor_id=actor.id, reason=reason.strip()[:500], at=now))
            t.status, t.owner_id, t.version = "STOPPED", senior.id if senior else None, t.version + 1
            t.stopped_reason = (f"Hand-off loop: sent back to {to_department} without progress. Transfers stopped; "
                                f"the senior officer takes responsibility.")
            await db.execute(insert(Alert).values(
                grievance_id=g.grievance_id, kind="HANDOFF_LOOP", level=t.task_no,
                audience="SENSITIVE_OFFICER" if g.sensitive else "LEADS", department_id=g.department_id,
                message=(f"{g.grievance_id} task {t.task_no}: departments {t.department_id} and {to_department} keep "
                         "returning it without progress. Transfers stopped; please assign it."
                         if not g.sensitive else f"Sensitive ticket {g.grievance_id}: a task hand-off loop was "
                                                 "stopped. Please assign it."),
                district_id=g.district_id).on_conflict_do_nothing(constraint="uq_alert_once"))
            await uow.audit(actor_type="SYSTEM", actor_id="tasks", action="HANDOFF_LOOP_STOPPED",
                            record_type="grievance", record_id=g.grievance_id,
                            summary=f"Task {t.task_no}: transfer {t.department_id} -> {to_department} refused "
                                    "(it came back without progress). Task frozen and given to the senior officer.")
            return {"loop_stopped": True, "task": t}
        owner = await _duty_officer(db, to_department)
        db.add(TaskTransfer(task_id=t.id, kind="TRANSFER", from_department=t.department_id,
                            to_department=to_department, actor_id=actor.id, reason=reason.strip()[:500], at=now))
        t.department_id, t.owner_id, t.version = to_department, owner.id if owner else None, t.version + 1
        if t.status == "IN_PROGRESS":
            t.status = "OPEN"  # the new department starts it itself
        await uow.audit(actor_type="HUMAN", actor_id=actor.id, action="TASK_TRANSFERRED", record_type="grievance",
                        record_id=g.grievance_id,
                        summary=f"Task {t.task_no} transferred to {to_department}. Reason: {reason.strip()[:200]}")
    return {"loop_stopped": False, "task": t}


async def assign(db: AsyncSession, task_id: int, actor: sm.Actor, department_id: str, reason: str) -> GrievanceTask:
    """The senior officer settles a stopped loop: the task goes to one department and transfers are allowed again."""
    now = await business_now(db)
    async with UnitOfWork(db) as uow:
        t, g = await _task(db, task_id)
        await _allowed(actor, "assign", g, t)
        if await db.get(Department, department_id) is None:
            raise TaskError(422, f"Unknown department {department_id}")
        owner = await _duty_officer(db, department_id)
        db.add(TaskTransfer(task_id=t.id, kind="ASSIGNED", from_department=t.department_id,
                            to_department=department_id, actor_id=actor.id, reason=reason.strip()[:500], at=now))
        t.department_id, t.owner_id, t.stopped_reason = department_id, owner.id if owner else None, None
        if t.status == "STOPPED":
            t.status = "OPEN"
        t.progress_at, t.version = now, t.version + 1
        await uow.audit(actor_type="HUMAN", actor_id=actor.id, action="TASK_ASSIGNED", record_type="grievance",
                        record_id=g.grievance_id,
                        summary=f"Task {t.task_no} assigned to {department_id} by a senior officer: {reason[:200]}")
    return t


async def open_required(db: AsyncSession, gid: str) -> list[int]:
    return list((await db.scalars(select(GrievanceTask.task_no).where(
        GrievanceTask.grievance_id == gid, GrievanceTask.required.is_(True), GrievanceTask.status != "DONE")
        .order_by(GrievanceTask.task_no))).all())


async def view(db: AsyncSession, tasks: list[GrievanceTask]) -> list[dict]:
    if not tasks:
        return []
    done: dict[str, set[int]] = {}
    for t in tasks:
        done.setdefault(t.grievance_id, set())
    for gid in done:
        done[gid] = await _done_numbers(db, gid)
    ids = [t.id for t in tasks]
    transfers = (await db.scalars(select(TaskTransfer).where(TaskTransfer.task_id.in_(ids))
                                  .order_by(TaskTransfer.id))).all()
    owners = {o.id: o.display_name for o in (await db.scalars(select(StaffUser).where(
        StaffUser.id.in_([t.owner_id for t in tasks if t.owner_id])))).all()}
    depts = {d.department_id: d.department_name for d in (await db.scalars(select(Department))).all()}
    out = []
    for t in tasks:
        current, waiting = state(t, done[t.grievance_id])
        out.append({
            "id": t.id, "grievance_id": t.grievance_id, "task_no": t.task_no, "title": t.title,
            "department_id": t.department_id, "department": depts.get(t.department_id),
            "owner": owners.get(t.owner_id), "due_at": t.due_at, "status": t.status, "state": current,
            "waiting_for": waiting, "depends_on": t.depends_on, "required": t.required, "notes": t.notes,
            "stopped_reason": t.stopped_reason, "done_at": t.done_at, "version": t.version,
            "transfers": [{"kind": x.kind, "from": x.from_department, "to": x.to_department, "reason": x.reason,
                           "at": x.at} for x in transfers if x.task_id == t.id],
        })
    return out
