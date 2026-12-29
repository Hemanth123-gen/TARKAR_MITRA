"""Officer login, 2-step code, refresh, logout; citizen sign-up, login (code once), 30-day session."""

from fastapi import APIRouter, Cookie, HTTPException, Request, Response

from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.dependencies import DbSession, StaffUserClaims
from app.schemas.auth import (
    CitizenLoginOut,
    CitizenPasswordLoginIn,
    CitizenSignupIn,
    CodeIn,
    LoginIn,
    LoginStep,
    StepTokenIn,
    TokenOut,
)
from app.security import auth, rate_limit, tokens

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
async def login(body: LoginIn, request: Request, response: Response, db: DbSession):
    await rate_limit.enforce(db, f"login:ip:{rate_limit.client_ip(request)}", 20, 600)
    await rate_limit.enforce(db, f"login:user:{body.username.lower()}", 10, 600)
    try:
        step, token, pair = await auth.password_step(db, body.username, body.password, body.portal)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    if pair is not None:  # 2-step code switched off: signed in now (refresh cookie set like after the code)
        out = _tokens_out(response, pair)
        return LoginStep(next_step=step, access_token=out.access_token, expires_in=out.expires_in)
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


CITIZEN_COOKIE = "tm_citizen"
CITIZEN_COOKIE_PATH = "/api/v1/auth/citizen"


def _citizen_out(response: Response, pair: auth.CitizenSessionPair, needs_details: bool = False) -> CitizenLoginOut:
    """Citizen token in the body; the 30-day 'stay logged in' token only in an httpOnly cookie (time left)."""
    left = max(0, int((pair.refresh_expires_at - utc_now()).total_seconds()))
    response.set_cookie(CITIZEN_COOKIE, pair.refresh_token, httponly=True, secure=True, samesite="strict",
                        path=CITIZEN_COOKIE_PATH, max_age=left)
    return CitizenLoginOut(access_token=pair.access_token, expires_in=pair.expires_in, needs_details=needs_details)


@router.post("/citizen/signup", response_model=CitizenLoginOut, status_code=201)
async def citizen_signup(body: CitizenSignupIn, request: Request, response: Response, db: DbSession):
    """New account: username + mobile + e-mail + password (twice). Signed in at once (30-day cookie)."""
    await rate_limit.enforce(db, f"signup:ip:{rate_limit.client_ip(request)}", 10, 900)
    try:
        citizen = await auth.signup_citizen(db, body.username, body.mobile, body.email, body.password,
                                            body.confirm_password, body.language)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid 10-digit mobile number") from exc
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    async with UnitOfWork(db):
        pair = await auth.start_citizen_session(db, citizen)
    return _citizen_out(response, pair)


@router.post("/citizen/login", response_model=CitizenLoginOut)
async def citizen_login(body: CitizenPasswordLoginIn, request: Request, response: Response, db: DbSession):
    """Username + password + mobile number: all three must match the account."""
    await rate_limit.enforce(db, f"clogin:ip:{rate_limit.client_ip(request)}", 20, 600)
    await rate_limit.enforce(db, f"clogin:user:{body.username.strip().lower()}", 10, 600)
    try:
        citizen = await auth.login_citizen(db, body.username, body.mobile, body.password)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    async with UnitOfWork(db):
        pair = await auth.start_citizen_session(db, citizen)
    return _citizen_out(response, pair)


@router.post("/citizen/refresh", response_model=CitizenLoginOut)
async def citizen_refresh(response: Response, db: DbSession, tm_citizen: str | None = Cookie(default=None)):
    """A new 30-minute citizen token from the 'stay logged in' cookie (same end date: 30 days after the code)."""
    if not tm_citizen:
        raise HTTPException(status_code=401, detail="Please log in again.")
    try:
        pair = await auth.refresh_citizen(db, tm_citizen)
    except auth.AuthError as exc:
        response.delete_cookie(CITIZEN_COOKIE, path=CITIZEN_COOKIE_PATH)
        raise _auth_http(exc) from exc
    return _citizen_out(response, pair)


@router.post("/citizen/logout", status_code=204)
async def citizen_logout(response: Response, db: DbSession, tm_citizen: str | None = Cookie(default=None)):
    if tm_citizen:
        await auth.logout_citizen(db, tm_citizen)
    response.delete_cookie(CITIZEN_COOKIE, path=CITIZEN_COOKIE_PATH)
