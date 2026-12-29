"""Set up Uptime Kuma on the server: admin account, monitors, public status page. Safe to run again.

The Kuma dashboard is never public: this script reaches it through an SSH tunnel
(ssh -L 13001:127.0.0.1:3001 ...). Only the read-only status page is public, at https://status.<site>/.

Run (Git Bash, from the repo root):
    ssh -i ~/.ssh/takrar-prod -N -L 13001:127.0.0.1:3001 takrar@<server-ip> &
    uv run --no-project --with "python-socketio[client]==5.14.0" python scripts/setup_uptime_kuma.py <site>

The admin password is generated once and kept ONLY on this laptop: ~/.takrar/prod_kuma_credentials.txt
(never printed). Monitors use the private Docker network names (api, opa, n8n, ollama) plus one public
HTTPS check, so the page shows both "is the site reachable" and "which part is down".
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import threading
import time
import urllib.request
from pathlib import Path

import socketio

KUMA = os.environ.get("KUMA_URL", "http://127.0.0.1:13001")  # tunnel port (3001 = the laptop's own Kuma)
# KUMA_CREDS: the laptop's own local Kuma keeps its own password file, never the production one
CREDS = Path(os.environ.get("KUMA_CREDS", Path.home() / ".takrar" / "prod_kuma_credentials.txt"))
SLUG = "takrar"


def monitors(site: str) -> list[dict]:
    base = {"type": "http", "method": "GET", "interval": 60, "retryInterval": 30, "maxretries": 2,
            "resendInterval": 0, "timeout": 30, "accepted_statuscodes": ["200-299"], "notificationIDList": {},
            "ignoreTls": False, "upsideDown": False, "expiryNotification": True, "maxredirects": 3,
            "active": True, "conditions": [], "kafkaProducerBrokers": [], "kafkaProducerSaslOptions": {},
            "rabbitmqNodes": []}
    return [
        {**base, "name": "Website (public HTTPS)", "url": f"https://{site}/api/v1/health/ready"},
        {**base, "name": "API + database", "url": "http://api:8000/api/v1/health/ready"},
        {**base, "name": "Policy engine (OPA)", "url": "http://opa:8181/health"},
        {**base, "name": "Department workflows (n8n)", "url": "http://n8n:5678/healthz"},
        {**base, "name": "CPU backup AI (Ollama)", "url": "http://ollama:11434/api/tags"},
        {**base, "name": "AI tracing (Langfuse, self-hosted)", "url": "http://langfuse-web:3000/api/public/health"},
        {**base, "type": "keyword", "name": "GPU AI worker (laptop)", "url": "http://api:8000/api/v1/health/ai",
         "keyword": '"gpu_worker":"online"', "invertKeyword": False},
    ]


def local_monitors(site: str) -> list[dict]:
    """The laptop stack (site 'localhost') has no public HTTPS address and no Langfuse: leave those two out."""
    skip = {"Website (public HTTPS)", "AI tracing (Langfuse, self-hosted)"}
    return [m for m in monitors(site) if site != "localhost" or m["name"] not in skip]


def password() -> str:
    if CREDS.exists():
        for line in CREDS.read_text(encoding="utf-8").splitlines():
            if line.startswith("password: "):
                return line.removeprefix("password: ").strip()
    pw = secrets.token_urlsafe(18)
    CREDS.parent.mkdir(parents=True, exist_ok=True)
    CREDS.write_text("Uptime Kuma admin (dashboard only through the SSH tunnel: http://127.0.0.1:13001)\n"
                     f"user: admin\npassword: {pw}\n", encoding="utf-8")
    CREDS.chmod(0o600)
    return pw


def choose_database() -> None:
    """Kuma 2 first start: pick the built-in SQLite database (no extra server). Kuma then restarts itself."""
    def info() -> dict:
        with urllib.request.urlopen(f"{KUMA}/setup-database-info", timeout=10) as r:  # noqa: S310 - our tunnel
            return json.load(r)
    if not info().get("needSetup"):
        return
    req = urllib.request.Request(f"{KUMA}/setup-database", method="POST",  # noqa: S310 - our tunnel
                                 data=json.dumps({"dbConfig": {"type": "sqlite"}}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30):  # noqa: S310 - our tunnel
        pass
    print("database: SQLite chosen, waiting for Kuma to restart")
    for _ in range(60):
        time.sleep(3)
        try:
            with urllib.request.urlopen(f"{KUMA}/api/entry-page", timeout=5):  # noqa: S310 - our tunnel
                return
        except OSError:
            continue
    sys.exit("Kuma did not come back after the database setup")


def main(site: str) -> None:
    choose_database()
    sio = socketio.Client(reconnection=False)
    current: dict[str, int] = {}  # monitor name -> id
    got_list = threading.Event()

    @sio.on("monitorList")
    def _monitor_list(data):  # Kuma pushes the full list after login and after every change
        current.clear()
        current.update({m["name"]: m["id"] for m in data.values()})
        got_list.set()

    sio.connect(KUMA, transports=["websocket"], wait_timeout=15)  # no Origin header: Kuma's check allows that
    pw = password()
    if sio.call("needSetup", timeout=15):
        r = sio.call("setup", ("admin", pw), timeout=30)
        print("admin account:", "created" if r.get("ok") else f"FAILED {r.get('msg')}")
    r = sio.call("login", {"username": "admin", "password": pw, "token": ""}, timeout=30)
    if not r.get("ok"):
        sys.exit(f"login failed: {r.get('msg')} (credentials file: {CREDS})")
    got_list.wait(10)

    wanted = local_monitors(site)
    for m in wanted:
        if m["name"] in current:
            print("monitor exists:", m["name"])
            continue
        got_list.clear()
        r = sio.call("add", m, timeout=30)
        print("monitor added: " if r.get("ok") else "monitor FAILED: ", m["name"], "" if r.get("ok") else r.get("msg"))
        got_list.wait(10)

    for _ in range(20):  # Kuma pushes the new list a little after "add": wait until every monitor has its id
        if all(m["name"] in current for m in wanted):
            break
        time.sleep(0.5)
    r = sio.call("addStatusPage", ("Takrar Mitra status", SLUG), timeout=30)
    print("status page:", "created" if r.get("ok") else f"already there ({r.get('msg')})")
    group = [{"name": "Takrar Mitra services",
              "monitorList": [{"id": current[m["name"]]} for m in wanted if m["name"] in current]}]
    config = {"slug": SLUG, "title": "Takrar Mitra status",
              "description": "Live health of the Takrar Mitra grievance system (Nanded district pilot).",
              "icon": "/icon.svg", "theme": "auto", "published": True, "showTags": False,
              "domainNameList": [], "customCSS": "", "footerText": "Checked every 60 seconds.",
              "showPoweredBy": False, "analyticsType": None, "analyticsId": None, "analyticsScriptUrl": None,
              "showCertificateExpiry": True,
              "autoRefreshInterval": 60}
    r = sio.call("saveStatusPage", (SLUG, config, "/icon.svg", group), timeout=30)
    print("status page monitors:", f"{len(group[0]['monitorList'])} shown" if r.get("ok") else f"FAILED {r.get('msg')}")
    print(f"done. Dashboard (tunnel only): {KUMA}   Public page: https://status.{site}/")
    sio.disconnect()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: setup_uptime_kuma.py <site-address>")
    main(sys.argv[1])
