"""Extension 03: linked tasks under one grievance (several departments), transfers and hand-off loops.

GET  /tasks/cases/{id}      the tasks of one complaint: who has each, deadline, can start now / must wait, history
POST /tasks/cases/{id}      add tasks (supervisor or the officer who owns the case; OPA takrar.tasks decides)
GET  /tasks/mine            tasks for my department (officer), stopped loops + tasks I hold (supervisor / senior)
POST /tasks/{task}/start | /done | /note | /transfer | /assign
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select

from app.agents.policy import service as access_policy
from app.core import state_machine as sm
from app.database.models import Grievance, GrievanceTask
from app.dependencies import DbSession, require_roles
from app.linked_tasks import service as tasks
from app.services import grievance_service as svc

router = APIRouter(prefix="/tasks", tags=["tasks"])
CASEWORK = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=200)
    department_id: str = Field(pattern=r"^D\d{3}$")
    due_hours: int = Field(ge=1, le=24 * 60)
    depends_on: list[int] = Field(default_factory=list, max_length=11)
    required: bool = True


class TasksIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tasks: list[TaskIn] = Field(min_length=1, max_length=tasks.MAX_TASKS)


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str | None = Field(default=None, max_length=500)


class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    to_department_id: str = Field(pattern=r"^D\d{3}$")
    reason: str = Field(min_length=3, max_length=500)


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    department_id: str = Field(pattern=r"^D\d{3}$")
    reason: str = Field(min_length=3, max_length=500)


def _err(exc: tasks.TaskError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.detail)


async def _may_see(db, user: dict, g: Grievance) -> bool:
    """Staff who may open the case, or an officer whose department holds one of its tasks (task details only)."""
    view = await access_policy.view_level(svc.staff_actor(user).as_opa(), sm.ticket_for_opa(g))
    if view.outcome in ("FULL", "MASKED_IDENTITY", "TICKET_ONLY"):
        return True
    if user["role"] == "OFFICER" and not g.sensitive:
        return bool(await db.scalar(select(GrievanceTask.id).where(
            GrievanceTask.grievance_id == g.grievance_id, GrievanceTask.department_id == user.get("dept")).limit(1)))
    return False


@router.get("/cases/{grievance_id}")
async def case_tasks(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    g = await db.get(Grievance, grievance_id)
    if g is None or not await _may_see(db, user, g):
        raise HTTPException(404, "Not found")
    rows = (await db.scalars(select(GrievanceTask).where(GrievanceTask.grievance_id == grievance_id)
                             .order_by(GrievanceTask.task_no))).all()
    may_add = await access_policy.task_action(svc.staff_actor(user).as_opa(), "create", sm.ticket_for_opa(g))
    return {"grievance_id": grievance_id, "status": g.status, "tasks": await tasks.view(db, list(rows)),
            "open_required": await tasks.open_required(db, grievance_id), "can_add": may_add.outcome is True}


@router.post("/cases/{grievance_id}", status_code=201)
async def add_tasks(grievance_id: str, body: TasksIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    items = [tasks.NewTask(title=t.title, department_id=t.department_id, due_hours=t.due_hours,
                           depends_on=t.depends_on, required=t.required) for t in body.tasks]
    try:
        made = await tasks.create(db, grievance_id, svc.staff_actor(user), items)
    except tasks.TaskError as exc:
        raise _err(exc) from exc
    return await tasks.view(db, made)


@router.get("/mine")
async def my_tasks(db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    q = select(GrievanceTask).join(Grievance, Grievance.grievance_id == GrievanceTask.grievance_id)
    if user["role"] == "OFFICER":
        q = q.where(GrievanceTask.department_id == user.get("dept"), Grievance.sensitive.is_(False))
    elif user["role"] == "SENSITIVE_OFFICER":
        q = q.where(Grievance.sensitive.is_(True))
    else:
        q = q.where(or_(GrievanceTask.status == "STOPPED", GrievanceTask.owner_id == uuid.UUID(user["sub"])))
    rows = (await db.scalars(q.where(GrievanceTask.status != "DONE")
                             .order_by(GrievanceTask.due_at).limit(200))).all()
    return await tasks.view(db, list(rows))


async def _work(db, task_id: int, user: dict, action: str, note: str | None):
    try:
        t = await tasks.work(db, task_id, svc.staff_actor(user), action, note)
    except tasks.TaskError as exc:
        raise _err(exc) from exc
    return (await tasks.view(db, [t]))[0]


@router.post("/{task_id}/start")
async def start(task_id: int, body: NoteIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    return await _work(db, task_id, user, "start", body.note)


@router.post("/{task_id}/done")
async def done(task_id: int, body: NoteIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    return await _work(db, task_id, user, "done", body.note)


@router.post("/{task_id}/note")
async def note(task_id: int, body: NoteIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    if not body.note:
        raise HTTPException(422, "Write a note")
    return await _work(db, task_id, user, "note", body.note)


@router.post("/{task_id}/transfer")
async def transfer(task_id: int, body: TransferIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    try:
        out = await tasks.transfer(db, task_id, svc.staff_actor(user), body.to_department_id, body.reason)
    except tasks.TaskError as exc:
        raise _err(exc) from exc
    return {"loop_stopped": out["loop_stopped"], "task": (await tasks.view(db, [out["task"]]))[0]}


@router.post("/{task_id}/assign")
async def assign(task_id: int, body: AssignIn, db: DbSession,
                 user: Annotated[dict, Depends(require_roles("SUPERVISOR"))]):
    try:
        t = await tasks.assign(db, task_id, svc.staff_actor(user), body.department_id, body.reason)
    except tasks.TaskError as exc:
        raise _err(exc) from exc
    return (await tasks.view(db, [t]))[0]
