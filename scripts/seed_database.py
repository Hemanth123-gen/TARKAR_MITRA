"""Creates demo staff accounts and demo tickets in the running stack.

Staff passwords are written ONLY to secrets/staff_credentials.txt (git-ignored); never printed.
Usage (from the repo root):  python scripts/seed_database.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "infra/docker/docker-compose.yml"), "--env-file", str(ROOT / ".env")]


def run_in_api(arg: str) -> str:
    cmd = [*COMPOSE, "exec", "-T", "api", "python", "-m", "app.mock.mock_data_service", arg]
    # fixed command list, no shell, arg is one of two literals: safe
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout  # noqa: S603


def main() -> int:
    creds = run_in_api("staff")
    secrets_dir = ROOT / "secrets"
    secrets_dir.mkdir(exist_ok=True)
    if creds.strip():
        with (secrets_dir / "staff_credentials.txt").open("a", encoding="utf-8") as f:
            f.write(creds)
        count = len(creds.strip().splitlines())
        print(f"{count} staff accounts created; passwords saved in secrets/staff_credentials.txt")
    else:
        print("Staff accounts already exist (nothing new).")
    tickets = run_in_api("tickets")
    print("Demo tickets:", tickets.strip() or "already present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
