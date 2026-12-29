"""Officer/admin authentication (password + 2-step code) and citizen mobile OTP.

Staff:   password (Argon2id) -> 2-step code (TOTP) -> 15-min EdDSA access token + rotating refresh token.
         5 wrong passwords -> locked 15 minutes. First login must set up the authenticator app.
Citizen: account optional. Mobile -> 6-digit OTP (5 min, 5 tries) once -> new number: sign up (name, age 18+,
         gender, language); known number: logged in. Stays logged in on that phone for 30 days (rotating httpOnly
         cookie, absolute end) with 30-min citizen tokens. Every valid number gets a code (no account guessing).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Citizen, CitizenSession, OtpChallenge, RefreshToken, StaffUser
from app.security import encryption, otp, passwords, tokens, totp


class AuthError(Exception):
    """Generic on purpose: never tells an attacker which part was wrong."""

    def __init__(self, detail: str = "Login failed", status_code: int = 401):
        super().__init__(detail)
        self.detail, self.status_code = detail, status_code


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    refresh_expires_at: datetime  # end of this login: fixed at sign-in, never pushed later by rotation


# ---------------- staff ----------------
async def _audit(uow: UnitOfWork, action: str, record_id: str, summary: str, actor_type="HUMAN") -> None:
    await uow.audit(actor_type=actor_type, actor_id=record_id, action=action, record_type="staff_user",
                    record_id=record_id, summary=summary)


async def password_step(db: AsyncSession, username: str, password: str) -> tuple[str, str]:
    """Return (next_step, short-lived token). next_step is 'totp' or 'enroll'."""
    s = get_settings()
    async with UnitOfWork(db) as uow:
        user = await db.scalar(select(StaffUser).where(StaffUser.username == username.strip().lower())
                               .with_for_update())
        ok = passwords.verify_secret(user.password_hash if user else None, password)  # same time either way
        if user is None or not user.is_active:
            raise AuthError()
        if user.locked_until and user.locked_until > utc_now():
            raise AuthError("Account temporarily locked. Try again later.", 423)
        if not ok:
            user.failed_logins += 1
            if user.failed_logins >= s.login_max_failures:
                user.locked_until = utc_now() + timedelta(minutes=s.lockout_minutes)
                user.failed_logins = 0
                await _audit(uow, "LOGIN_LOCKED", str(user.id), f"Locked after {s.login_max_failures} failed passwords")
            else:
                await _audit(uow, "LOGIN_FAILED", str(user.id), "Wrong password")
            failed = True
        else:
            failed = False
            if passwords.needs_rehash(user.password_hash):
                user.password_hash = passwords.hash_secret(password)
    if failed:
        raise AuthError()
    step = "totp" if user.totp_enabled else "enroll"
    return step, tokens.issue(str(user.id), "mfa" if step == "totp" else "enroll", 5)


async def _issue_pair(db: AsyncSession, user: StaffUser, family: uuid.UUID | None = None,
                      expires_at: datetime | None = None) -> TokenPair:
    """New login: the session ends refresh_token_days from now. Rotation passes the old token's
    expires_at, so the whole family still ends 7 days after the ORIGINAL login (absolute limit)."""
    s = get_settings()
    raw, token_hash = tokens.new_refresh_token()
    ends = expires_at or utc_now() + timedelta(days=s.refresh_token_days)
    db.add(RefreshToken(staff_id=user.id, token_hash=token_hash, family_id=family or uuid.uuid4(), expires_at=ends))
    return TokenPair(tokens.access_token(str(user.id), user.role, user.department_id), raw,
                     s.access_token_minutes * 60, ends)


async def totp_step(db: AsyncSession, mfa_token: str, code: str) -> TokenPair:
    claims = tokens.decode(mfa_token, "mfa")
    async with UnitOfWork(db) as uow:
        user = await db.get(StaffUser, uuid.UUID(claims["sub"]), with_for_update=True)
        if user is None or not user.is_active or not user.totp_enabled:
            raise AuthError()
        if user.locked_until and user.locked_until > utc_now():
            raise AuthError("Account temporarily locked. Try again later.", 423)
        step = totp.verify_code(encryption.decrypt(user.totp_secret_enc), code, user.totp_last_step)
        if step is None:
            user.failed_logins += 1
            if user.failed_logins >= get_settings().login_max_failures:
                user.locked_until = utc_now() + timedelta(minutes=get_settings().lockout_minutes)
                user.failed_logins = 0
            await _audit(uow, "LOGIN_2FA_FAILED", str(user.id), "Wrong or reused 2-step code")
            pair = None
        else:
            user.totp_last_step, user.failed_logins = step, 0
            await _audit(uow, "LOGIN_SUCCESS", str(user.id), f"Signed in as {user.role}")
            pair = await _issue_pair(db, user)
    if pair is None:
        raise AuthError()
    return pair


async def totp_setup(db: AsyncSession, enroll_token: str) -> dict:
    """First login: create a secret and return the authenticator QR link. Not active until confirmed."""
    claims = tokens.decode(enroll_token, "enroll")
    async with UnitOfWork(db):
        user = await db.get(StaffUser, uuid.UUID(claims["sub"]), with_for_update=True)
        if user is None or not user.is_active or user.totp_enabled:
            raise AuthError()
        secret = totp.new_secret()
        user.totp_secret_enc = encryption.encrypt(secret)
    return {"otpauth_uri": totp.provisioning_uri(secret, user.username), "secret": secret}


async def totp_confirm(db: AsyncSession, enroll_token: str, code: str) -> TokenPair:
    claims = tokens.decode(enroll_token, "enroll")
    async with UnitOfWork(db) as uow:
        user = await db.get(StaffUser, uuid.UUID(claims["sub"]), with_for_update=True)
        if user is None or not user.totp_secret_enc or user.totp_enabled:
            raise AuthError()
        step = totp.verify_code(encryption.decrypt(user.totp_secret_enc), code, None)
        if step is None:
            pair = None
        else:
            user.totp_enabled, user.totp_last_step = True, step
            await _audit(uow, "TOTP_ENABLED", str(user.id), "2-step login switched on")
            pair = await _issue_pair(db, user)
    if pair is None:
        raise AuthError("Code did not match. Check the phone's time and try again.")
    return pair


async def refresh(db: AsyncSession, raw_token: str) -> TokenPair:
    """Rotate: the old refresh token dies. Re-using a dead one revokes the whole family (theft signal).
    The new token keeps the old one's expiry: no sliding window, sign in again 7 days after login."""
    async with UnitOfWork(db) as uow:
        row = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == tokens.hash_token(raw_token))
                              .with_for_update())
        if row is None:
            raise AuthError("Session expired. Please sign in again.")
        if row.revoked_at is not None:
            await db.execute(update(RefreshToken).where(RefreshToken.family_id == row.family_id,
                                                        RefreshToken.revoked_at.is_(None)).values(revoked_at=utc_now()))
            await _audit(uow, "REFRESH_REUSE_DETECTED", str(row.staff_id),
                         "Old session token reused; all sessions ended")
            pair = None
        elif row.expires_at <= utc_now():
            pair = None
        else:
            user = await db.get(StaffUser, row.staff_id)
            if user is None or not user.is_active:
                pair = None
            else:
                row.revoked_at = utc_now()
                pair = await _issue_pair(db, user, family=row.family_id, expires_at=row.expires_at)
    if pair is None:
        raise AuthError("Session expired. Please sign in again.")
    return pair


async def logout(db: AsyncSession, raw_token: str) -> None:
    async with UnitOfWork(db):
        await db.execute(update(RefreshToken).where(RefreshToken.token_hash == tokens.hash_token(raw_token),
                                                    RefreshToken.revoked_at.is_(None)).values(revoked_at=utc_now()))


# ---------------- citizen ----------------
GENDERS = ("female", "male", "other", "prefer_not")


async def request_citizen_otp(db: AsyncSession, mobile: str) -> tuple[Citizen | None, str, str]:
    """A code for ANY valid mobile: a known citizen logs in, a new number can sign up.
    Returns (citizen or None, code, lookup). Caller queues the SMS."""
    normalized = encryption.normalize_mobile(mobile)
    lookup = encryption.lookup_hash(normalized)
    citizen = await db.scalar(select(Citizen).where(Citizen.mobile_lookup == lookup))
    code = otp.new_code()
    # Older unused codes for this mobile stop working.
    await db.execute(update(OtpChallenge).where(OtpChallenge.mobile_lookup == lookup, OtpChallenge.purpose == "LOGIN",
                                                OtpChallenge.consumed_at.is_(None)).values(consumed_at=utc_now()))
    db.add(OtpChallenge(mobile_lookup=lookup, purpose="LOGIN", code_hash=otp.hash_code(code, lookup),
                        expires_at=utc_now() + timedelta(minutes=get_settings().otp_minutes)))
    return citizen, code, lookup


@dataclass
class CitizenLogin:
    """After a correct code: a session for a known citizen, or a short sign-up pass for a new number."""
    citizen: Citizen | None
    signup_token: str | None
    needs_details: bool = False


def needs_details(citizen: Citizen) -> bool:
    """Filed complaints before the account existed: ask age (and gender, language) once."""
    return citizen.registered_at is None or citizen.age is None


async def verify_citizen_otp(db: AsyncSession, mobile: str, code: str) -> CitizenLogin:
    s = get_settings()
    lookup = encryption.lookup_hash(encryption.normalize_mobile(mobile))
    async with UnitOfWork(db) as uow:
        challenge = await db.scalar(
            select(OtpChallenge).where(OtpChallenge.mobile_lookup == lookup, OtpChallenge.purpose == "LOGIN",
                                       OtpChallenge.consumed_at.is_(None))
            .order_by(OtpChallenge.id.desc()).limit(1).with_for_update()
        )
        result = None
        if challenge is not None and challenge.expires_at > utc_now() and challenge.attempts < s.otp_max_attempts:
            if otp.codes_match(challenge.code_hash, code, lookup):
                challenge.consumed_at = utc_now()
                citizen = await db.scalar(select(Citizen).where(Citizen.mobile_lookup == lookup))
                if citizen is not None:
                    result = CitizenLogin(citizen, None, needs_details(citizen))
                    await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id), action="CITIZEN_OTP_VERIFIED",
                                    record_type="citizen", record_id=str(citizen.id), summary="Mobile OTP verified")
                else:  # the number is proven, but there is no account yet: allow sign-up for 15 minutes
                    result = CitizenLogin(None, tokens.issue(lookup, "signup", 15))
            else:
                challenge.attempts += 1
                if challenge.attempts >= s.otp_max_attempts:
                    challenge.consumed_at = utc_now()  # locked: a new code must be requested
    if result is None:
        raise AuthError("Code is wrong or expired. Request a new code.")
    return result


def _clean_details(name: str, age: int, gender: str | None, language: str) -> tuple[str, int, str | None, str]:
    name = " ".join(name.split())
    if not 2 <= len(name) <= 80:
        raise AuthError("Please enter your name.", 422)
    if not 18 <= age <= 120:
        raise AuthError("You must be 18 or older. Please ask a parent or guardian to create the account.", 422)
    if gender is not None and gender not in GENDERS:
        raise AuthError("Please choose a valid option.", 422)
    if language not in ("mr", "hi", "en"):
        raise AuthError("Please choose a valid language.", 422)
    return name, age, gender, language


async def register_citizen(db: AsyncSession, signup_token: str, mobile: str, name: str, age: int,
                           gender: str | None, language: str) -> Citizen:
    """Create the account for the number the sign-up pass proved (18+ only). If a complaint created the citizen
    in the meantime, that record is completed instead (one citizen per mobile, history kept)."""
    claims = tokens.decode(signup_token, "signup")
    normalized = encryption.normalize_mobile(mobile)
    lookup = encryption.lookup_hash(normalized)
    if claims["sub"] != lookup:
        raise AuthError("Please verify this mobile number again.")
    name, age, gender, language = _clean_details(name, age, gender, language)
    async with UnitOfWork(db) as uow:
        citizen = await db.scalar(select(Citizen).where(Citizen.mobile_lookup == lookup).with_for_update())
        if citizen is None:
            citizen = Citizen(mobile_enc=encryption.encrypt(normalized), mobile_lookup=lookup, name_enc="")
            db.add(citizen)
        citizen.name_enc = encryption.encrypt(name)
        citizen.age, citizen.preferred_language = age, language
        citizen.gender_enc = encryption.encrypt(gender) if gender else None
        citizen.registered_at = citizen.registered_at or utc_now()
        await db.flush()
        await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id), action="CITIZEN_REGISTERED",
                        record_type="citizen", record_id=str(citizen.id), summary="Citizen account created")
    return citizen


async def update_citizen_details(db: AsyncSession, citizen_id: str, name: str, age: int, gender: str | None,
                                 language: str) -> Citizen:
    name, age, gender, language = _clean_details(name, age, gender, language)
    async with UnitOfWork(db) as uow:
        citizen = await db.get(Citizen, uuid.UUID(citizen_id), with_for_update=True)
        if citizen is None:
            raise AuthError()
        citizen.name_enc = encryption.encrypt(name)
        citizen.age, citizen.preferred_language = age, language
        citizen.gender_enc = encryption.encrypt(gender) if gender else None
        citizen.registered_at = citizen.registered_at or utc_now()
        await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id), action="CITIZEN_DETAILS_UPDATED",
                        record_type="citizen", record_id=str(citizen.id), summary="Citizen updated own details")
    return citizen


@dataclass
class CitizenSessionPair:
    access_token: str
    refresh_token: str
    expires_in: int
    refresh_expires_at: datetime


async def start_citizen_session(db: AsyncSession, citizen: Citizen, family: uuid.UUID | None = None,
                                expires_at: datetime | None = None) -> CitizenSessionPair:
    """30-minute citizen token + a rotating 'stay logged in' token. The end is fixed when the code was entered
    (rotation keeps it): log in again 30 days later, however often the app is used."""
    s = get_settings()
    raw, token_hash = tokens.new_refresh_token()
    ends = expires_at or utc_now() + timedelta(days=s.citizen_session_days)
    db.add(CitizenSession(citizen_id=citizen.id, token_hash=token_hash, family_id=family or uuid.uuid4(),
                          expires_at=ends))
    return CitizenSessionPair(tokens.issue(str(citizen.id), "citizen", s.citizen_token_minutes), raw,
                              s.citizen_token_minutes * 60, ends)


async def refresh_citizen(db: AsyncSession, raw_token: str) -> CitizenSessionPair:
    """Rotate; re-using an old token ends every session of that login (theft signal)."""
    async with UnitOfWork(db) as uow:
        row = await db.scalar(select(CitizenSession).where(CitizenSession.token_hash == tokens.hash_token(raw_token))
                              .with_for_update())
        pair = None
        if row is not None and row.revoked_at is not None:
            await db.execute(update(CitizenSession).where(CitizenSession.family_id == row.family_id,
                                                          CitizenSession.revoked_at.is_(None))
                             .values(revoked_at=utc_now()))
            await uow.audit(actor_type="CITIZEN", actor_id=str(row.citizen_id), action="CITIZEN_SESSION_REUSE",
                            record_type="citizen", record_id=str(row.citizen_id),
                            summary="Old login token reused; all sessions of that login ended")
        elif row is not None and row.expires_at > utc_now():
            citizen = await db.get(Citizen, row.citizen_id)
            if citizen is not None:
                row.revoked_at = utc_now()
                pair = await start_citizen_session(db, citizen, family=row.family_id, expires_at=row.expires_at)
    if pair is None:
        raise AuthError("Please log in again.")
    return pair


async def logout_citizen(db: AsyncSession, raw_token: str) -> None:
    async with UnitOfWork(db):
        row = await db.scalar(select(CitizenSession).where(CitizenSession.token_hash == tokens.hash_token(raw_token)))
        if row is not None:  # the whole login ends on this phone (all rotated tokens of it)
            await db.execute(update(CitizenSession).where(CitizenSession.family_id == row.family_id,
                                                          CitizenSession.revoked_at.is_(None))
                             .values(revoked_at=utc_now()))
