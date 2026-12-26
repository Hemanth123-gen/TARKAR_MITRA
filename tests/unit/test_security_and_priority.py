"""Security helpers, masking and the priority formula."""
import base64
import time

import jwt
import pyotp
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.config import get_settings
from app.security import encryption, otp, passwords, signing_keys, tokens, totp, webhook_signing
from app.services import identity_masking, priority_service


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


# ---- priority (plan test: 40 potholes rank below 1 exposed wire) ----
def test_forty_potholes_rank_below_one_exposed_wire():
    potholes = priority_service.compute(severity=2, urgency=2, people_affected=40, vulnerability=False,
                                        danger_words=[], default_priority="HIGH")
    wire = priority_service.compute(severity=5, urgency=5, people_affected=1, vulnerability=True,
                                    danger_words=["live wire"], default_priority="CRITICAL")
    assert potholes.score < wire.score
    assert wire.level in ("HIGH", "CRITICAL")


def test_danger_words_raise_to_at_least_high():
    r = priority_service.compute(severity=1, urgency=1, people_affected=1, vulnerability=False,
                                 danger_words=["fire"], default_priority="LOW")
    assert r.level == "HIGH"


def test_no_ai_estimate_uses_category_default():
    r = priority_service.compute(severity=None, urgency=None, people_affected=None, vulnerability=False,
                                 danger_words=[], default_priority="MEDIUM")
    assert r.level == "MEDIUM"


# ---- masking ----
def test_masking_removes_mobile_aadhaar_email_and_name():
    text = "Call Ramesh Patil on +91 98765-43210, Aadhaar 1234 5678 9012, mail r.p@gmail.com"
    out = identity_masking.mask_text(text, ["Ramesh Patil"])
    for leaked in ("98765", "1234 5678", "gmail", "Ramesh"):
        assert leaked not in out


@pytest.mark.parametrize("raw,ok", [("+91 98765 43210", "9876543210"), ("09876543210", "9876543210"),
                                    ("9876543210", "9876543210")])
def test_mobile_normalization(raw, ok):
    assert encryption.normalize_mobile(raw) == ok


@pytest.mark.parametrize("bad", ["12345", "5876543210", "98765432101234", "abcdefghij"])
def test_invalid_mobiles_refused(bad):
    with pytest.raises(ValueError):
        encryption.normalize_mobile(bad)


# ---- encryption ----
def test_field_encryption_roundtrip_and_tamper_detection():
    token = encryption.encrypt("9876543210")
    assert "9876543210" not in token and encryption.decrypt(token) == "9876543210"
    with pytest.raises(ValueError):
        encryption.decrypt(token[:-4] + "AAAA")


def test_lookup_hash_is_keyed_and_stable():
    assert encryption.lookup_hash("9876543210") == encryption.lookup_hash("9876543210")
    assert len(encryption.lookup_hash("9876543210")) == 64


# ---- passwords ----
def test_argon2id_hash_and_verify():
    h = passwords.hash_secret("correct horse battery")
    assert h.startswith("$argon2id$")
    assert passwords.verify_secret(h, "correct horse battery")
    assert not passwords.verify_secret(h, "wrong")
    assert not passwords.verify_secret(None, "anything")


# ---- TOTP ----
def test_totp_code_works_once_only():
    secret = totp.new_secret()
    now = time.time()
    code = pyotp.TOTP(secret).at(now)
    step = totp.verify_code(secret, code, None, now=now)
    assert step is not None
    assert totp.verify_code(secret, code, step, now=now) is None  # replay refused
    assert totp.verify_code(secret, "12345", None, now=now) is None


# ---- tokens ----
def test_eddsa_token_roundtrip_and_type_check():
    t = tokens.access_token("user-1", "OFFICER", "D002")
    claims = tokens.decode(t, "access")
    assert claims["role"] == "OFFICER" and claims["dept"] == "D002"
    with pytest.raises(tokens.TokenError):
        tokens.decode(t, "citizen")


def test_alg_none_and_foreign_keys_refused():
    forged = jwt.encode({"sub": "x", "typ": "access", "exp": 9999999999, "iat": 1, "jti": "j",
                         "aud": tokens.AUDIENCE, "iss": tokens.ISSUER}, key="", algorithm="none")
    with pytest.raises(tokens.TokenError):
        tokens.decode(forged, "access")
    other = Ed25519PrivateKey.generate()
    foreign = jwt.encode({"sub": "x", "typ": "access", "exp": 9999999999, "iat": 1, "jti": "j",
                          "aud": tokens.AUDIENCE, "iss": tokens.ISSUER}, other, algorithm="EdDSA")
    with pytest.raises(tokens.TokenError):
        tokens.decode(foreign, "access")


# ---- OTP ----
def test_otp_is_six_digits_and_bound_to_mobile():
    code = otp.new_code()
    assert len(code) == 6 and code.isdigit()
    stored = otp.hash_code(code, "lookupA")
    assert otp.codes_match(stored, code, "lookupA")
    assert not otp.codes_match(stored, code, "lookupB")


# ---- webhooks ----
def test_webhook_signature_valid_fake_and_replay():
    body, secret = b'{"grievance_id":"GRV-00801"}', "s3cret"
    header = webhook_signing.sign(body, secret, timestamp=1_000_000)
    assert webhook_signing.verify(body, header, secret, now=1_000_010)
    assert not webhook_signing.verify(b'{"grievance_id":"GRV-00999"}', header, secret, now=1_000_010)  # fake
    assert not webhook_signing.verify(body, header, secret, now=1_000_000 + 301)  # replay too late
    assert not webhook_signing.verify(body, "garbage", secret)
