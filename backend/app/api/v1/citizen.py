"""The logged-in citizen's own details (citizen dashboard -> My details). Only with their own citizen token."""
import uuid

from fastapi import APIRouter, HTTPException

from app.database.models import Citizen
from app.dependencies import CitizenClaims, DbSession
from app.schemas.auth import CitizenDetailsIn, CitizenMeOut
from app.security import auth, encryption

router = APIRouter(prefix="/citizen", tags=["citizen account"])


def _me(c: Citizen) -> CitizenMeOut:
    mobile = encryption.decrypt(c.mobile_enc)
    return CitizenMeOut(username=c.username, email=encryption.decrypt(c.email_enc) if c.email_enc else None,
                        name=encryption.decrypt(c.name_enc) if c.name_enc else "",
                        mobile=encryption.mask_mobile(mobile),
                        age=c.age, gender=encryption.decrypt(c.gender_enc) if c.gender_enc else None,
                        language=c.preferred_language, registered=c.registered_at is not None,
                        needs_details=auth.needs_details(c), full_mobile=mobile)


@router.get("/me", response_model=CitizenMeOut)
async def my_details(db: DbSession, citizen: CitizenClaims):
    c = await db.get(Citizen, uuid.UUID(citizen["sub"]))
    if c is None:
        raise HTTPException(status_code=401, detail="Please log in again.")
    return _me(c)


@router.patch("/me", response_model=CitizenMeOut)
async def update_my_details(body: CitizenDetailsIn, db: DbSession, citizen: CitizenClaims):
    try:
        c = await auth.update_citizen_details(db, citizen["sub"], body.name, body.age, body.gender, body.language,
                                              body.email)
    except auth.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return _me(c)
