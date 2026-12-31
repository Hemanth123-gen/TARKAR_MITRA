"""Runs the security scans from the plan and writes one summary for the Trust & Scale Centre (button 3).

    backend/.venv/Scripts/python scripts/run_security_scans.py        (needs Docker; same tools as CI)

Tools (pinned):
    pip-audit 2.10.1    known vulnerabilities in Python dependencies (backend + AI worker)
    gitleaks  v8.30.1   secrets accidentally written into the code
    Semgrep   1.190.0   static analysis (security rules for Python)
    Trivy     0.77.0    vulnerabilities in the Docker images we run (HIGH + CRITICAL)
Writes backend/app/trust_data/scans.json (counts only; full reports in scan-reports/, git-ignored).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scan-reports"
SUMMARY = ROOT / "backend" / "app" / "trust_data" / "scans.json"
ENV = {**os.environ, "MSYS_NO_PATHCONV": "1"}
IMAGES = ["takrar-api", "caddy:2.11.9-alpine", "pgvector/pgvector:1.0.0-pg16", "openpolicyagent/opa:1.23.3-static",
          "axllent/mailpit:v1.35.1", "n8nio/n8n:3.7.6", "ollama/ollama:0.40.26", "louislam/uptime-kuma:2.5.13-slim"]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV, **kw)  # noqa: S603


def pip_audit() -> dict:
    total, details = 0, {}
    for req in ("backend/requirements.txt", "ai-worker/requirements.txt"):
        r = run(["uvx", "pip-audit==2.10.1", "-r", str(ROOT / req), "-f", "json", "--progress-spinner", "off"])
        (OUT / f"pip-audit-{req.split('/')[0]}.json").write_text(r.stdout or r.stderr, encoding="utf-8")
        try:
            deps = json.loads(r.stdout)["dependencies"]
            vulns = [(d["name"], v["id"]) for d in deps for v in d.get("vulns", [])]
        except (ValueError, KeyError):
            return {"status": "error", "detail": (r.stderr or "")[-300:]}
        details[req] = [f"{n} {i}" for n, i in vulns]
        total += len(vulns)
    return {"status": "ok", "vulnerabilities": total, "findings": details}


def gitleaks() -> dict:
    r = run(["docker", "run", "--rm", "-v", f"{ROOT}:/repo:ro", "zricethezav/gitleaks:v8.30.1", "dir", "/repo",
             "--report-format", "json", "--report-path", "/dev/stdout", "--no-banner", "--exit-code", "0",
             "--redact"])
    try:
        found = json.loads(r.stdout or "[]")
    except ValueError:
        return {"status": "error", "detail": (r.stderr or "")[-300:]}
    # only files that would be committed count (git-ignored local secrets are expected to exist)
    tracked = [f for f in found if run(["git", "-C", str(ROOT), "check-ignore", "-q",
                                         f["File"].removeprefix("/repo/")]).returncode != 0]
    (OUT / "gitleaks.json").write_text(json.dumps(tracked, indent=1), encoding="utf-8")
    return {"status": "ok", "secrets_in_committable_files": len(tracked),
            "ignored_local_secret_files_seen": len(found) - len(tracked)}


def semgrep() -> dict:
    r = run(["docker", "run", "--rm", "-v", f"{ROOT}:/src:ro", "semgrep/semgrep:1.190.0", "semgrep", "scan",
             "--config", "p/python", "--config", "p/secrets", "--json", "--metrics", "off", "--quiet",
             "/src/backend/app", "/src/ai-worker/worker", "/src/scripts"])
    try:
        results = json.loads(r.stdout)["results"]
    except (ValueError, KeyError):
        return {"status": "error", "detail": (r.stderr or "")[-300:]}
    (OUT / "semgrep.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    sev: dict[str, int] = {}
    for x in results:
        s = x["extra"].get("severity", "INFO")
        sev[s] = sev.get(s, 0) + 1
    return {"status": "ok", "findings": len(results), "by_severity": sev,
            "rules": sorted({x["check_id"].split(".")[-1] for x in results})[:20]}


def trivy() -> dict:
    out = {}
    for image in IMAGES:
        r = run(["docker", "run", "--rm", "-v", "/var/run/docker.sock:/var/run/docker.sock",
                 "-v", "trivy-cache:/root/.cache", "aquasec/trivy:0.77.0", "image", "--quiet",
                 "--severity", "HIGH,CRITICAL", "--ignore-unfixed", "--format", "json", image], timeout=900)
        try:
            doc = json.loads(r.stdout)
        except ValueError:
            out[image] = {"status": "error", "detail": (r.stderr or "")[-200:]}
            continue
        counts = {"HIGH": 0, "CRITICAL": 0}
        for res in doc.get("Results", []):
            for v in res.get("Vulnerabilities") or []:
                counts[v["Severity"]] = counts.get(v["Severity"], 0) + 1
        out[image] = {"status": "ok", **counts}
        (OUT / f"trivy-{image.replace('/', '_').replace(':', '_')}.json").write_text(r.stdout, encoding="utf-8")
    return {"note": "HIGH/CRITICAL with a fix available (--ignore-unfixed)", "images": out}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    summary = {"generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
               "tools": {"pip-audit": "2.10.1", "gitleaks": "8.30.1", "semgrep": "1.190.0", "trivy": "0.77.0"}}
    for name, fn in (("dependencies", pip_audit), ("secrets", gitleaks), ("static_analysis", semgrep),
                     ("images", trivy)):
        print(f"running {name} ...", flush=True)
        summary[name] = fn()
    deps = summary["dependencies"].get("vulnerabilities", 0)
    secrets_found = summary["secrets"].get("secrets_in_committable_files", 0)
    our_image = summary["images"]["images"].get("takrar-api", {})
    summary["headline"] = {
        "dependency_vulnerabilities": deps, "secrets_in_code": secrets_found,
        "our_api_image_high_critical": our_image.get("HIGH", 0) + our_image.get("CRITICAL", 0),
    }
    SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary["headline"], indent=2))


if __name__ == "__main__":
    main()
