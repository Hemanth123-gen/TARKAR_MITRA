# Deployment

Production runs on one Ubuntu 24.04 server (x64 or ARM) with Docker Compose. Everything is deployed from the
team laptop (Git Bash) over SSH by `infra/deploy/deploy.sh`. For day-to-day commands (laptop GPU worker, team
screens, backups by hand, demo-day checklist) see **[operations.md](operations.md)**; this page explains what the
scripts do.

## Scripts at a glance

| Script | Runs on | Purpose |
|---|---|---|
| `infra/deploy/server_setup.sh` | Server (sudo, once) | Hardening + Docker |
| `infra/deploy/deploy.sh` | Laptop | Production deploy, staging copy, rollback |
| `infra/deploy/backup.sh` | Server (cron 02:30 UTC) | Encrypted database backup |
| `infra/deploy/restore_test.sh` | Server | Prove the latest backup restores |
| `scripts/make_worker_certs.py` | Laptop | Private CA + client certificates for AI workers |

## 1. Server setup (`server_setup.sh`)

Run automatically by `deploy.sh ... --setup`, or by hand: `sudo bash server_setup.sh <login-user>`.
Safe to run again. Steps:

1. System updates; installs `ufw`, `fail2ban`, `unattended-upgrades`, `jq`, `cron`.
2. Automatic security updates (no automatic reboot).
3. SSH: key-only, no root login, `MaxAuthTries 3`.
4. Firewall: only **22, 80, 443 and 8443** (8443 = AI worker link, mutual TLS). On Oracle images, which ship
   iptables REJECT rules, it also adds ACCEPT rules for 80, 443 and 8443.
5. fail2ban for SSH (5 tries in 10 min → 1 h ban).
6. Docker Engine + Compose from Docker's repository; container logs capped at 3 × 10 MB.
7. 4 GB swap, `vm.swappiness=10`.
8. Time zone UTC; folders `/opt/takrar`, `/opt/takrar-staging`, `/opt/takrar-backups` (mode 700), `/opt/takrar-models`.

## 2. Production deploy (`deploy.sh`)

```bash
bash infra/deploy/deploy.sh <user>@<server-ip> <site-address> --setup   # first time
bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>           # updates
```

What it does, in order:

| Step | Detail |
|---|---|
| CI gate | Refuses to deploy unless the `ci` workflow for the commit is `success` (`gh run list`), and refuses uncommitted changes. `SKIP_CI_CHECK=1` only before the GitHub repo exists |
| Secrets | Creates `~/.takrar/prod.env` once on the laptop with fresh keys (`app.security.signing_keys --write-env`), a database password and a bcrypt hash for the `/ops` login. Later runs reuse it and only update the site name |
| Langfuse secrets | Adds Langfuse passwords and keys to the same file once |
| Worker certificates | Runs `make_worker_certs.py` for the laptop worker and for `cpu-worker` |
| CPU worker files | Uploads the IndicConformer int8 model once and the `cpu-worker` certificate (owned by the container user, key mode 600) |
| Backup first | Encrypted backup of the running database before anything changes |
| Upload | Clean tree: no `.git`, `.env`, `secrets/`, keys, virtualenvs, `node_modules`, `ai-worker/`. Keeps `.env`, `.backup_key` and already-applied migration files on the server |
| Checks | Copies `.env` (mode 600) and the backup key; verifies the official CSVs with `sha256sum -c CHECKSUMS.sha256` |
| Start | `docker compose ... up -d --build --remove-orphans`, recreates `caddy` and `opa`, reloads the Caddyfile |
| Wait | Up to 40 × 5 s for the API health check; prints logs on failure |
| Demo data | Creates demo staff accounts (passwords saved only on the laptop) and demo tickets if missing |
| Backups | Installs the nightly cron job, runs a backup and a restore test |

The production compose command adds Langfuse and the server profile:

```bash
docker compose -f infra/docker/docker-compose.yml -f infra/docker/docker-compose.langfuse.yml \
  --env-file .env --profile server up -d
```

The `server` profile adds `ollama` + `ollama-pull` (CPU backup `qwen3:1.7b` and `bge-m3`) and `cpu-worker`.

## 3. Staging copy

```bash
TARGET=staging bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>
```

- Separate project (`-p takrar-staging`), folder `/opt/takrar-staging`, its own secrets file
  `~/.takrar/staging.env` and its own database (`infra/docker/docker-compose.staging.yml`).
- Joins only production's `edge` network (so Caddy reaches it as `api-staging`) and `models` network (CPU backup
  Ollama). It cannot reach production's Postgres, OPA or n8n.
- Reached at `https://<site>/staging/api/...` behind the same IP allow-list and login as `/ops`.
- No GPU worker (`WORKER_TOKEN` empty); rate limits raised for load tests; no Langfuse; no backup step.

## 4. Rollback

```bash
REF=<good tag or commit> bash infra/deploy/deploy.sh <user>@<server-ip> <site-address>
# or the wrapper:
bash infra/deploy/rollback.sh <user>@<server-ip> <site-address> <tag-or-commit>
```

With `REF`, the code is uploaded from `git archive <REF>`; the same CI check, backup, checks and restore test run.
Newer migration files already on the server are kept, and migrations are additive, so an older version still runs
on the newer database.

## 5. Backups and restore test

`backup.sh`: `pg_dump -Fc` of the grievance database inside the `postgres` container, encrypted with
`gpg --symmetric --cipher-algo AES256` using `.backup_key`, written to `/opt/takrar-backups/takrar-<UTC>.dump.gpg`
(mode 600). The newest 7 are kept. The key is made once on the laptop (`~/.takrar/backup.key`) and copied to the
server, so backups can still be read if the server is lost.

`restore_test.sh [file]`: starts a **throwaway** `pgvector` container, decrypts and restores the newest (or given)
backup, prints the time taken and row counts (grievances, history cases, audit rows, checkpoints, embeddings),
then removes the container. Production is never touched.

## 6. AI worker certificates (`scripts/make_worker_certs.py`)

| File | What | Where it stays |
|---|---|---|
| `secrets/worker-pki/ca.key` | Private CA key (P-384) | Team laptop only |
| `secrets/worker-pki/ca.crt` | CA certificate (1 year) | Public |
| `infra/caddy/worker-ca.crt` | Copy Caddy mounts to check workers | Uploaded by `deploy.sh` |
| `ai-worker/certs/<name>.crt/.key` | Worker client certificate (90 days, client-auth only) | The worker machine |

All of these are git-ignored. The CA is made once; a certificate is issued only if `<name>.crt` does not exist.
New laptop: `python scripts/make_worker_certs.py --name gpu2`. The worker must also send `WORKER_TOKEN`.

## 7. Self-hosted Langfuse overlay

`infra/docker/docker-compose.langfuse.yml` (server only) runs Langfuse v4.105.0 so AI traces stay on our server.

- Uses our Postgres with its own `langfuse` database and user (made by `langfuse-db-init`); the grievance
  database refuses connections from other users.
- ClickHouse, MinIO and Redis sit on a private `langfuse` network with no internet and no host ports.
- Telemetry off, sign-up off; the single admin is created at first start (login saved only on the laptop).
- The web UI is reached only through Caddy at `https://langfuse.<site>`; the API sends masked traces over the
  private network (`LANGFUSE_BASE_URL=http://langfuse-web:3000`).
- Memory caps (1 GB web, 1 GB worker, 3 GB ClickHouse) so tracing cannot starve the grievance system.

## 8. Checks after a deploy

- `bash infra/deploy/health-check.sh <site>` checks the website, `/api/v1/health/ready`, the Trust Centre page,
  the status page, Langfuse health, and that the Kuma dashboard is hidden (404).
- `https://<site>/api/v1/health/ai` shows which AI path is live.
- Uptime Kuma setup: [uptime-kuma.md](uptime-kuma.md).
