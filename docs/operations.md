# Operations runbook

All commands run from the repo root in Git Bash on the team laptop unless marked **(server)**.
Secrets never go into chat or Git: they live in `.env` (laptop), `~/.takrar/` (production copies) and `secrets/`.

## 1. Deploy
| What | Command |
|---|---|
| First deploy (hardens the server too) | `bash infra/deploy/deploy.sh <user>@<ip> <site> --setup` |
| Update production | commit + push, wait for CI green, then `bash infra/deploy/deploy.sh <user>@<ip> <site>` |
| Staging copy (try judges' features) | `TARGET=staging bash infra/deploy/deploy.sh <user>@<ip> <site>` -> `https://<site>/staging/api/docs` (ops login) |
| Roll back | `REF=<good tag or commit> bash infra/deploy/deploy.sh <user>@<ip> <site>` |
| Before the GitHub repo exists | add `SKIP_CI_CHECK=1` (only then) |

`deploy.sh` refuses to deploy if CI is not green for the commit, backs up the database first, uploads a clean
tree (no secrets), checks the official CSV checksums, starts the stack, reloads Caddy, seeds demo staff
(passwords only in `~/.takrar/prod_staff_credentials.txt`), installs the nightly backup and runs a restore test.

## 2. Laptop GPU worker
1. `ai-worker/.env` (git-ignored):
   ```
   WORKER_SERVER_URL=wss://<site>:8443/api/v1/worker/connect
   WORKER_TOKEN=<the WORKER_TOKEN line from ~/.takrar/prod.env>
   WORKER_ID=laptop-rtx4050
   ```
   (no `WORKER_SERVER_CA` on the real server - Let's Encrypt is trusted already)
2. `cd ai-worker && .venv/Scripts/python -m worker.main` - it warms the models, connects out, reconnects by itself.
3. Check: `https://<site>/api/v1/health/ai` shows `"gpu_worker":"online"`.
New laptop or lost certificate: `backend/.venv/Scripts/python scripts/make_worker_certs.py --name gpu2`
(the private CA in `secrets/worker-pki/` never leaves the team laptop).

## 3. Screens for the team (never public)
| Screen | How to open |
|---|---|
| Mock SMS / e-mail inbox (Mailpit) | `https://<site>/ops/mailpit/` - login in `~/.takrar/prod_ops_credentials.txt` |
| n8n editor | `ssh -i ~/.ssh/takrar-prod -L 5678:127.0.0.1:5678 <user>@<ip>` then `http://localhost:5678` |
| Uptime Kuma dashboard | `ssh -i ~/.ssh/takrar-prod -L 13001:127.0.0.1:3001 <user>@<ip>` then `http://127.0.0.1:13001` - login in `~/.takrar/prod_kuma_credentials.txt` (port 13001 because the laptop's own Kuma uses 3001) |
| Public status page (read-only) | `https://status.<site>/` - only the page is public; dashboard, login and socket return 404 |
| API docs | `https://<site>/api/docs` |

Uptime Kuma setup is scripted and safe to repeat (SQLite database, admin account, 6 monitors every 60 s:
public HTTPS, API + database, OPA, n8n, CPU backup Ollama, GPU worker keyword `"gpu_worker":"online"`,
plus the public status page). Open the tunnel above, then from the repo root:
`uv run --no-project --with "python-socketio[client]==5.14.0" python scripts/setup_uptime_kuma.py <site>`.
Optional: add a notification (e-mail / Telegram) in the dashboard so the team hears about outages.

## 4. Backups
- Nightly 02:30 UTC, AES-256, newest 7 kept in `/opt/takrar-backups` **(server)**; log in `backup.log`.
- By hand **(server)**: `bash /opt/takrar/infra/deploy/backup.sh` ; prove restore: `bash /opt/takrar/infra/deploy/restore_test.sh`
- Off-server copy: `scp -i ~/.ssh/takrar-prod <user>@<ip>:/opt/takrar-backups/*.gpg ~/.takrar/backups/`
- The key is `~/.takrar/backup.key` on the laptop (and `.backup_key` on the server). Without it, backups cannot be read.

## 5. Load and failure tests
- Load (against **staging**, from a teammate laptop): `STORE_TOKEN=<supervisor token> bash scripts/load_test/run.sh https://<site>/staging 100 120`
- Failure test: Trust & Scale Centre button 5 (`POST /api/v1/trust/failure-test`), or for real: stop the laptop
  worker (site keeps working on the CPU backup), then check `/health/ai`.
- Security scans: `backend/.venv/Scripts/python scripts/run_security_scans.py` (also in CI).
- Audit tamper demo: `bash scripts/demo_tamper.sh`.

## 6. Demo-day checklist
- [ ] Laptop on charger, power saving off, NVIDIA GPU forced for Python/Ollama.
- [ ] Worker started; `/health/ai` says `gpu`; one dummy draft to warm the models.
- [ ] Two phone hotspots on different networks (the worker reconnects by itself).
- [ ] Demo clock at 0 (`GET /api/v1/demo/clock`); move it forward only to show SLA alerts.
- [ ] Trust & Scale Centre: audit verify green, latest scans and load test stored.
- [ ] Recorded backup video ready.
- [ ] After the demo: cancel the Google Cloud UPI mandate if that account was used.
