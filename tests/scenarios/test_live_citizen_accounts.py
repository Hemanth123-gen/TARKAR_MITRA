"""Live: citizen accounts (optional) with username + password + mobile number, no codes; staff sign-in pages.

Sign up: username, mobile, e-mail, password, confirm password -> signed in (30-day cookie).
Log in: username + password + mobile must all match. 5 wrong tries -> locked 15 minutes.
Staff: /officer accepts officers, sensitive officer, supervisor; /admin accepts only the admin.
"""
import re
import uuid

import httpx
import pytest

from tests.scenarios.test_live_core import _CITIZENS, API, client, creds, h, login, new_complaint, psql

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
PASSWORD = "Gaon@2026"


def _phone() -> httpx.Client:
    """One browser/phone: its own cookie jar."""
    return httpx.Client(base_url=API, verify=False, timeout=20)


def _new_user() -> tuple[str, str]:
    return f"user_{uuid.uuid4().hex[:8]}", f"96{uuid.uuid4().int % 10**8:08d}"


def _sign_up(phone: httpx.Client, username: str, mobile: str, **over) -> httpx.Response:
    body = {"username": username, "mobile": mobile, "email": f"{username}@example.com", "password": PASSWORD,
            "confirm_password": PASSWORD, "language": "mr", **over}
    return phone.post("/auth/citizen/signup", json=body)


def _cookie_max_age(r: httpx.Response) -> int:
    sc = r.headers.get("set-cookie", "")
    assert "tm_citizen=" in sc and "HttpOnly" in sc and "Secure" in sc and "SameSite=strict" in sc
    assert "Path=/api/v1/auth/citizen" in sc
    return int(re.search(r"Max-Age=(\d+)", sc).group(1))


# ---------------------------------------------------------------- sign up
def test_sign_up_signs_in_and_shows_own_details():
    user, mobile = _new_user()
    phone = _phone()
    r = _sign_up(phone, user, mobile)
    assert r.status_code == 201, r.text
    assert r.json()["access_token"] and 29 * 86400 < _cookie_max_age(r) <= 30 * 86400
    me = phone.get("/citizen/me", headers=h(r.json()["access_token"])).json()
    assert me["username"] == user and me["email"] == f"{user}@example.com"
    assert me["mobile"] == "XXXXXX" + mobile[-4:] and me["registered"] and not me["needs_details"]


@pytest.mark.parametrize(("over", "status", "word"), [
    ({"confirm_password": "Other@2026"}, 422, "match"),
    ({"password": "short", "confirm_password": "short"}, 422, "8"),
    ({"email": "not-an-email"}, 422, "e-mail"),
    ({"username": "has space"}, 422, "Username"),
    ({"mobile": "12345"}, 422, "mobile"),
])
def test_sign_up_checks_each_field(over, status, word):
    user, mobile = _new_user()
    user, mobile = over.pop("username", user), over.pop("mobile", mobile)
    r = _sign_up(_phone(), user, mobile, **over)
    assert r.status_code == status, r.text
    assert word.lower() in str(r.json()["detail"]).lower()


def test_username_and_mobile_can_have_only_one_account():
    user, mobile = _new_user()
    assert _sign_up(_phone(), user, mobile).status_code == 201
    same_name = _sign_up(_phone(), user, f"95{uuid.uuid4().int % 10**8:08d}")
    assert same_name.status_code == 409 and "username" in same_name.json()["detail"].lower()
    same_mobile = _sign_up(_phone(), f"other_{uuid.uuid4().hex[:6]}", mobile)
    assert same_mobile.status_code == 409 and "mobile" in same_mobile.json()["detail"].lower()


def test_password_is_stored_hashed_never_plain():
    user, mobile = _new_user()
    _sign_up(_phone(), user, mobile)
    stored = psql(f"SELECT password_hash FROM citizens WHERE username = '{user}'")
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


# ---------------------------------------------------------------- log in
def test_log_in_needs_username_password_and_the_right_mobile():
    user, mobile = _new_user()
    _sign_up(_phone(), user, mobile)
    ok = _phone().post("/auth/citizen/login", json={"username": user.upper(), "password": PASSWORD, "mobile": mobile})
    assert ok.status_code == 200 and ok.json()["access_token"]  # username is not case-sensitive
    for wrong in ({"password": "Wrong@2026"}, {"mobile": "9000000001"}, {"username": "nobody_here"}):
        body = {"username": user, "password": PASSWORD, "mobile": mobile, **wrong}
        r = _phone().post("/auth/citizen/login", json=body)
        assert r.status_code == 401 and r.json()["detail"] == "Username, password or mobile number is wrong."


def test_five_wrong_tries_lock_the_account():
    user, mobile = _new_user()
    _sign_up(_phone(), user, mobile)
    for _ in range(5):
        _phone().post("/auth/citizen/login", json={"username": user, "password": "Wrong@2026", "mobile": mobile})
    r = _phone().post("/auth/citizen/login", json={"username": user, "password": PASSWORD, "mobile": mobile})
    assert r.status_code == 423  # even the right password waits 15 minutes


def test_stays_logged_in_with_the_cookie_then_logout_ends_it():
    user, mobile = _new_user()
    phone = _phone()
    first = _cookie_max_age(_sign_up(phone, user, mobile))
    r1 = phone.post("/auth/citizen/refresh")        # e.g. the next day: no password needed on this phone
    assert r1.status_code == 200 and r1.json()["access_token"]
    assert _cookie_max_age(r1) <= first              # same end date, not later
    assert phone.post("/auth/citizen/logout").status_code == 204
    assert phone.post("/auth/citizen/refresh").status_code == 401


def test_reusing_an_old_login_cookie_ends_the_session():
    user, mobile = _new_user()
    phone = _phone()
    _sign_up(phone, user, mobile)
    old = phone.cookies.get("tm_citizen")
    assert phone.post("/auth/citizen/refresh").status_code == 200    # rotated: `old` is now dead
    thief = _phone()
    assert thief.post("/auth/citizen/refresh", headers={"Cookie": f"tm_citizen={old}"}).status_code == 401
    assert phone.post("/auth/citizen/refresh").status_code == 401     # the real phone must log in again too


def test_old_code_endpoints_are_gone():
    assert client.post("/auth/citizen/otp/request", json={"mobile": "9876543210"}).status_code in (404, 405)
    assert client.post("/auth/citizen/otp/verify", json={"mobile": "9876543210", "code": "123456"}).status_code \
        in (404, 405)


# ---------------------------------------------------------------- history
def test_walk_in_complaint_joins_the_account_made_later_with_that_mobile():
    mobile = f"91{uuid.uuid4().int % 10**8:08d}"
    walk_in = {"name": "Office Visitor", "mobile": mobile, "email": "visitor@example.com", "language": "mr",
               "channel": "WALK_IN", "complaint_text": "Garbage has not been collected in our street for a week.",
               "category_id": "C006", "consent": True}
    staff = {**h(login("officer.sanitation")), "Idempotency-Key": uuid.uuid4().hex}
    filed = client.post("/grievances", json=walk_in, headers=staff)
    assert filed.status_code == 201, filed.text
    r = _sign_up(_phone(), f"user_{uuid.uuid4().hex[:8]}", mobile)
    assert r.status_code == 201, r.text
    mine = client.get("/grievances/mine", headers=h(r.json()["access_token"])).json()
    assert filed.json()["grievance_id"] in [g["grievance_id"] for g in mine]


def test_complaint_filed_after_sign_up_is_in_the_same_history():
    user, mobile = _new_user()
    token = _sign_up(_phone(), user, mobile).json()["access_token"]
    _CITIZENS[mobile] = token  # file the complaint as this account
    c = new_complaint(mobile=mobile)
    assert c["grievance_id"] in [g["grievance_id"] for g in client.get("/grievances/mine", headers=h(token)).json()]


def test_my_details_edit_email_and_need_the_citizens_own_token():
    assert client.get("/citizen/me").status_code == 401
    assert client.patch("/citizen/me", json={"name": "A B", "language": "en"}).status_code == 401
    user, mobile = _new_user()
    token = _sign_up(_phone(), user, mobile).json()["access_token"]
    me = client.patch("/citizen/me", headers=h(token),
                      json={"name": "Asha Patil", "language": "hi", "email": "asha.new@example.com"}).json()
    assert me["name"] == "Asha Patil" and me["email"] == "asha.new@example.com" and me["age"] is None


# ---------------------------------------------------------------- staff pages
@pytest.mark.parametrize(("username", "portal", "ok"), [
    ("officer.water", "officer", True), ("supervisor", "officer", True), ("judge.demo", "officer", True),
    ("admin", "admin", True), ("admin", "officer", False), ("officer.water", "admin", False),
    ("supervisor", "admin", False),
])
def test_each_staff_page_accepts_only_its_roles(username, portal, ok):
    r = _phone().post("/auth/login", json={"username": username, "password": creds()[username], "portal": portal})
    if ok:
        assert r.status_code == 200 and r.json()["next_step"] in ("done", "totp", "enroll"), r.text
    else:
        assert r.status_code == 403 and "signs in at" in r.json()["detail"]
