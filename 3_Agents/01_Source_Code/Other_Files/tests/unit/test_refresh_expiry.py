"""Officer sessions end 7 days after the ORIGINAL login, however often the refresh token is rotated."""
import asyncio
import base64
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Response

from app.api.v1 import auth as auth_api
from app.config import get_settings
from app.security import auth, encryption, signing_keys

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)  # the officer signs in (password + 6-digit code)
WEEK = timedelta(days=7)


class _Tx:
    async def commit(self): ...
    async def rollback(self): ...


class FakeDb:
    """Just enough of an AsyncSession for auth.refresh(): one officer and a list of refresh-token rows."""

    def __init__(self, user):
        self.info, self.user, self.rows = {}, user, []

    def in_transaction(self):
        return False

    async def begin(self):
        return _Tx()

    def add(self, row):
        self.rows.append(row)

    async def get(self, _model, key, **_):
        return self.user if key == self.user.id else None

    @staticmethod
    def _param(stmt, prefix):
        return next(v for k, v in stmt.compile().params.items() if k.startswith(prefix))

    async def scalar(self, stmt):  # select the row by token hash
        wanted = self._param(stmt, "token_hash")
        return next((r for r in self.rows if r.token_hash == wanted), None)

    async def execute(self, stmt):  # revoke every live token of one family
        family, when = self._param(stmt, "family_id"), self._param(stmt, "revoked_at")
        for r in self.rows:
            if r.family_id == family and r.revoked_at is None:
                r.revoked_at = when


@pytest.fixture(autouse=True)
def test_secrets(monkeypatch):
    raw = Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                     serialization.NoEncryption())
    monkeypatch.setenv("TOKEN_SIGNING_KEY", base64.b64encode(raw).decode())
    monkeypatch.setenv("FIELD_ENCRYPTION_KEYS", Fernet.generate_key().decode())
    monkeypatch.setenv("LOOKUP_HASH_KEY", "unit-test-lookup-key")
    for cached in (get_settings, signing_keys.private_key, encryption._fernet):
        cached.cache_clear()
    yield
    for cached in (get_settings, signing_keys.private_key, encryption._fernet):
        cached.cache_clear()


@pytest.fixture
def clock(monkeypatch):
    now = {"t": T0}
    monkeypatch.setattr(auth, "utc_now", lambda: now["t"])
    monkeypatch.setattr(auth_api, "utc_now", lambda: now["t"])

    async def no_audit(*_a, **_k):
        return None

    monkeypatch.setattr(auth, "_audit", no_audit)
    return now


@pytest.fixture
def db():
    return FakeDb(SimpleNamespace(id=uuid.uuid4(), role="OFFICER", department_id="D002", is_active=True))


def _login(db):
    return asyncio.run(auth._issue_pair(db, db.user))  # what totp_step / totp_confirm do after the 6-digit code


def _refresh(db, raw):
    return asyncio.run(auth.refresh(db, raw))


def test_rotation_keeps_the_original_expiry(clock, db):
    first = _login(db)
    assert first.refresh_expires_at == T0 + WEEK

    clock["t"] = T0 + timedelta(days=6)
    second = _refresh(db, first.refresh_token)
    assert second.refresh_expires_at == T0 + WEEK  # NOT day 6 + 7 days
    assert db.rows[-1].expires_at == T0 + WEEK
    assert db.rows[0].revoked_at is not None  # the old token died (rotation unchanged)
    assert second.expires_in == get_settings().access_token_minutes * 60  # access token still 15 minutes

    # the cookie lives only for the time left (1 day), not a fresh 7 days; flags unchanged
    response = Response()
    auth_api._tokens_out(response, second)
    cookie = response.headers["set-cookie"]
    assert "Max-Age=86400" in cookie
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/v1/auth"):
        assert flag in cookie


def test_refresh_fails_7_days_after_login_even_if_rotated_recently(clock, db):
    pair = _login(db)
    for day in range(1, 7):  # the officer uses the app every day
        clock["t"] = T0 + timedelta(days=day, hours=23)
        pair = _refresh(db, pair.refresh_token)

    clock["t"] = T0 + WEEK + timedelta(minutes=1)  # last rotation was only ~1 hour ago
    with pytest.raises(auth.AuthError) as err:
        _refresh(db, pair.refresh_token)
    assert err.value.status_code == 401


def test_cookie_never_gets_a_negative_lifetime(clock, db):
    pair = _login(db)
    clock["t"] = T0 + WEEK + timedelta(hours=1)
    response = Response()
    auth_api._tokens_out(response, pair)
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_reusing_an_old_token_still_revokes_the_whole_family(clock, db):
    first = _login(db)
    clock["t"] = T0 + timedelta(hours=2)
    second = _refresh(db, first.refresh_token)

    clock["t"] = T0 + timedelta(hours=3)
    with pytest.raises(auth.AuthError):
        _refresh(db, first.refresh_token)  # stolen old token used again
    assert all(r.revoked_at is not None for r in db.rows)  # every session of this login ended
    with pytest.raises(auth.AuthError):
        _refresh(db, second.refresh_token)  # even the newest token no longer works
