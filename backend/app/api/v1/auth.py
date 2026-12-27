"""Officer login, 2-step code, refresh, logout; citizen mobile OTP request and verify."""
import uuid

from fastapi import APIRouter, Cookie, HTTPException, Request, Response

from app.config import get_settings
from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.dependencies import DbSession, StaffUserClaims
from app.schemas.auth import CodeIn, LoginIn, LoginStep, MobileCodeIn, MobileIn, StepTokenIn, TokenOut
from app.security import auth, encryption, rate_limit, tokens
from app.services.grievance_service import queue_citizen_message

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE = "tm_refresh"


def _set_refresh_cookie(response: Response, pair: auth.TokenPair) -> None:
    # The cookie lives only as long as the login it belongs to (absolute 7 days from sign-in).
    left = max(0, int((pair.refresh_expires_at - utc_now()).total_seconds()))
    response.set_cookie(REFRESH_COOKIE, pair.refresh_token, httponly=True, secure=True, samesite="strict",
                        path="/api/v1/auth", max_age=left)


def _tokens_out(response: Response, pair: auth.TokenPair) -> TokenOut:
    _set_refresh_cookie(response, pair)  # refresh token never visible to page scripts
    return TokenOut(access_token=pair.access_token, expires_in=pair.expires_in)


def _auth_http(exc: auth.AuthError | tokens.TokenError) -> HTTPException:
    if isinstance(exc, auth.AuthError):
        return HTTPException(status_code=exc.status_code, detail=exc.detail)
    return HTTPException(status_code=401, detail="Step expired. Please sign in again.")


@router.post("/login", response_model=LoginStep)
async def login(body: LoginIn, request: Request, db: DbSession):
    await rate_limit.enforce(db, f"login:ip:{rate_limit.client_ip(request)}", 20, 600)
    await rate_limit.enforce(db, f"login:user:{body.username.lower()}", 10, 600)
    try:
        step, token = await auth.password_step(db, body.username, body.password)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    return LoginStep(next_step=step, step_token=token)


@router.post("/login/totp", response_model=TokenOut)
async def login_totp(body: CodeIn, request: Request, response: Response, db: DbSession):
    await rate_limit.enforce(db, f"totp:ip:{rate_limit.client_ip(request)}", 20, 600)
    try:
        return _tokens_out(response, await auth.totp_step(db, body.step_token, body.code))
    except (auth.AuthError, tokens.TokenError) as exc:
        raise _auth_http(exc) from exc


@router.post("/totp/setup")
async def totp_setup(body: StepTokenIn, db: DbSession):
    """First login only: returns the authenticator link (show it as a QR code)."""
    try:
        return await auth.totp_setup(db, body.step_token)
    except (auth.AuthError, tokens.TokenError) as exc:
        raise _auth_http(exc) from exc


@router.post("/totp/confirm", response_model=TokenOut)
async def totp_confirm(body: CodeIn, response: Response, db: DbSession):
    try:
        return _tokens_out(response, await auth.totp_confirm(db, body.step_token, body.code))
    except (auth.AuthError, tokens.TokenError) as exc:
        raise _auth_http(exc) from exc


@router.post("/refresh", response_model=TokenOut)
async def refresh(response: Response, db: DbSession, tm_refresh: str | None = Cookie(None)):
    if not tm_refresh:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    try:
        return _tokens_out(response, await auth.refresh(db, tm_refresh))
    except auth.AuthError as exc:
        response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
        raise _auth_http(exc) from exc


@router.post("/logout", status_code=204)
async def logout(response: Response, db: DbSession, tm_refresh: str | None = Cookie(None)):
    if tm_refresh:
        await auth.logout(db, tm_refresh)
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")


@router.get("/me")
async def me(user: StaffUserClaims):
    return {"id": user["sub"], "role": user["role"], "department_id": user.get("dept")}


SAME_ANSWER = {"message": "If this mobile number has complaints with us, a code has been sent."}


@router.post("/citizen/otp/request", status_code=202)
async def citizen_otp_request(body: MobileIn, request: Request, db: DbSession):
    try:
        lookup = encryption.lookup_hash(encryption.normalize_mobile(body.mobile))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid 10-digit mobile number") from exc
    await rate_limit.enforce(db, f"otp:ip:{rate_limit.client_ip(request)}", 10, 900)
    await rate_limit.enforce(db, f"otp:mobile:{lookup}", 3, 900)
    async with UnitOfWork(db) as uow:
        citizen, code, _ = await auth.request_citizen_otp(db, body.mobile)
        if citizen is not None:
            queue_citizen_message(uow, citizen_id=citizen.id, grievance_id=f"citizen:{citizen.id}",
                                  template="otp", language=citizen.preferred_language, values={"code": code},
                                  key=f"otp:{uuid.uuid4().hex}")
    return SAME_ANSWER  # same answer for known and unknown numbers


@router.post("/citizen/otp/verify", response_model=TokenOut)
async def citizen_otp_verify(body: MobileCodeIn, request: Request, db: DbSession):
    await rate_limit.enforce(db, f"otpv:ip:{rate_limit.client_ip(request)}", 20, 900)
    try:
        token = await auth.verify_citizen_otp(db, body.mobile, body.code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid 10-digit mobile number") from exc
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    return TokenOut(access_token=token, expires_in=get_settings().citizen_token_minutes * 60)
