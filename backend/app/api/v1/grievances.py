"""Create, read and update grievances. Every change goes through the Government Core."""
import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import delete, update

from app.config import get_settings
from app.core import idempotency
from app.core import state_machine as sm
from app.core.unit_of_work import UnitOfWork
from app.database.models import Category, Citizen, Department, Grievance, IdempotencyKey
from app.dependencies import CitizenClaims, Credentials, DbSession, current_citizen, current_staff, require_roles
from app.observability import tracing
from app.schemas.grievance import (
    DraftConfirm,
    DraftIn,
    DraftOut,
    GrievanceCreate,
    GrievanceCreated,
    LinkedPart,
    OtherIssueOut,
)
from app.security import encryption, rate_limit
from app.services import confirmation_service as confirmation
from app.services import grievance_service as svc

router = APIRouter(prefix="/grievances", tags=["grievances"])
STAFF = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN")
WALK_IN_ROLES = ("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


async def _account(db, claims: dict) -> tuple[Citizen, str]:
    """The signed-in citizen and their account mobile number (a complaint always uses the account's number)."""
    citizen = await db.get(Citizen, uuid.UUID(claims["sub"]))
    if citizen is None or not citizen.password_hash:
        raise HTTPException(status_code=401, detail="Please create an account or log in to file a complaint.")
    return citizen, encryption.decrypt(citizen.mobile_enc)


async def _department_name(db, department_id: str | None) -> str | None:
    dept = await db.get(Department, department_id) if department_id else None
    return dept.department_name if dept else None


def _created(result: svc.SubmitResult, status: str, parts: list[LinkedPart] | None = None) -> GrievanceCreated:
    message = ("An officer will personally review your complaint." if status == "HUMAN_REVIEW"
               else "Complaint received. It is being sent to the responsible department now."
               if status == "SUBMITTED" else "Your complaint has been sent to the responsible department.")
    if parts:
        message += (f" Your other {'problem was' if len(parts) == 1 else 'problems were'} sent to "
                    + ", ".join(f"{p.department or 'the department'} ({p.grievance_id})" for p in parts)
                    + " as linked tickets.")
    return GrievanceCreated(
        grievance_id=result.grievance.grievance_id, status=status, status_label=svc.PUBLIC_STATUS_LABEL[status],
        tracking_link=result.tracking_link, backup_pin=result.backup_pin, message=message,
        linked_parts=parts or [],
    )


@router.post("/draft", response_model=DraftOut)
async def create_draft(body: DraftIn, request: Request, db: DbSession, citizen: CitizenClaims):
    """Step 1 for citizens (account required): the Intake agent turns their words into a draft. Nothing is saved
    as a ticket yet."""
    await _account(db, citizen)
    await rate_limit.enforce(db, f"draft:ip:{rate_limit.client_ip(request)}", get_settings().submit_limit_per_ip, 600)
    await db.rollback()
    view = await confirmation.start_draft(body.text, body.language, body.channel)
    return await draft_out(db, view)


async def draft_out(db, view: confirmation.DraftView) -> DraftOut:
    """The draft the citizen checks. Shared by typed complaints and the voice gateway."""
    category = await db.get(Category, view.draft["category_id"])
    d = view.draft
    return DraftOut(
        draft_id=view.draft_id, category_id=d["category_id"], category=category.category if category else None,
        subcategory=category.subcategory if category else None, summary=d.get("summary_en") or "",
        taluka=d.get("taluka"), locality=d.get("locality"), problem_since=d.get("problem_since"),
        missing=d.get("missing", []), urgency=d["urgency"], sentiment=d["sentiment"],
        danger_words=d.get("danger_words", []), confidence=view.confidence, ai_available=not view.fallback,
        needs_category_choice=view.needs_category_choice, needs_detail=view.needs_detail,
        similar_cases_found=len(view.similar_cases),
        other_issues=[await _other_issue_out(db, o) for o in d.get("other_issues") or []],
    )


async def _other_issue_out(db, issue: dict) -> OtherIssueOut:
    cat = await db.get(Category, issue["category_id"])
    return OtherIssueOut(category_id=issue["category_id"], category=cat.category if cat else None,
                         subcategory=cat.subcategory if cat else None, summary=issue["summary_en"],
                         department=await _department_name(db, cat.responsible_department_id if cat else None))


@router.post("/draft/{draft_id}/confirm", response_model=GrievanceCreated, status_code=201)
async def confirm_draft(draft_id: str, body: DraftConfirm, request: Request, db: DbSession, claims: CitizenClaims):
    """Step 2: the signed-in citizen confirms (or corrects) the draft. Then all agents run and OPA decides.
    The complaint uses the account's own mobile number."""
    if not (len(draft_id) == 32 and draft_id.isalnum()):
        raise HTTPException(status_code=404, detail="Draft not found")
    s = get_settings()
    account, mobile = await _account(db, claims)
    # Extension 05: the connection dropped after the complaint was saved and the device retries -> the same
    # complaint and the same reference number again (never a second ticket)
    saved = await db.get(IdempotencyKey, f"draft-confirm:{draft_id}")
    if saved is not None:
        body_saved = dict(saved.response_body or {})
        if body_saved.get("citizen") != claims["sub"]:
            raise HTTPException(status_code=409, detail="This draft was already confirmed")
        if not body_saved.get("grievance_id"):
            raise HTTPException(status_code=409, detail="Your complaint is still being saved. Please try again "
                                                        "in a few seconds.")
        body_saved.pop("citizen", None)
        return GrievanceCreated(**body_saved)
    await rate_limit.enforce(db, f"submit:ip:{rate_limit.client_ip(request)}", s.submit_limit_per_ip, 600)
    await rate_limit.enforce(db, f"submit:mobile:{account.mobile_lookup}", s.submit_limit_per_mobile, 3600)
    await db.rollback()
    edits = body.model_dump(include={"category_id", "taluka", "locality"}, exclude_none=True)
    citizen = {**body.model_dump(include={"name", "email"}), "mobile": mobile}
    try:
        result, status, parts = await confirmation.confirm_draft(db, draft_id, edits=edits, citizen=citizen,
                                                                 keep_other_issues=body.keep_other_issues,
                                                                 answers=body.answers)
    except confirmation.DraftError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except svc.ServiceError as exc:
        await db.rollback()
        async with UnitOfWork(db):  # nothing was saved: let the citizen correct it and confirm again
            await db.execute(delete(IdempotencyKey).where(IdempotencyKey.key == f"draft-confirm:{draft_id}"))
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    linked = []
    for part in parts:
        cat = await db.get(Category, part.category_id)
        linked.append(LinkedPart(grievance_id=part.grievance_id, category=cat.category if cat else None,
                                 department=await _department_name(db, part.department_id),
                                 tracking_link=part.tracking_link))
    out = _created(result, status, linked)
    async with UnitOfWork(db):  # remember the answer for a retry of this same confirmation
        await db.execute(update(IdempotencyKey).where(IdempotencyKey.key == f"draft-confirm:{draft_id}")
                         .values(response_body={**out.model_dump(mode="json"), "citizen": claims["sub"]}))
    return out


@router.post("", response_model=GrievanceCreated, status_code=201)
async def create_grievance(
    body: GrievanceCreate, request: Request, db: DbSession, creds: Credentials,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """A signed-in citizen submits a CONFIRMED complaint (account required; the account's mobile is used).

    WALK_IN (no name/mobile needed, PIN receipt) is entered by staff at the office counter, so it needs a staff login.
    """
    if body.channel == "WALK_IN":
        staff = await current_staff(creds)
        if staff.get("role") not in WALK_IN_ROLES:
            raise HTTPException(status_code=403, detail="Walk-in complaints are entered by office staff")
    else:
        _, body.mobile = await _account(db, await current_citizen(creds))
    key = idempotency.validate_key(idempotency_key)
    s = get_settings()
    await rate_limit.enforce(db, f"submit:ip:{rate_limit.client_ip(request)}", s.submit_limit_per_ip, 600)
    if body.mobile:
        try:
            lookup = encryption.lookup_hash(encryption.normalize_mobile(body.mobile))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Enter a valid 10-digit mobile number") from exc
        await rate_limit.enforce(db, f"submit:mobile:{lookup}", s.submit_limit_per_mobile, 3600)
    req_hash = idempotency.request_hash(body.model_dump())
    stored = await idempotency.lookup(db, key, "grievance.create", req_hash)
    if stored is not None:
        return stored.response_body
    await db.rollback()
    try:
        result = await confirmation.submit_queued(db, svc.SubmitInput(**body.model_dump(exclude={"consent"})))
        status = result.grievance.status  # SUBMITTED; the agents route it within seconds (priority queue)
    except svc.ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except ValueError as exc:  # e.g. invalid mobile number
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    out = _created(result, status)
    async with UnitOfWork(db):
        idempotency.remember(db, key, "grievance.create", req_hash, 201, out.model_dump())
    return out


@router.get("")
async def list_grievances(
    db: DbSession, user: Annotated[dict, Depends(STAFF)],
    status: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0,
):
    """Officer queue. What each role sees is decided by OPA (takrar.access) per ticket."""
    return await svc.list_for_staff(db, svc.staff_actor(user), status=status, limit=limit, offset=offset)


@router.get("/mine")
async def my_grievances(db: DbSession, citizen: CitizenClaims):
    """Citizen (after mobile OTP): their own complaints, status only."""
    return [await svc.public_view(db, g) for g in await svc.citizen_grievances(db, citizen["sub"])]


@router.get("/{grievance_id}")
async def get_grievance(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(STAFF)]):
    g = await db.get(Grievance, grievance_id)
    view = await svc.staff_view(db, g, svc.staff_actor(user)) if g else None
    if view is None:
        raise HTTPException(status_code=404, detail="Grievance not found")  # same answer as "not allowed"
    if view["view_level"] != "TICKET_ONLY" and g.trace_id:
        # Langfuse link (masked data). Public without login only for demo tickets.
        view["trace_url"] = await asyncio.to_thread(tracing.trace_url, g.trace_id)
        view["trace_public"] = bool(g.is_demo)
    return view


def core_errors(exc: Exception) -> HTTPException:
    """Map Core errors to HTTP. Policy denial = 403 (lock 3 of 3 for sensitive cases)."""
    if isinstance(exc, sm.TransitionDenied):
        return HTTPException(status_code=403, detail={"message": "Not allowed by policy", "rules": exc.reasons})
    if isinstance(exc, sm.VersionConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, sm.NotFound):
        return HTTPException(status_code=404, detail="Grievance not found")
    if isinstance(exc, svc.ServiceError):
        return HTTPException(status_code=exc.status_code, detail=exc.detail)
    raise exc
