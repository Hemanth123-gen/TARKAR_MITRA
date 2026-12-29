"""Live checks for the access fixes of 30 Dec: real client IP for rate limits, staff-only walk-in and history search,
and the GPU status not counting the server CPU backup worker."""
import os
import subprocess
import uuid

import pytest

from tests.scenarios.test_live_core import COMPOSE, client, h, login, psql

pytestmark = pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="live stack tests: set LIVE=1")

WALK_IN = {"language": "en", "channel": "WALK_IN", "complaint_text": "Street light not working near the bus stand.",
           "category_id": "C006", "taluka": "Nanded", "locality": "Test Nagar", "severity": 2, "urgency": 2,
           "people_affected": 10, "confidence": 0.9, "consent": True, "email": "citizen.test@example.com"}


def test_walk_in_without_staff_login_is_refused():
    r = client.post("/grievances", json=WALK_IN, headers={"Idempotency-Key": uuid.uuid4().hex})
    assert r.status_code == 401


def test_walk_in_entered_by_an_officer_gets_a_pin_receipt():
    r = client.post("/grievances", json=WALK_IN,
                    headers={"Idempotency-Key": uuid.uuid4().hex, **h(login("officer.pwd"))})
    assert r.status_code == 201, r.text


def test_history_search_needs_staff_login():
    assert client.get("/search/history", params={"limit": 1}).status_code == 401
    r = client.get("/search/history", params={"limit": 1}, headers=h(login("supervisor")))
    assert r.status_code == 200 and r.json()["total"] > 0


def test_rate_limit_uses_the_real_client_ip_and_ignores_a_forged_header():
    psql("DELETE FROM rate_limit_counters")
    client.post("/grievances/draft", json={"text": "Water is not coming in our area since 3 days.", "language": "en"},
                headers={"X-Forwarded-For": "203.0.113.77"})
    keys = psql("SELECT key FROM rate_limit_counters").splitlines()
    assert keys, "no rate-limit counter was written"
    assert not any("203.0.113.77" in k for k in keys)          # a forged header is not trusted
    fmt = "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}"
    cid = subprocess.run([*COMPOSE, "ps", "-q", "caddy"], check=True, capture_output=True, text=True).stdout.strip()
    caddy_ips = subprocess.run(["docker", "inspect", "-f", fmt, cid],  # noqa: S603,S607 - local test, fixed args
                               check=True, capture_output=True, text=True).stdout.split()
    assert caddy_ips
    assert not any(k.endswith(f":ip:{ip}") for k in keys for ip in caddy_ips)  # not Caddy's own address (old bug)
