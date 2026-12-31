# Installation Guide · Takrar Mitra (team "3 Agents")

Live site (no install needed): **https://takrarmitra.duckdns.org** · API docs: https://takrarmitra.duckdns.org/api/docs

All paths below are relative to the repository root. The same code is also copied, for the judges, into `3_Agents/01_Source_Code/`.

## Option A: one command (recommended)

Needs only **Docker Desktop** (8 GB RAM or more).

```bash
git clone https://github.com/Hemanth123-gen/TARKAR_MITRA.git
cd TARKAR_MITRA
./start.sh                                             # Mac / Linux / Git Bash
powershell -ExecutionPolicy Bypass -File .\start.ps1   # Windows PowerShell
```

The first run:
1. creates fresh secrets in a local `.env` (never committed),
2. builds and starts all services (web, API, PostgreSQL + pgvector, OPA, Caddy, n8n, Mailpit, Ollama),
3. downloads the AI models (about 3 GB),
4. adds demo staff accounts and demo cases. Demo logins are written to `secrets/` (ignored by Git).

Then open **https://localhost** and accept the local certificate once.

Voice needs the GPU worker (Option C). Without it, citizens can still type.

## Option B: step by step (developers)

```bash
# 1. Python environment (needs uv). On Linux/Mac use .venv/bin/python
cd backend && uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt && cd ..

# 2. Settings and secrets (see Environment_Configuration.md). Never commit .env
cp .env.example .env
(cd backend && .venv/Scripts/python -m app.security.signing_keys --write-env ../.env)
backend/.venv/Scripts/python scripts/make_worker_certs.py

# 3. Start the services and add demo data
docker compose -f infra/docker/docker-compose.yml --env-file .env up -d --build
curl -k https://localhost/api/v1/health/ready
backend/.venv/Scripts/python scripts/seed_database.py

# 4. AI models, if Ollama runs on your own computer
for m in qwen3:4b-instruct-2507-q4_K_M gemma3:4b bge-m3 qwen3:1.7b; do ollama pull $m; done
```

Frontend only (hot reload): `cd frontend && npm ci && npm run dev`.

## Option C: GPU voice worker (optional)

Runs on a computer with an NVIDIA GPU and connects to the server over a certificate-protected secure WebSocket.

```bash
cd ai-worker
uv venv --python 3.12 .venv && uv pip install -r requirements.txt
# set WORKER_SERVER_URL and WORKER_TOKEN in ai-worker/.env (see Environment_Configuration.md)
.venv/Scripts/python -m worker.main
```

Full guide: `docs/deployment.md` (server, HTTPS, GPU worker, backups) and `docs/operations.md`.

## Run the tests

```bash
backend/.venv/Scripts/python -m pytest tests/unit -q               # 442 unit tests
LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q   # full app tests (app must be running)
docker run --rm -v "$PWD/policies:/p" openpolicyagent/opa:1.23.3-static test /p/rego /p/tests -v   # 85 policy tests
backend/.venv/Scripts/ruff check backend/app tests scripts ai-worker
```

## Useful addresses (local)

| What | Address |
| :--- | :--- |
| Web app | https://localhost |
| API docs (Swagger) | https://localhost/api/docs |
| Health check | https://localhost/api/v1/health/ready |
| Test e-mail inbox | https://localhost/ops/mailpit/ (login in `secrets/ops_credentials.txt`) |

## Troubleshooting

| Problem | Fix |
| :--- | :--- |
| Browser warns about the certificate | Normal on localhost. Accept once. |
| AI answers are slow or the case goes to human review | Ollama/GPU worker not running. This is the safe fallback: the system never guesses. |
| Voice button says "type instead" | The GPU worker is not connected. Typing works fully. |
| Port 443 busy | Stop the other web server, or change the Caddy ports in `infra/docker/docker-compose.yml`. |
