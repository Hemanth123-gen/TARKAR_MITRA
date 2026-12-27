# Takrar Mitra

Agentic AI grievance redressal for Marathi, Hindi and English. Team **3 Agents**, HackFusion 4.

> Main rule: the AI understands and talks; **Open Policy Agent decides**; plain code acts.

## Status

| Step | What | State |
|---|---|---|
| 1 | Skeleton: Docker Compose, Caddy HTTPS, FastAPI health, Postgres + pgvector, OPA, Mailpit | Done (local) |
| 2 | Database (Alembic) + verified official data loader + reference/search APIs | Done (local) |
| 4 | OPA policies (route, transition, access, notify, features) + 68 policy tests, 100% coverage | Done (local) |
| 3 | Government Core, staff login (Argon2id + TOTP + EdDSA), citizen OTP + tracking links, audit chain, outbox → Mailpit, demo seed | Done (local) |
| 5 | 6 agents in LangGraph (Intake → citizen confirm → Policy gate 1 → Memory ‖ Duplicate → Prediction → Policy gate 2 → Action), Postgres checkpointer, masked Langfuse tracing (off until keys) | Done (local); Langfuse waits for keys |
| 6 | Secure laptop GPU worker (outbound WebSocket, **mTLS + token**, port 8443), CPU backup Ollama on the server, inference gateway GPU → CPU → human review, duplicate LLM-check job runner | Done (local) |
| 9 | n8n work orders (signed both ways) → department inbox, SLA checker (75 % warning, escalation at deadline, sensitive → sensitive officer only), alerts, feature flags (OPA), demo clock, staging copy, Uptime Kuma, encrypted nightly backups + restore test, ops login | Done (local) |
| 14 | Trust & Scale Centre: audit verify + tamper demo, ASVS 5.0 L2 checklist, security scans, Locust load test, failure test | Done (local) |
| CI | GitHub Actions: lint, unit, OPA (100 %), live scenarios on the real stack, pip-audit, gitleaks, Semgrep, Trivy, SBOM, Cosign-signed image | Written; runs after the first push |
| 7 | Voice (IndicConformer mr/hi, faster-whisper en, Piper + cached prompts, VAD, barge-in) | Next |
| — | Web app (Next.js PWA: citizen chat + officer dashboard + Trust Centre page) | Last |

## Run on any laptop: one command

Needs only Docker Desktop (Windows / Mac / Linux). After `git clone`, from the repo folder:

```bash
./start.sh                                             # Mac / Linux / Git Bash
powershell -ExecutionPolicy Bypass -File .\start.ps1   # Windows PowerShell
```

The first run creates `.env` with fresh secrets for that laptop (never committed), builds and starts every
service, downloads the AI models (~3 GB, or uses Ollama if it already runs on the laptop), and creates demo staff
+ tickets. Then open https://localhost (accept the local certificate once). Logins are in `secrets/` (git-ignored).
Voice speech-to-text also needs the laptop AI worker (below); without it the app politely asks to type.

## Run locally, step by step (Windows / Linux)

Needs Docker Desktop and Python 3.12 (via `uv`).

```bash
cp .env.example .env            # then set POSTGRES_PASSWORD + OPS_PASSWORD_HASH (never commit .env)
(cd backend && .venv/Scripts/python -m app.security.signing_keys --write-env ../.env)   # all other secrets
backend/.venv/Scripts/python scripts/make_worker_certs.py                              # AI worker mTLS certs
docker compose -f infra/docker/docker-compose.yml --env-file .env up -d --build
curl -k https://localhost/api/v1/health/ready
```

- API docs: https://localhost/api/docs
- Mock inbox (Mailpit): https://localhost/ops/mailpit/ (ops login, see `secrets/ops_credentials.txt`)
- Operations, deployment, backups, demo-day checklist: [docs/operations.md](docs/operations.md)
- Security: [STRIDE threat model](docs/security/threat_model_stride.md), [incident plan](docs/security/incident_response.md), [privacy notice](docs/privacy_notice.md)

## AI models (laptop, Ollama)

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M gemma3:4b bge-m3 qwen3:1.7b
backend/.venv/Scripts/python scripts/run_bakeoff.py qwen3:4b-instruct-2507-q4_K_M gemma3:4b   # 60-complaint test
```

## Demo data

```bash
python scripts/seed_database.py   # staff accounts (passwords -> secrets/staff_credentials.txt, git-ignored) + demo tickets
```

## Tests

```bash
cd backend && uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt
cd .. && backend/.venv/Scripts/python -m pytest tests -q     # Linux: backend/.venv/bin/python
LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q   # end-to-end against the running stack
docker run --rm -v "$PWD/policies:/p" openpolicyagent/opa:1.23.3-static test /p/rego /p/tests -v
```

## Security notes

- Secrets live only in `.env` (git-ignored). `.env.example` shows names only.
- Postgres and OPA are on a private Docker network with no internet access and no public port.
- Official dataset files are never edited.

Licence: MIT.

## Deploy to the server (Ubuntu 24.04, from the laptop in Git Bash)

```bash
# first time: hardens the server (SSH key-only, firewall 22/80/443, fail2ban, auto security updates),
# installs Docker, creates fresh production secrets in ~/.takrar/prod.env (outside the repo), starts the stack
bash infra/deploy/deploy.sh <user>@<server-ip> <site-name> --setup

# later updates (secrets are kept)
bash infra/deploy/deploy.sh <user>@<server-ip> <site-name>
```
Production staff passwords are saved only on the laptop in `~/.takrar/prod_staff_credentials.txt`.
