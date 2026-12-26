# Uptime Kuma (monitoring and public status page)

Uptime Kuma (`louislam/uptime-kuma:2.5.13-slim`) watches the running services and publishes a read-only status
page. It is set up by a script, `scripts/setup_uptime_kuma.py`, which is safe to run again.

| What | Where |
|---|---|
| Public status page | https://status.takrarmitra.duckdns.org (redirects to `/status/takrar`) |
| Kuma dashboard (team only) | `127.0.0.1:3001` on the server, reached through an SSH tunnel |
| Data | Docker volume `kuma_data` (Kuma's built-in SQLite database) |

## What it monitors

Every monitor checks every **60 seconds** (retry every 30 s, 2 retries before "down", 30 s timeout).

| Monitor | Check | Shows |
|---|---|---|
| Website (public HTTPS) | `https://<site>/api/v1/health/ready` | The site is reachable from outside, with a valid certificate |
| API + database | `http://api:8000/api/v1/health/ready` | API answers and Postgres + OPA are reachable |
| Policy engine (OPA) | `http://opa:8181/health` | OPA itself is up |
| Department workflows (n8n) | `http://n8n:5678/healthz` | n8n is up (work orders to departments) |
| CPU backup AI (Ollama) | `http://ollama:11434/api/tags` | The server's CPU backup models answer |
| AI tracing (Langfuse, self-hosted) | `http://langfuse-web:3000/api/public/health` | Self-hosted Langfuse is up |
| GPU AI worker (laptop) | keyword `"gpu_worker":"online"` in `http://api:8000/api/v1/health/ai` | The laptop GPU worker is connected (the server CPU backup worker is not counted) |

All but the first use private Docker network names (Kuma sits on the `edge` and `internal` networks), so the page
shows both "is the site reachable" and "which part is down". The status page also shows certificate expiry.

## The public status page

- Title "Takrar Mitra status", slug `takrar`, one group "Takrar Mitra services" with the monitors above,
  auto-refresh every 60 s.
- Caddy (`infra/caddy/Caddyfile`, block `status.{$SITE_ADDRESS}`) passes **only** the status page, its API
  (`/api/status-page/takrar…`), assets and icons. Everything else, including the dashboard, login and Kuma's
  live socket, answers **404**. `infra/deploy/health-check.sh` checks that `/dashboard` really returns 404.

## Set up or re-run

The full command sequence is in [operations.md](operations.md), section 3. In short, from the repo root on the
team laptop:

```bash
# 1. tunnel to the server's Kuma (local port 13001, because the laptop may run its own Kuma on 3001)
ssh -i ~/.ssh/takrar-prod -N -L 13001:127.0.0.1:3001 <user>@<server-ip> &
# 2. run the setup
uv run --no-project --with "python-socketio[client]==5.14.0" python scripts/setup_uptime_kuma.py <site>
```

What the script does:

1. On a fresh Kuma 2, picks the built-in SQLite database and waits for Kuma to restart.
2. Creates the admin account on first run. The password is generated once and saved **only on the laptop** in
   `~/.takrar/prod_kuma_credentials.txt`; it is never printed.
3. Logs in over Kuma's socket API and adds any monitor that does not exist yet (matched by name; existing
   monitors are left as they are).
4. Creates the status page if needed and saves its settings and monitor list.

Set `KUMA_URL` to use a different tunnel address (default `http://127.0.0.1:13001`).

Because existing monitors are matched by name, changing a monitor's URL in the script does not update it on the
server: edit it in the dashboard, or delete it there and re-run the script.

## Alerts

The script does not add notifications. To hear about outages, add one (e-mail, Telegram, ...) in the dashboard
and attach it to the monitors.

## Related

[architecture.md](architecture.md) · [deployment.md](deployment.md) · [operations.md](operations.md)
