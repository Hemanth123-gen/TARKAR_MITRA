"""Live end-to-end tests of the Government Core + security against the running Docker stack.

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q
Needs: stack up, `python scripts/seed_database.py` done. Reads staff passwords from secrets/ (never printed).
"""
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

import httpx
import pyotp
import pytest

pytestmark = pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="live stack tests: set LIVE=1")

ROOT = Path(__file__).resolve().parents[2]
API = "https://localhost/api/v1"
MAILPIT = "http://127.0.0.1:8025/ops/mailpit/api/v1"
SECRETS = ROOT / "secrets"
COMPOSE = ["docker", "compose", "-f", str(ROOT / "infra/docker/docker-compose.yml"), "--env-file", str(ROOT / ".env")]

TEST_PASSWORD = "Test@2026"
DEFAULT_TEST_MOBILE = "9399000001"
_CITIZENS: dict[str, str] = {}


def citizen_token(mobile: str = DEFAULT_TEST_MOBILE) -> str:
    """A signed-in test citizen for this mobile (filing a complaint needs an account): sign up once, else log in."""
    if mobile in _CITIZENS:
        return _CITIZENS[mobile]
    with httpx.Client(base_url=API, verify=False, timeout=20) as c:
        user = f"t{mobile}"
        r = c.post("/auth/citizen/signup", json={"username": user, "mobile": mobile, "email": f"{user}@example.com",
                                                 "password": TEST_PASSWORD, "confirm_password": TEST_PASSWORD})
        if r.status_code == 409:
            r = c.post("/auth/citizen/login", json={"username": user, "password": TEST_PASSWORD, "mobile": mobile})
        assert r.status_code in (200, 201), r.text
    _CITIZENS[mobile] = r.json()["access_token"]
    return _CITIZENS[mobile]


def _as_citizen(request: httpx.Request) -> None:
    """Test-only: complaints are filed by a signed-in citizen. Adds that citizen's token to complaint requests that
    carry no login of their own (the account is the one for the body's mobile number)."""
    path = request.url.path
    filing = path.endswith("/api/v1/grievances") or path.endswith("/grievances/draft") or path.endswith("/confirm")
    if request.method != "POST" or not filing or "/auth/" in path or "authorization" in request.headers:
        return
    try:
        mobile = json.loads(request.content or b"{}").get("mobile") or DEFAULT_TEST_MOBILE
    except ValueError:
        mobile = DEFAULT_TEST_MOBILE
    request.headers["Authorization"] = f"Bearer {citizen_token(str(mobile))}"


# local self-signed cert (Caddy internal CA)
client = httpx.Client(base_url=API, verify=False, timeout=20, event_hooks={"request": [_as_citizen]})


def creds() -> dict[str, str]:
    lines = (SECRETS / "staff_credentials.txt").read_text(encoding="utf-8").splitlines()
    return {ln.split("\t")[0]: ln.split("\t")[2] for ln in lines if ln.strip()}


def totp_store() -> dict:
    p = SECRETS / "totp_secrets.json"
    return json.loads(p.read_text()) if p.exists() else {}


_TOKENS: dict[str, tuple[str, float]] = {}


def login(username: str) -> str:
    """Reuse a token for 10 minutes (real staff do not log in 20 times in 10 minutes; the login rate limit
    would rightly block that)."""
    cached = _TOKENS.get(username)
    if cached and time.time() - cached[1] < 600:
        return cached[0]
    token = _fresh_login(username)
    _TOKENS[username] = (token, time.time())
    return token


def _fresh_login(username: str) -> str:
    """Full staff login (enrolling the authenticator on first use). Returns an access token."""
    r = client.post("/auth/login", json={"username": username, "password": creds()[username]})
    assert r.status_code == 200, r.text
    step = r.json()
    if step["next_step"] == "done":  # 2-step code switched off (STAFF_2FA_REQUIRED=false)
        return step["access_token"]
    store = totp_store()
    if step["next_step"] == "enroll":
        secret = client.post("/auth/totp/setup", json={"step_token": step["step_token"]}).json()["secret"]
        store[username] = secret
        (SECRETS / "totp_secrets.json").write_text(json.dumps(store))
        code = pyotp.TOTP(secret).now()
        r = client.post("/auth/totp/confirm", json={"step_token": step["step_token"], "code": code})
    else:
        totp = pyotp.TOTP(store[username])
        code = totp.now()
        r = client.post("/auth/login/totp", json={"step_token": step["step_token"], "code": code})
        if r.status_code == 401:  # this 30-s code was already used by an earlier login: wait for the next one
            time.sleep(31 - time.time() % 30)
            r = client.post("/auth/login", json={"username": username, "password": creds()[username]})
            r = client.post("/auth/login/totp", json={"step_token": r.json()["step_token"], "code": totp.now()})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def mailpit_messages(to_suffix: str, since: float) -> list[dict]:
    msgs = httpx.get(f"{MAILPIT}/messages", params={"limit": 100}).json()["messages"]
    out = []
    for m in msgs:
        created = m["Created"]
        if any(to_suffix in t["Address"] for t in m["To"]):
            out.append({"id": m["ID"], "created": created, "subject": m["Subject"]})
    return out


def latest_body(to_suffix: str, subject_word: str, timeout: float = 10) -> str:
    end = time.time() + timeout
    while time.time() < end:
        for m in mailpit_messages(to_suffix, 0):
            if subject_word in m["subject"]:
                return httpx.get(f"{MAILPIT}/message/{m['id']}").json()["Text"]
        time.sleep(0.5)
    raise AssertionError(f"no '{subject_word}' message for {to_suffix}")


def new_complaint(**over) -> dict:
    mobile = over.pop("mobile", f"98{uuid.uuid4().int % 10**8:08d}")
    email = over.pop("email", f"c{uuid.uuid4().hex[:10]}@example.com")  # own inbox per complaint (local Mailpit)
    body = {"name": "Test Citizen", "mobile": mobile, "email": email, "language": "en", "channel": "TEXT",
            "complaint_text": "Garbage has not been collected in our street for a week.",
            "category_id": "C006", "taluka": "Nanded", "locality": "Test Nagar", "severity": 2, "urgency": 3,
            "people_affected": 25, "confidence": 0.91, "consent": True, **over}
    r = client.post("/grievances", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "SUBMITTED"  # saved at once; the agents route it from the priority queue
    return {**r.json(), "status": wait_processed(r.json()["grievance_id"]), "mobile": mobile, "email": email}


def wait_processed(gid: str, timeout: float = 90) -> str:
    """Direct submissions are routed by the job queue within seconds; wait until the agents have decided."""
    end = time.time() + timeout
    while time.time() < end:
        status = psql(f"SELECT status FROM grievances WHERE grievance_id = '{gid}'")
        if status and status != "SUBMITTED":
            # ROUTED is a step of a second: the Action agent then assigns the duty officer. Give it that moment
            # (a slow CI runner once read ROUTED) and return whatever the final status is.
            settle = time.time() + 10
            while status == "ROUTED" and time.time() < settle:
                time.sleep(0.5)
                status = psql(f"SELECT status FROM grievances WHERE grievance_id = '{gid}'")
            return status
        time.sleep(0.5)
    raise AssertionError(f"{gid} still SUBMITTED after {timeout}s")


def psql(sql: str) -> str:
    cmd = [*COMPOSE, "exec", "-T", "postgres", "sh", "-c", f'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "{sql}"']
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()  # noqa: S603


# ------------------------------------------------------------------ tests
def test_ticket_ids_follow_dataset_format():
    c = new_complaint()
    assert re.fullmatch(r"GRV-\d{5}", c["grievance_id"])
    assert int(c["grievance_id"][4:]) > 800  # never clashes with history GRV-00001..00800


def test_routine_routed_receipt_email_sent_with_tracking_link():
    c = new_complaint()
    assert c["status"] == "ASSIGNED"  # routed by OPA, then auto-assigned to the duty officer by the Action agent
    body = latest_body(c["email"], "received")
    assert c["grievance_id"] in body and "/t/" in body
    token = body.split("/t/")[1].split()[0]
    view = client.get(f"/status/track/{token}").json()
    assert view["status"] == "ASSIGNED" and "complainant" not in view and "complaint_text" not in view


def test_idempotency_double_click_creates_one_ticket():
    key = uuid.uuid4().hex
    body = {"name": "Twice", "mobile": f"97{uuid.uuid4().int % 10**8:08d}", "language": "en",
            "complaint_text": "Street light broken here.",
            "category_id": "C009", "confidence": 0.9, "consent": True, "email": "citizen.test@example.com"}
    a = client.post("/grievances", json=body, headers={"Idempotency-Key": key}).json()
    b = client.post("/grievances", json=body, headers={"Idempotency-Key": key}).json()
    assert a["grievance_id"] == b["grievance_id"]
    body["complaint_text"] = "A different complaint text here."
    assert client.post("/grievances", json=body, headers={"Idempotency-Key": key}).status_code == 422


def test_consent_required_and_bad_category_refused():
    base = {"name": "X Y", "mobile": f"96{uuid.uuid4().int % 10**8:08d}", "complaint_text": "Something is broken.",
            "category_id": "C001"}
    assert client.post("/grievances", json={**base, "consent": False}).status_code == 422
    assert client.post("/grievances", json={**base, "consent": True, "email": "citizen.test@example.com",
                                            "category_id": "C999"}).status_code == 422
    assert client.post("/grievances", json={**base, "consent": True, "email": "citizen.test@example.com",
                                            "evil": 1}).status_code == 422


def test_sensitive_goes_to_human_review_and_officers_cannot_see_it():
    c = new_complaint(category_id="C017", complaint_text="Someone keeps harassing women near the bus stop.")
    assert c["status"] == "HUMAN_REVIEW"
    water = login("officer.water")
    assert client.get(f"/grievances/{c['grievance_id']}", headers=h(water)).status_code == 404
    sup = client.get(f"/grievances/{c['grievance_id']}", headers=h(login("supervisor"))).json()
    assert sup["view_level"] == "TICKET_ONLY" and "complaint_text" not in sup
    sens = client.get(f"/grievances/{c['grievance_id']}", headers=h(login("officer.sensitive"))).json()
    assert sens["view_level"] == "FULL" and sens["complainant"]["mobile"].startswith("XXXXXX")


def test_full_lifecycle_officer_resolves_citizen_disputes_then_confirms():
    c = new_complaint(category_id="C004", complaint_text="Water supply has been irregular for two weeks now.")
    gid = c["grievance_id"]
    token = latest_body(c["email"], "received").split("/t/")[1].split()[0]
    water = login("officer.water")
    me = client.get("/auth/me", headers=h(water)).json()
    assert c["status"] == "ASSIGNED"  # the Action agent already assigned it to the water duty officer
    for to in ("IN_PROGRESS", "RESOLVED"):
        r = client.patch(f"/grievances/{gid}/status", json={"to_status": to, "reason": f"Moved to {to}"},
                         headers=h(water))
        assert r.status_code == 200, r.text
    # Officer cannot close without the citizen's yes (T-CLOSE-NEEDS-CITIZEN-YES)
    r = client.patch(f"/grievances/{gid}/status", json={"to_status": "CLOSED", "reason": "done"}, headers=h(water))
    assert r.status_code == 403 and "T-CLOSE-NEEDS-CITIZEN-YES" in r.json()["detail"]["rules"]
    # Citizen says NOT fixed -> reopened + escalated
    r = client.post(f"/grievances/{gid}/feedback", json={"tracking_token": token, "fixed": False,
                                                         "comment": "Still no water"})
    assert r.json()["status"] == "REOPENED"
    client.patch(f"/grievances/{gid}/assignment", json={"staff_id": me["id"]}, headers=h(water))
    for to in ("IN_PROGRESS", "RESOLVED"):
        client.patch(f"/grievances/{gid}/status", json={"to_status": to, "reason": "fixed again"}, headers=h(water))
    r = client.post(f"/grievances/{gid}/feedback", json={"tracking_token": token, "fixed": True})
    assert r.json()["status"] == "CLOSED"
    timeline = client.get(f"/grievances/{gid}/timeline", headers=h(water)).json()
    assert [t["to"] for t in timeline][-1] == "CLOSED" and "REOPENED" in [t["to"] for t in timeline]


def test_stale_version_is_refused():
    c = new_complaint(category_id="C004")
    water = login("officer.water")
    v = client.get(f"/grievances/{c['grievance_id']}", headers=h(water)).json()["version"]
    r = client.patch(f"/grievances/{c['grievance_id']}/status",
                     json={"to_status": "IN_PROGRESS", "reason": "x" * 5, "expected_version": v - 1}, headers=h(water))
    assert r.status_code == 409


def test_officer_cannot_touch_other_department():
    c = new_complaint(category_id="C001", complaint_text="Big pothole on the main road near the market.")
    r = client.patch(f"/grievances/{c['grievance_id']}/status", json={"to_status": "HUMAN_REVIEW", "reason": "x" * 5},
                     headers=h(login("officer.water")))
    assert r.status_code == 403


def test_admin_sees_no_content():
    c = new_complaint()
    v = client.get(f"/grievances/{c['grievance_id']}", headers=h(login("admin"))).json()
    assert v["view_level"] == "TICKET_ONLY" and "complaint_text" not in v


def test_status_changes_are_emailed_to_the_citizen():
    c = new_complaint(category_id="C004", complaint_text="Water supply has been irregular for two weeks now.")
    assert c["status"] == "ASSIGNED"
    assert c["grievance_id"] in latest_body(c["email"], "status update")  # "assigned to an officer"
    water = login("officer.water")
    r = client.patch(f"/grievances/{c['grievance_id']}/status", json={"to_status": "IN_PROGRESS", "reason": "Started"},
                     headers=h(water))
    assert r.status_code == 200, r.text
    end, texts = time.time() + 15, []
    while time.time() < end and not any("in progress" in x for x in texts):
        texts = [httpx.get(f"{MAILPIT}/message/{m['id']}").json()["Text"]
                 for m in mailpit_messages(c["email"], 0) if "status update" in m["subject"]]
        time.sleep(0.5)
    assert any("in progress" in x and "/citizen" in x for x in texts), texts


def test_complaint_without_an_account_is_refused():
    with httpx.Client(base_url=API, verify=False, timeout=20) as anonymous:  # no citizen login
        body = {"name": "Test Citizen", "mobile": "9876500012", "email": "x@example.com", "language": "en",
                "channel": "TEXT", "complaint_text": "Garbage has not been collected in our street for a week.",
                "category_id": "C006", "consent": True}
        r = anonymous.post("/grievances", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
        assert r.status_code == 401
        assert anonymous.post("/grievances/draft", json={"text": "Water is not coming since 3 days",
                                                         "language": "en"}).status_code == 401


def test_complaint_uses_the_accounts_own_mobile():
    mine = f"93{uuid.uuid4().int % 10**8:08d}"
    token = citizen_token(mine)
    body = {"name": "Test Citizen", "mobile": "9000000999", "email": "x@example.com", "language": "en",
            "channel": "TEXT", "complaint_text": "Garbage has not been collected in our street for a week.",
            "category_id": "C006", "consent": True}
    r = client.post("/grievances", json=body, headers={**h(token), "Idempotency-Key": uuid.uuid4().hex})
    assert r.status_code == 201, r.text
    mine_list = client.get("/grievances/mine", headers=h(token)).json()
    assert r.json()["grievance_id"] in [g["grievance_id"] for g in mine_list]  # filed under the account's number


def test_complaint_without_email_is_refused():
    body = {"name": "Test Citizen", "mobile": "9876500011", "language": "en", "channel": "TEXT",
            "complaint_text": "Garbage has not been collected in our street for a week.", "category_id": "C006",
            "consent": True}
    assert client.post("/grievances", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).status_code == 422


def test_staff_endpoints_need_login_and_bad_tokens_fail():
    assert client.get("/grievances").status_code == 401
    assert client.get("/grievances", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    citizen_like = client.get("/grievances", headers=h("eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0."))  # alg=none trick
    assert citizen_like.status_code == 401


def test_refresh_rotation_and_reuse_detection():
    c2 = httpx.Client(base_url=API, verify=False)
    pw = creds()["officer.pwd"]
    r = c2.post("/auth/login", json={"username": "officer.pwd", "password": pw})
    step = r.json()
    store = totp_store()
    if step["next_step"] == "done":
        pass  # 2-step code switched off: already signed in (refresh cookie set)
    elif step["next_step"] == "enroll":
        secret = c2.post("/auth/totp/setup", json={"step_token": step["step_token"]}).json()["secret"]
        store["officer.pwd"] = secret
        (SECRETS / "totp_secrets.json").write_text(json.dumps(store))
        r = c2.post("/auth/totp/confirm", json={"step_token": step["step_token"], "code": pyotp.TOTP(secret).now()})
    else:
        time.sleep(31 - time.time() % 30)
        step = c2.post("/auth/login", json={"username": "officer.pwd", "password": pw}).json()
        r = c2.post("/auth/login/totp", json={"step_token": step["step_token"],
                                              "code": pyotp.TOTP(store["officer.pwd"]).now()})
    assert r.status_code == 200, r.text
    first = c2.cookies.get("tm_refresh")
    assert c2.post("/auth/refresh").status_code == 200
    assert c2.cookies.get("tm_refresh") != first
    c3 = httpx.Client(base_url=API, verify=False, cookies={"tm_refresh": first})
    assert c3.post("/auth/refresh").status_code == 401  # old token reused -> refused
    assert c2.post("/auth/refresh").status_code == 401  # ...and the whole family is now revoked


def test_wrong_password_locks_account():
    # Lock the judge account, then unlock it in the DB afterwards (test-only).
    psql("DELETE FROM rate_limit_counters WHERE key = 'login:user:judge.demo'")  # earlier runs in this window
    for _ in range(5):
        client.post("/auth/login", json={"username": "judge.demo", "password": "wrong-password-123"})
    r = client.post("/auth/login", json={"username": "judge.demo", "password": creds()["judge.demo"]})
    assert r.status_code == 423
    psql("UPDATE staff_users SET locked_until = NULL, failed_logins = 0 WHERE username = 'judge.demo'")


def test_audit_chain_verifies_and_detects_tampering():
    sup = login("supervisor")
    client.post("/trust/audit/checkpoint", headers=h(sup))
    ok = client.get("/trust/audit/verify", headers=h(sup)).json()
    assert ok["ok"] is True and ok["rows_checked"] > 10
    # The app cannot edit audit rows (trigger). Show a direct DB attack is still detected:
    row_id = psql("SELECT id FROM audit_log ORDER BY id LIMIT 1 OFFSET 3")
    original = psql(f"SELECT summary FROM audit_log WHERE id = {row_id}")
    with pytest.raises(subprocess.CalledProcessError):
        psql(f"UPDATE audit_log SET summary = 'hacked' WHERE id = {row_id}")  # refused by trigger
    psql("ALTER TABLE audit_log DISABLE TRIGGER audit_log_append_only")
    try:
        psql(f"UPDATE audit_log SET summary = 'hacked' WHERE id = {row_id}")
        bad = client.get("/trust/audit/verify", headers=h(sup)).json()
        assert bad["ok"] is False and bad["first_bad_record"] == int(row_id)
    finally:
        safe = original.replace("'", "''")
        psql(f"UPDATE audit_log SET summary = '{safe}' WHERE id = {row_id}")
        psql("ALTER TABLE audit_log ENABLE TRIGGER audit_log_append_only")
    assert client.get("/trust/audit/verify", headers=h(sup)).json()["ok"] is True


def test_audit_rows_have_the_8_fields():
    rows = client.get("/audit", params={"limit": 60}, headers=h(login("supervisor"))).json()
    ai = [r for r in rows if r["actor_type"] == "AI_SYSTEM"]
    assert ai, "expected AI_SYSTEM rows from the agents"
    for r in ai:
        for key in ("actor_type", "time", "agent", "model", "confidence", "action", "record", "rules", "summary"):
            assert key in r
        assert r["agent"] in {"intake", "memory", "duplicate", "policy", "prediction", "action"}
    assert any(r["agent"] == "policy" and r["model"] == "opa" for r in ai)


def test_per_mobile_spam_limit():
    mobile = f"95{uuid.uuid4().int % 10**8:08d}"
    for _ in range(5):
        new_complaint(mobile=mobile)
    body = {"name": "Spam", "mobile": mobile, "complaint_text": "Sixth complaint in one hour.", "category_id": "C006",
            "confidence": 0.9, "consent": True, "email": "citizen.test@example.com"}
    assert client.post("/grievances", json=body).status_code == 429
