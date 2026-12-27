#!/usr/bin/env bash
# Takrar Mitra - ONE command to run the whole app on any laptop with Docker (Mac / Linux / Windows Git Bash):
#
#     ./start.sh              (Windows PowerShell: .\start.ps1)
#
# First run: creates .env with fresh secrets for THIS laptop (never committed), builds and starts every service,
# downloads the AI models, creates demo staff + tickets. Later runs just start the stack again (secrets kept).
# Then open https://localhost  (the browser warns once about the local certificate: that is expected).
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1   # Git Bash: do not rewrite container paths

say() { printf '\n== %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || fail "Docker is not installed: get Docker Desktop from https://docs.docker.com/get-docker/"
docker info >/dev/null 2>&1 || fail "Docker is not running: start Docker Desktop and run ./start.sh again"
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is needed (it comes with Docker Desktop)"

HOST_OLLAMA=0
if curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then HOST_OLLAMA=1; fi

if [ ! -f .env ]; then
  say "1/5 Creating .env with fresh secrets for this laptop (git-ignored, nothing printed)"
  docker run --rm -i -e HOST_OLLAMA="$HOST_OLLAMA" python:3.12-alpine \
    python -c "$(cat scripts/quickstart/make_env.py)" < .env.example > .env.new
  OPS_PW=$(docker run --rm python:3.12-alpine python -c "import secrets; print(secrets.token_urlsafe(18))")
  OPS_HASH=$(docker run --rm caddy:2.11.9-alpine caddy hash-password --plaintext "$OPS_PW")
  case "$OPS_HASH" in '$2'*) ;; *) rm -f .env.new; fail "could not create the operations password";; esac
  printf "OPS_PASSWORD_HASH='%s'\n" "$OPS_HASH" >> .env.new
  mv .env.new .env
  mkdir -p secrets
  printf 'Operations screens (Mailpit inbox): https://localhost/ops/mailpit/\nuser: ops\npassword: %s\n' \
    "$OPS_PW" > secrets/ops_credentials.txt
  chmod 600 .env secrets/ops_credentials.txt 2>/dev/null || true
  unset OPS_PW OPS_HASH
else
  say "1/5 .env already exists: keeping its secrets"
fi

if [ -d infra/caddy/worker-ca.crt ]; then   # folder left by an earlier failed run (Docker made it): clean up
  docker compose -f infra/docker/docker-compose.yml --env-file .env rm -sf caddy >/dev/null 2>&1 || true
  rm -rf infra/caddy/worker-ca.crt
fi
if [ ! -f infra/caddy/worker-ca.crt ]; then
  say "1b Creating the private certificates for the AI worker link (git-ignored)"
  REPO="$(pwd -W 2>/dev/null || pwd)"   # Git Bash: C:/... path for Docker Desktop
  docker run --rm -v "$REPO:/w" -w /w -e HOME=/tmp --user "$(id -u):$(id -g)" python:3.12-alpine \
    sh -c "pip install --quiet --user --disable-pip-version-check cryptography==51.0.1 && python scripts/make_worker_certs.py" \
    || fail "could not create the worker certificates"
fi

COMPOSE=(docker compose -f infra/docker/docker-compose.yml --env-file .env)

say "2/5 Building and starting the services (first time: 10-20 minutes)"
"${COMPOSE[@]}" up -d --build

if grep -q '^LLM_BACKUP_URL=http://ollama:11434' .env; then
  say "3/5 Starting the AI model server and downloading the models (first time: ~3 GB)"
  "${COMPOSE[@]}" --profile server up -d ollama ollama-pull
else
  say "3/5 Using the Ollama already running on this laptop (models: see README, 'ollama pull ...')"
fi

say "4/5 Waiting for the app to be ready"
for _ in $(seq 1 120); do
  if curl -skf https://localhost/api/v1/health/ready >/dev/null 2>&1; then READY=1; break; fi
  sleep 5
done
[ "${READY:-0}" = 1 ] || fail "the app did not become ready in 10 minutes; see: docker compose -f infra/docker/docker-compose.yml logs api"

say "5/5 Creating demo staff accounts and demo tickets (only the first time)"
mkdir -p secrets
CREDS=$("${COMPOSE[@]}" exec -T api python -m app.mock.mock_data_service staff)
if [ -n "${CREDS// }" ]; then
  printf '%s\n' "$CREDS" >> secrets/staff_credentials.txt
  chmod 600 secrets/staff_credentials.txt 2>/dev/null || true
fi
unset CREDS
"${COMPOSE[@]}" exec -T api python -m app.mock.mock_data_service tickets >/dev/null

cat <<'DONE'

Takrar Mitra is running.
  Citizen app        https://localhost
  Officer login      https://localhost/login     (passwords: secrets/staff_credentials.txt)
  Trust centre       https://localhost/trust-centre
  Mailpit (SMS/mail) https://localhost/ops/mailpit/   (login: secrets/ops_credentials.txt)
Stop:   docker compose -f infra/docker/docker-compose.yml --env-file .env down
Voice speech-to-text needs the optional laptop AI worker (README, "AI worker"); without it the app asks to type.
DONE
