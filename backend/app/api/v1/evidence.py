"""Extension 04: repair photos, their checks and the human review queue.

POST /evidence/cases/{id}            add a BEFORE / AFTER photo (base64 in JSON, max 6 MB); AFTER is checked at once
GET  /evidence/cases/{id}            photos (no image data) and checks of one complaint
GET  /evidence/photos/{photo}/image  the cleaned JPEG (no EXIF / GPS), for staff who may open the case
POST /evidence/cases/{id}/check      check the latest AFTER photo again (e.g. after a new BEFORE photo)
GET  /evidence/review                doubtful evidence waiting for a person (supervisor)
POST /evidence/checks/{check}/review ACCEPTED / MORE_EVIDENCE / REJECTED
"""
from __future__ import annotations

import base64
import binascii
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.agents.policy import service as access_policy
from app.core import state_machine as sm
from app.database.models import EvidenceCheck, EvidencePhoto, Grievance
from app.dependencies import DbSession, require_roles
from app.evidence import images
from app.evidence import service as evidence
from app.services import grievance_service as svc

router = APIRouter(prefix="/evidence", tags=["evidence"])
CASEWORK = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


class PhotoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["BEFORE", "AFTER"]
    image_base64: str = Field(min_length=100, max_length=(images.MAX_BYTES * 4) // 3 + 16)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["ACCEPTED", "MORE_EVIDENCE", "REJECTED"]
    note: str | None = Field(default=None, max_length=500)


async def _case(db, gid: str, user: dict, *, content: bool = True) -> Grievance:
    """The case, if this staff member may see its content (photos can show the place and people)."""
    g = await db.get(Grievance, gid)
    if g is None:
        raise HTTPException(404, "Not found")
    view = await access_policy.view_level(svc.staff_actor(user).as_opa(), sm.ticket_for_opa(g))
    allowed = ("FULL", "MASKED_IDENTITY") if content else ("FULL", "MASKED_IDENTITY", "TICKET_ONLY")
    if view.outcome not in allowed:
        raise HTTPException(404, "Not found")
    return g


def _photo_out(p: EvidencePhoto) -> dict:
    return {"id": p.id, "kind": p.kind, "uploaded_at": p.uploaded_at, "width": p.width, "height": p.height,
            "taken_at": p.taken_at, "has_gps": p.gps_lat is not None, "had_exif": p.had_exif, "unclear": p.unclear}


@router.post("/cases/{grievance_id}", status_code=201)
async def add_photo(grievance_id: str, body: PhotoIn, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    await _case(db, grievance_id, user)
    try:
        data = base64.b64decode(body.image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(422, "The photo data is not valid base64.") from exc
    try:
        photo, check = await evidence.upload(db, grievance_id, body.kind, data, user["sub"])
    except images.BadImage as exc:
        raise HTTPException(422, str(exc)) from exc
    except evidence.EvidenceError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    return {"photo": _photo_out(photo), "check": check}


@router.get("/cases/{grievance_id}")
async def case_evidence(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    g = await _case(db, grievance_id, user)
    photos = (await db.scalars(select(EvidencePhoto).where(EvidencePhoto.grievance_id == grievance_id)
                               .order_by(EvidencePhoto.id))).all()
    rows = (await db.scalars(select(EvidenceCheck).where(EvidenceCheck.grievance_id == grievance_id)
                             .order_by(EvidenceCheck.id.desc()))).all()
    return {"evidence_mode": g.evidence_mode, "photos": [_photo_out(p) for p in photos],
            "checks": [evidence.check_out(c) for c in rows],
            "blockers": await evidence.resolve_blockers(db, grievance_id)}


@router.get("/photos/{photo_id}/image")
async def photo_image(photo_id: int, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    p = await db.get(EvidencePhoto, photo_id)
    if p is None:
        raise HTTPException(404, "Not found")
    await _case(db, p.grievance_id, user)
    return Response(evidence.image_bytes(p), media_type="image/jpeg",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/cases/{grievance_id}/check")
async def check_again(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(CASEWORK)]):
    await _case(db, grievance_id, user)
    after = await db.scalar(select(EvidencePhoto.id).where(EvidencePhoto.grievance_id == grievance_id,
                                                           EvidencePhoto.kind == "AFTER")
                            .order_by(EvidencePhoto.id.desc()).limit(1))
    if after is None:
        raise HTTPException(409, "Add an after photo first.")
    return await evidence.assess(db, grievance_id, after)


@router.get("/review")
async def review_queue(db: DbSession, user: Annotated[dict, Depends(require_roles("SUPERVISOR"))]):
    rows = (await db.scalars(select(EvidenceCheck).where(EvidenceCheck.review_status == "PENDING")
                             .order_by(EvidenceCheck.id).limit(200))).all()
    return [evidence.check_out(c) for c in rows]


@router.post("/checks/{check_id}/review")
async def review(check_id: int, body: ReviewIn, db: DbSession,
                 user: Annotated[dict, Depends(require_roles("SUPERVISOR"))]):
    try:
        return await evidence.review(db, check_id, body.decision, body.note, user["sub"])
    except evidence.EvidenceError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
