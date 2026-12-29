"""Live: citizen accounts (optional). Code once -> sign up (18+) or log in -> stay logged in 30 days -> log out."""
import re
import time
import uuid

import httpx
import pytest

from tests.scenarios.test_live_core import API, MAILPIT, client, h, mailpit_messages, new_complaint

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def _phone() -> httpx.Client:
    """One browser/phone: its own cookie jar."""
    return httpx.Client(base_url=API, verify=False, timeout=20)


def _code(c: httpx.Client, mobile: str) -> str:
    """Request a code and wait for THAT message (an older code for the same number may still be in the inbox)."""
    to = mobile[-4:] + "@sms.mock"
    before = {m["id"] for m in mailpit_messages(to, 0)}
    assert c.post("/auth/citizen/otp/request", json={"mobile": mobile, "language": "en"}).status_code == 202
    end = time.time() + 15
    while time.time() < end:
        for m in mailpit_messages(to, 0):
            if m["id"] not in before and "otp" in m["subject"]:
                text = httpx.get(f"{MAILPIT}/message/{m['id']}").json()["Text"]
                return re.search(r"\b(\d{6})\b", text).group(1)
        time.sleep(0.5)
    raise AssertionError(f"no new code for {to}")


def _cookie_max_age(r: httpx.Response) -> int:
    sc = r.headers.get("set-cookie", "")
    assert "tm_citizen=" in sc and "HttpOnly" in sc and "Secure" in sc and "SameSite=strict" in sc
    assert "Path=/api/v1/auth/citizen" in sc
    return int(re.search(r"Max-Age=(\d+)", sc).group(1))


def _sign_up(phone: httpx.Client, mobile: str, **over) -> httpx.Response:
    r = phone.post("/auth/citizen/otp/verify", json={"mobile": mobile, "code": _code(phone, mobile)})
    assert r.status_code == 200 and r.json()["needs_signup"] and r.json()["access_token"] is None
    assert "set-cookie" not in r.headers  # no login before the account exists
    body = {"signup_token": r.json()["signup_token"], "mobile": mobile, "name": "Asha Patil", "age": 34,
            "gender": "female", "language": "mr", **over}
    return phone.post("/auth/citizen/register", json=body)


def test_new_number_signs_up_and_sees_own_details():
    mobile = f"96{uuid.uuid4().int % 10**8:08d}"
    phone = _phone()
    r = _sign_up(phone, mobile)
    assert r.status_code == 201 and r.json()["access_token"]
    assert 29 * 86400 < _cookie_max_age(r) <= 30 * 86400
    me = phone.get("/citizen/me", headers=h(r.json()["access_token"])).json()
    assert me["name"] == "Asha Patil" and me["age"] == 34 and me["gender"] == "female" and me["language"] == "mr"
    assert me["mobile"] == "XXXXXX" + mobile[-4:] and me["registered"] and not me["needs_details"]


def test_under_18_cannot_sign_up_and_token_is_bound_to_the_number():
    mobile = f"95{uuid.uuid4().int % 10**8:08d}"
    phone = _phone()
    r = _sign_up(phone, mobile, age=16)
    assert r.status_code == 422 and "18" in r.json()["detail"]
    other = _phone()
    v = other.post("/auth/citizen/otp/verify", json={"mobile": mobile, "code": _code(other, mobile)}).json()
    stolen = other.post("/auth/citizen/register", json={"signup_token": v["signup_token"], "mobile": "9000011111",
                                                        "name": "X Y", "age": 30, "language": "en"})
    assert stolen.status_code == 401  # a sign-up pass works only for the number it was sent to


def test_stays_logged_in_with_the_cookie_then_logout_ends_it():
    mobile = f"94{uuid.uuid4().int % 10**8:08d}"
    phone = _phone()
    first = _cookie_max_age(_sign_up(phone, mobile))
    r1 = phone.post("/auth/citizen/refresh")        # e.g. the next day: no code needed
    assert r1.status_code == 200 and r1.json()["access_token"]
    assert _cookie_max_age(r1) <= first              # same end date: 30 days after the code, not later
    assert phone.get("/citizen/me", headers=h(r1.json()["access_token"])).status_code == 200
    assert phone.post("/auth/citizen/logout").status_code == 204
    assert phone.post("/auth/citizen/refresh").status_code == 401


def test_reusing_an_old_login_cookie_ends_the_session():
    mobile = f"93{uuid.uuid4().int % 10**8:08d}"
    phone = _phone()
    _sign_up(phone, mobile)
    old = phone.cookies.get("tm_citizen")
    assert phone.post("/auth/citizen/refresh").status_code == 200    # rotated: `old` is now dead
    thief = _phone()
    assert thief.post("/auth/citizen/refresh", headers={"Cookie": f"tm_citizen={old}"}).status_code == 401
    assert phone.post("/auth/citizen/refresh").status_code == 401     # the real phone must log in again too


def test_citizen_with_old_complaints_logs_in_completes_details_and_sees_history():
    c = new_complaint()
    phone = _phone()
    r = phone.post("/auth/citizen/otp/verify", json={"mobile": c["mobile"], "code": _code(phone, c["mobile"])})
    assert r.status_code == 200 and r.json()["access_token"] and r.json()["needs_details"]
    token = r.json()["access_token"]
    assert c["grievance_id"] in [g["grievance_id"] for g in phone.get("/grievances/mine", headers=h(token)).json()]
    bad = phone.patch("/citizen/me", headers=h(token), json={"name": "Test Citizen", "age": 12, "language": "en"})
    assert bad.status_code == 422
    me = phone.patch("/citizen/me", headers=h(token), json={"name": "Test Citizen", "age": 52, "gender": "male",
                                                            "language": "hi"}).json()
    assert me["age"] == 52 and me["language"] == "hi" and not me["needs_details"]


def test_complaint_filed_after_sign_up_is_in_the_same_history():
    mobile = f"92{uuid.uuid4().int % 10**8:08d}"
    phone = _phone()
    token = _sign_up(phone, mobile).json()["access_token"]
    c = new_complaint(mobile=mobile)
    assert c["grievance_id"] in [g["grievance_id"] for g in phone.get("/grievances/mine", headers=h(token)).json()]


def test_my_details_need_the_citizens_own_token():
    assert client.get("/citizen/me").status_code == 401
    assert client.patch("/citizen/me", json={"name": "A B", "age": 30, "language": "en"}).status_code == 401
