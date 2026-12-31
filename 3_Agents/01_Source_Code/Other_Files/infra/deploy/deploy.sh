#!/usr/bin/env bash
# Takrar Mitra - deploy from the laptop (Git Bash) to the server over SSH.
#
#   First time : bash infra/deploy/deploy.sh <user>@<server-ip> <site-address> --setup
#   Updates    : bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>
#   Staging    : TARGET=staging bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>
#   Rollback   : REF=v1.0-round2 bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>   (any git tag/commit)
#
# Safety (plan section 10): CI must be green for the commit being deployed (SKIP_CI_CHECK=1 only before the
# GitHub repo exists), and the database is backed up (encrypted) before every production deploy.
#
# <site-address> = the HTTPS name, e.g. takrarmitra.duckdns.org (Caddy gets the certificate itself).
#
# Secrets: the server's .env is created ONCE on the laptop at ~/.takrar/prod.env (outside the repo,
# never committed), with fresh keys that differ from the laptop's. Nothing secret is printed.
set -euo pipefail

HOST="${1:?usage: deploy.sh user@ip site-address [--setup]}"
SITE="${2:?usage: deploy.sh user@ip site-address [--setup]}"
SETUP="${3:-}"
TARGET="${TARGET:-production}"   # TARGET=staging -> separate copy at https://<site>/staging/ (own DB + secrets)
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
KEY="$HOME/.ssh/takrar-prod"
PROD_DIR="$HOME/.takrar"
if [ "$TARGET" = "staging" ]; then
  PROD_ENV="$PROD_DIR/staging.env"; APP_DIR=/opt/takrar-staging
else
  PROD_ENV="$PROD_DIR/prod.env"; APP_DIR=/opt/takrar
fi
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 "$HOST")
SCP=(scp -i "$KEY" -o StrictHostKeyChecking=accept-new)
if [ "$TARGET" = "staging" ]; then
  COMPOSE="docker compose -p takrar-staging -f infra/docker/docker-compose.yml -f infra/docker/docker-compose.staging.yml --env-file .env"
else
  # production adds self-hosted Langfuse (traces stay on this Mumbai server)
  COMPOSE="docker compose -f infra/docker/docker-compose.yml -f infra/docker/docker-compose.langfuse.yml --env-file .env --profile server"
fi
log() { echo -e "\n=== $* ==="; }
PY="$ROOT/backend/.venv/Scripts/python"; [ -x "$PY" ] || PY="$ROOT/backend/.venv/bin/python"

log "CI gate: tests + scans must be green for what we deploy"
if [ "${SKIP_CI_CHECK:-0}" = "1" ]; then
  echo "skipped on request (SKIP_CI_CHECK=1)"
elif ! git -C "$ROOT" rev-parse --verify -q "${REF:-HEAD}" >/dev/null || ! git -C "$ROOT" remote get-url origin >/dev/null 2>&1; then
  echo "no git commit/remote yet -> cannot check CI. Push to GitHub first, or run with SKIP_CI_CHECK=1"; exit 1
else
  SHA=$(git -C "$ROOT" rev-parse "${REF:-HEAD}")
  if [ -z "${REF:-}" ] && [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
    echo "working tree has uncommitted changes: commit + push them so CI tests exactly what is deployed"; exit 1
  fi
  RESULT=$(gh run list --commit "$SHA" --workflow ci --json conclusion --limit 1 --jq '.[0].conclusion' 2>/dev/null || true)
  [ "$RESULT" = "success" ] || { echo "CI for ${SHA:0:8} is '${RESULT:-not found}', not success -> refusing to deploy"; exit 1; }
  echo "CI passed for ${SHA:0:8}"
fi

log "Check SSH login"
"${SSH[@]}" 'echo "logged in as $(whoami) on $(hostname) ($(uname -m))"'

if [ "$SETUP" = "--setup" ]; then
  log "One-time server setup + hardening"
  "${SCP[@]}" "$ROOT/infra/deploy/server_setup.sh" "$HOST:/tmp/server_setup.sh"
  "${SSH[@]}" 'sudo bash /tmp/server_setup.sh "$(whoami)" && rm -f /tmp/server_setup.sh'
fi

log "Production .env (created once, kept outside the repo)"
mkdir -p "$PROD_DIR"; chmod 700 "$PROD_DIR"
if [ ! -f "$PROD_ENV" ]; then
  NEW_ENV="$PROD_ENV.partial"; rm -f "$NEW_ENV"
  PGPASS=$("$PY" -c "import secrets; print(secrets.token_urlsafe(32))")
  cat >"$NEW_ENV" <<EOF
ENVIRONMENT=production
SITE_ADDRESS=$SITE
POSTGRES_USER=takrar
POSTGRES_PASSWORD=$PGPASS
POSTGRES_DB=takrar
PUBLIC_BASE_URL=https://$SITE
CORS_ORIGINS=https://$SITE
DEMO_MODE=true
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
# server: no direct laptop URL; the laptop joins as the mTLS GPU worker. CPU backup = the ollama container.
LLM_PRIMARY_URL=
LLM_BACKUP_URL=http://ollama:11434
EOF
  (cd "$ROOT/backend" && "$PY" -m app.security.signing_keys --write-env "$NEW_ENV" >/dev/null)
  # login for operations screens (Mailpit): password kept only on this laptop
  OPS_PW=$("$PY" -c "import secrets; print(secrets.token_urlsafe(18))")
  # bcrypt (cost 14, what Caddy itself uses); runs via uv, so Docker Desktop is not needed on the laptop
  OPS_HASH=$(printf %s "$OPS_PW" | uv run --quiet --no-project --with bcrypt==4.3.0 python -c \
    "import sys,bcrypt; print(bcrypt.hashpw(sys.stdin.buffer.read(), bcrypt.gensalt(14)).decode())")
  case "$OPS_HASH" in '$2'*) ;; *) echo "could not hash the ops password"; rm -f "$NEW_ENV"; exit 1;; esac
  printf "OPS_USER=ops\nOPS_PASSWORD_HASH='%s'\nOPS_ALLOW_CIDRS=0.0.0.0/0 ::/0\n" "$OPS_HASH" >>"$NEW_ENV"
  printf 'https://%s/ops/mailpit/\nuser: ops\npassword: %s\n' "$SITE" "$OPS_PW" >"$PROD_DIR/prod_ops_credentials.txt"
  chmod 600 "$PROD_DIR/prod_ops_credentials.txt"; unset OPS_PW OPS_HASH
  mv "$NEW_ENV" "$PROD_ENV"
  echo "created $PROD_ENV with fresh secrets (ops login in $PROD_DIR/prod_ops_credentials.txt)"
else
  # keep secrets; only update the site name if it changed
  sed -i "s|^SITE_ADDRESS=.*|SITE_ADDRESS=$SITE|; s|^PUBLIC_BASE_URL=.*|PUBLIC_BASE_URL=https://$SITE|; s|^CORS_ORIGINS=.*|CORS_ORIGINS=https://$SITE|" "$PROD_ENV"
  echo "reusing $PROD_ENV (secrets unchanged)"
fi
chmod 600 "$PROD_ENV"

if [ "$TARGET" != "staging" ]; then
  log "Self-hosted Langfuse secrets (added once; admin login only on this laptop)"
  "$PY" - "$PROD_ENV" "$SITE" "$PROD_DIR/prod_langfuse_credentials.txt" <<'PYEOF'
import secrets, sys
from pathlib import Path
env, site, creds = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
lines = env.read_text(encoding="utf-8").splitlines()
have = {l.split("=", 1)[0]: l.split("=", 1)[1] for l in lines if "=" in l and not l.startswith("#")}
tok = lambda n=32: secrets.token_urlsafe(n)
want = {
    "LANGFUSE_DB_PASSWORD": tok(), "LANGFUSE_SALT": tok(), "LANGFUSE_ENCRYPTION_KEY": secrets.token_hex(32),
    "LANGFUSE_NEXTAUTH_SECRET": tok(), "LANGFUSE_CLICKHOUSE_PASSWORD": tok(), "LANGFUSE_MINIO_PASSWORD": tok(),
    "LANGFUSE_REDIS_PASSWORD": tok(), "LANGFUSE_ADMIN_EMAIL": f"admin@{site}", "LANGFUSE_ADMIN_PASSWORD": tok(18),
    "LANGFUSE_PUBLIC_KEY": "pk-lf-" + secrets.token_hex(16), "LANGFUSE_SECRET_KEY": "sk-lf-" + secrets.token_hex(16),
}
added = [k for k, v in want.items() if not have.get(k)]
keep = [l for l in lines if not (l.split("=", 1)[0] in added)]      # drop empty placeholders we fill
keep += [f"{k}={want[k]}" for k in added]
env.write_text("\n".join(keep) + "\n", encoding="utf-8", newline="\n")  # LF even on Windows
if "LANGFUSE_ADMIN_PASSWORD" in added or not creds.exists():
    final = {**have, **{k: want[k] for k in added}}
    creds.write_text(f"https://langfuse.{site}/\nuser: {final['LANGFUSE_ADMIN_EMAIL']}\n"
                     f"password: {final['LANGFUSE_ADMIN_PASSWORD']}\n", encoding="utf-8", newline="\n")
print(f"{len(added)} Langfuse settings added" if added else "Langfuse secrets already present")
PYEOF
  chmod 600 "$PROD_DIR/prod_langfuse_credentials.txt" "$PROD_ENV"
fi

log "AI worker certificates (private CA stays on this laptop; only the CA certificate is uploaded)"
(cd "$ROOT" && "$PY" scripts/make_worker_certs.py)
(cd "$ROOT" && "$PY" scripts/make_worker_certs.py --name cpu-worker)   # the server's CPU backup worker

if [ "$TARGET" != "staging" ]; then
  log "Speech models for the server CPU backup worker (uploaded once; ~0.7 GB)"
  "${SSH[@]}" "sudo mkdir -p /opt/takrar-models/indic/assets /opt/takrar-models/worker-certs && sudo chown -R \$(whoami) /opt/takrar-models/indic"
  if ! "${SSH[@]}" "test -s /opt/takrar-models/indic/indic_encoder_int8.onnx"; then
    SNAP=$(ls -d "$HOME"/.cache/huggingface/hub/models--ai4bharat--indic-conformer-600m-multilingual/snapshots/*/ 2>/dev/null | head -1)
    INT8="$HOME/.cache/huggingface/hub/models--ai4bharat--indic-conformer-600m-multilingual/indic_encoder_int8.onnx"
    if [ -n "$SNAP" ] && [ -s "$INT8" ]; then
      "${SCP[@]}" "$SNAP/assets/preprocessor.ts" "$SNAP/assets/ctc_decoder.onnx" "$SNAP/assets/vocab.json" \
        "$SNAP/assets/language_masks.json" "$HOST:/opt/takrar-models/indic/assets/"
      "${SCP[@]}" "$INT8" "$HOST:/opt/takrar-models/indic/indic_encoder_int8.onnx"
      echo "IndicConformer (int8) uploaded"
    else
      echo "WARNING: IndicConformer int8 not on this laptop (run: cd ai-worker && .venv/Scripts/python -m worker.stt.quantize_indic)"
    fi
  fi
  # the container user (uid 10002) is the only reader of its private key
  "${SCP[@]}" "$ROOT/ai-worker/certs/cpu-worker.crt" "$ROOT/ai-worker/certs/cpu-worker.key" "$HOST:/tmp/"
  "${SSH[@]}" "sudo install -o 10002 -g 10002 -m 644 /tmp/cpu-worker.crt /opt/takrar-models/worker-certs/cpu-worker.crt && sudo install -o 10002 -g 10002 -m 600 /tmp/cpu-worker.key /opt/takrar-models/worker-certs/cpu-worker.key && rm -f /tmp/cpu-worker.crt /tmp/cpu-worker.key"
fi

if [ "$TARGET" != "staging" ]; then
  log "Encrypted database backup BEFORE changing anything (plan rule 4)"
  if "${SSH[@]}" "test -s $APP_DIR/.backup_key && cd $APP_DIR && $COMPOSE ps -q postgres | grep -q ."; then
    "${SSH[@]}" "bash $APP_DIR/infra/deploy/backup.sh"
  else
    echo "first deploy: nothing to back up yet"
  fi
fi

log "Upload code ${REF:+(version $REF) }(no secrets, no virtualenvs, no git history)"
# top-level folders are anchored with ./ - a bare name would also drop backend/app/database/models
# clean tree each time (no stale files); keep .env, backup key and the migration files the DB already ran
"${SSH[@]}" "mkdir -p /tmp/takrar-mig && cp -a $APP_DIR/backend/app/database/migrations/versions/*.py /tmp/takrar-mig/ 2>/dev/null; \
  find $APP_DIR -mindepth 1 -maxdepth 1 ! -name .env ! -name .backup_key -exec rm -rf {} +"
if [ -n "${REF:-}" ]; then
  git -C "$ROOT" archive --format=tar.gz "$REF" | "${SSH[@]}" "tar -xzf - -C $APP_DIR"
  "${SCP[@]}" "$ROOT/infra/caddy/worker-ca.crt" "$HOST:$APP_DIR/infra/caddy/worker-ca.crt"   # git-ignored file
else
  tar -C "$ROOT" -czf - \
    --exclude=.git --exclude=.env --exclude='.env.*' --exclude=./secrets --exclude=.venv \
    --exclude=__pycache__ --exclude=.pytest_cache --exclude=.ruff_cache --exclude=node_modules --exclude=.next \
    --exclude='*.pem' --exclude='*.key' --exclude=./models --exclude=./ai-worker/certs --exclude=./scan-reports \
    --exclude=./scripts/load_test/results \
    . | "${SSH[@]}" "tar -xzf - -C $APP_DIR"
fi
# a rollback must still know newer (additive) migrations the database already has
"${SSH[@]}" "cp -an /tmp/takrar-mig/*.py $APP_DIR/backend/app/database/migrations/versions/ 2>/dev/null; rm -rf /tmp/takrar-mig; true"
"${SCP[@]}" "$PROD_ENV" "$HOST:$APP_DIR/.env"
"${SSH[@]}" "chmod 600 $APP_DIR/.env"

log "Backup key (made once on this laptop so backups stay readable even if the server is lost)"
[ -s "$PROD_DIR/backup.key" ] || { openssl rand -base64 48 >"$PROD_DIR/backup.key"; chmod 600 "$PROD_DIR/backup.key"; }
"${SCP[@]}" "$PROD_DIR/backup.key" "$HOST:$APP_DIR/.backup_key"
"${SSH[@]}" "chmod 600 $APP_DIR/.backup_key"

log "Verify the official CSVs arrived unchanged"
"${SSH[@]}" "cd $APP_DIR/database/seeds && sha256sum -c CHECKSUMS.sha256"

log "Build and start the stack"
# Containers that bind-mount repo files (Caddyfile, OPA policies, n8n workflows) would otherwise keep pointing
# at the folder this deploy just deleted: drop the one-shot importer first, recreate caddy + opa after.
"${SSH[@]}" "cd $APP_DIR && $COMPOSE rm -fs n8n-import voice-models >/dev/null 2>&1; true"
# pipefail: a failed image build must stop the deploy here (before Caddy is pointed at services that did not start)
"${SSH[@]}" "set -o pipefail; cd $APP_DIR && $COMPOSE up -d --build --remove-orphans 2>&1 | tail -20"
"${SSH[@]}" "cd $APP_DIR && $COMPOSE up -d --force-recreate --no-deps caddy opa 2>&1 | tail -4"
if [ "$TARGET" != "staging" ]; then  # a changed Caddyfile is a mounted file: up -d does not reload it
  "${SSH[@]}" "cd $APP_DIR && $COMPOSE exec -T caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile" || true
fi

log "Wait for the API to be healthy"
for i in $(seq 1 40); do
  STATE=$("${SSH[@]}" "cd $APP_DIR && $COMPOSE ps --format json api" 2>/dev/null | grep -o '"Health":"[a-z]*"' | cut -d'"' -f4 || true)
  [ "$STATE" = "healthy" ] && { echo "api is healthy"; break; }
  [ "$i" = 40 ] && { echo "api did not become healthy - showing logs"; "${SSH[@]}" "cd $APP_DIR && $COMPOSE logs --tail 60 api migrate"; exit 1; }
  sleep 5
done

log "Demo staff accounts (passwords saved only on this laptop: $PROD_DIR/prod_staff_credentials.txt)"
CREDS=$("${SSH[@]}" "cd $APP_DIR && $COMPOSE exec -T api python -m app.mock.mock_data_service staff")
if [ -n "${CREDS// }" ]; then
  printf '%s\n' "$CREDS" >>"$PROD_DIR/prod_staff_credentials.txt"; chmod 600 "$PROD_DIR/prod_staff_credentials.txt"
  echo "$(printf '%s\n' "$CREDS" | grep -c .) staff accounts created"
else
  echo "staff accounts already exist"
fi
"${SSH[@]}" "cd $APP_DIR && $COMPOSE exec -T api python -m app.mock.mock_data_service tickets" >/dev/null && echo "demo tickets ready"

if [ "$TARGET" = "staging" ]; then
  log "Staging is up: https://$SITE/staging/api/docs (ops login). Production was not touched."
  exit 0
fi

log "Nightly encrypted backup at 02:30 UTC (keeps 7) + restore test now"
"${SSH[@]}" "command -v crontab >/dev/null || sudo apt-get -yq install cron >/dev/null"   # minimal images ship without cron
"${SSH[@]}" "(crontab -l 2>/dev/null | grep -v takrar/infra/deploy/backup.sh; echo '30 2 * * * bash $APP_DIR/infra/deploy/backup.sh >> /opt/takrar-backups/backup.log 2>&1') | crontab -"
"${SSH[@]}" "bash $APP_DIR/infra/deploy/backup.sh && bash $APP_DIR/infra/deploy/restore_test.sh | tail -7"

log "Status"
"${SSH[@]}" "cd $APP_DIR && $COMPOSE ps --format \"table {{.Service}}\t{{.Status}}\""
echo
echo "Laptop GPU worker: set ai-worker/.env ->  WORKER_SERVER_URL=wss://$SITE:8443/api/v1/worker/connect"
echo "                   WORKER_TOKEN = the WORKER_TOKEN line in $PROD_ENV ; remove WORKER_SERVER_CA"
echo
echo "Health over HTTPS (needs the DNS name pointing at the server):"
curl -s -o /dev/null -w "  https://$SITE/api/v1/health/ready -> HTTP %{http_code}\n" --max-time 20 "https://$SITE/api/v1/health/ready" || echo "  not reachable yet (DNS/certificate may still be starting)"
