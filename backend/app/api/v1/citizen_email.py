"""Optional citizen e-mail (plan section 12: "optional email checked with a code before use").

Feature flag 'citizen_email_verification' (default OFF). The citizen must be logged in with the mobile OTP
token. The e-mail is stored encrypted and is used for nothing until the 6-digit code sent to it is confirmed
(5-minute expiry, 5 tries, stored hashed and bound to this citizen and this exact address).
"""
from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from app.config import get_settings
from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Citizen, OtpChallenge
from app.dependencies import CitizenClaims, DbSession
from app.security import encryption, otp, rate_limit
from app.services.feature_flags import require_feature
from app.services.grievance_service import _secret_payload

router = APIRouter(prefix="/auth/citizen/email", tags=["citizen e-mail (optional)"],
                   dependencies=[require_feature("citizen_email_verification")])


class EmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^\d{6}$")


def _binding(citizen: Citizen, email: str) -> str:
    return f"{citizen.mobile_lookup}:email:{email}"


async def _citizen(db, claims: dict) -> Citizen:
    citizen = await db.get(Citizen, uuid.UUID(claims["sub"]))
    if citizen is None:
        raise HTTPException(status_code=404, detail="Not found")
    return citizen


@router.post("", status_code=202)
async def add_email(body: EmailIn, claims: CitizenClaims, request: Request, db: DbSession):
    citizen = await _citizen(db, claims)
    await rate_limit.enforce(db, f"email:citizen:{citizen.id}", 3, 900)
    await rate_limit.enforce(db, f"email:ip:{rate_limit.client_ip(request)}", 10, 900)
    email = body.email.strip().lower()
    code = otp.new_code()
    async with UnitOfWork(db) as uow:
        citizen = await db.get(Citizen, citizen.id, with_for_update=True, populate_existing=True)
        citizen.email_enc, citizen.email_verified = encryption.encrypt(email), False
        await db.execute(update(OtpChallenge).where(OtpChallenge.mobile_lookup == citizen.mobile_lookup,
                                                    OtpChallenge.purpose == "EMAIL_VERIFY",
                                                    OtpChallenge.consumed_at.is_(None)).values(consumed_at=utc_now()))
        db.add(OtpChallenge(mobile_lookup=citizen.mobile_lookup, purpose="EMAIL_VERIFY",
                            code_hash=otp.hash_code(code, _binding(citizen, email)),
                            expires_at=utc_now() + timedelta(minutes=get_settings().otp_minutes)))
        uow.outbox("notify.email", f"citizen:{citizen.id}",
                   {"citizen_id": str(citizen.id), "language": citizen.preferred_language,
                    "values_enc": _secret_payload({"code": code})}, idempotency_key=f"email:{uuid.uuid4().hex}")
        await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id), action="CITIZEN_EMAIL_ADDED",
                        record_type="citizen", record_id=str(citizen.id),
                        summary="E-mail added (unverified); check code sent")
    return {"status": "code sent", "verified": False}


@router.post("/verify")
async def verify_email(body: CodeIn, claims: CitizenClaims, db: DbSession):
    s = get_settings()
    citizen = await _citizen(db, claims)
    if not citizen.email_enc:
        raise HTTPException(status_code=409, detail="Add an e-mail first")
    email = encryption.decrypt(citizen.email_enc)
    ok = False
    async with UnitOfWork(db) as uow:
        ch = await db.scalar(select(OtpChallenge).where(
            OtpChallenge.mobile_lookup == citizen.mobile_lookup, OtpChallenge.purpose == "EMAIL_VERIFY",
            OtpChallenge.consumed_at.is_(None)).order_by(OtpChallenge.id.desc()).limit(1).with_for_update())
        if ch is not None and ch.expires_at > utc_now() and ch.attempts < s.otp_max_attempts:
            if otp.codes_match(ch.code_hash, body.code, _binding(citizen, email)):
                ch.consumed_at = utc_now()
                fresh = await db.get(Citizen, citizen.id, with_for_update=True, populate_existing=True)
                fresh.email_verified = True
                ok = True
                await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id), action="CITIZEN_EMAIL_VERIFIED",
                                record_type="citizen", record_id=str(citizen.id), summary="E-mail verified by code")
            else:
                ch.attempts += 1
                if ch.attempts >= s.otp_max_attempts:
                    ch.consumed_at = utc_now()
    if not ok:
        raise HTTPException(status_code=422, detail="Code is wrong or expired. Request a new code.")
    return {"verified": True}
