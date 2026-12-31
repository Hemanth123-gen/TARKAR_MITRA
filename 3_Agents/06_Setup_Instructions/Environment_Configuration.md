# Environment Configuration · Takrar Mitra (team "3 Agents")

All settings live in one file, **`.env`**, in the repository root. Start from the template:

```bash
cp .env.example .env
```

> **Security rule:** `.env` is in `.gitignore` and is **never committed**. Only `.env.example` (no real values) is in Git.
> `./start.sh` / `start.ps1` create a working `.env` with fresh random secrets automatically.

## 1. Main server (`.env`)

| Variable | Required | What it is | Example / how to get it |
| :--- | :---: | :--- | :--- |
| `ENVIRONMENT` | yes | `development`, `staging` or `production` | `development` |
| `SITE_ADDRESS` | yes | Domain Caddy serves (HTTPS) | `localhost` or `takrarmitra.duckdns.org` |
| `POSTGRES_USER` / `POSTGRES_DB` | yes | Database user and name | `takrar` |
| `POSTGRES_PASSWORD` | yes | Database password | any long random string |
| `APP_DB_PASSWORD` | yes | Password of the limited app DB user | generated (see below) |
| `TOKEN_SIGNING_KEY` | yes | Ed25519 key that signs login tokens and audit checkpoints | generated |
| `FIELD_ENCRYPTION_KEYS` | yes | Keys that encrypt names, mobiles and voice (comma-separated, first one encrypts) | generated |
| `LOOKUP_HASH_KEY` | yes | HMAC key for searching mobiles without storing them in plain text | generated |
| `WEBHOOK_SECRET` | yes | Signs work orders sent to/from n8n | generated |
| `WORKER_TOKEN` | yes | Shared token for the GPU worker link | generated |
| `PUBLIC_BASE_URL` | yes | Public address used in tracking links | `https://localhost` |
| `CORS_ORIGINS` | yes | Allowed web origins | `https://localhost` |
| `DEMO_MODE` | yes | `true` allows demo data and the demo clock. **`false` for a real rollout** | `true` |
| `LLM_PRIMARY_URL` | yes | Ollama on the GPU computer | `http://host.docker.internal:11434` |
| `LLM_BACKUP_URL` | yes | Smaller CPU models on the server | `http://ollama:11434` |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | optional | AI-step tracing. Empty = tracing off | from your self-hosted Langfuse project |
| `LANGFUSE_BASE_URL` | optional | Langfuse address (self-hosted keeps data in India) | `http://langfuse-web:3000` |
| `OPS_USER` / `OPS_PASSWORD_HASH` | yes | Login for the operations pages (Mailpit) | hash: `docker run --rm caddy:2.11.9-alpine caddy hash-password` |
| `OPS_ALLOW_CIDRS` | optional | IP allow-list for operations pages | your team's IPs |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `MAIL_FROM` | optional | Real e-mail sending. **Empty = local Mailpit test inbox** | your own SMTP account |

Generate all the secret keys in one step:

```bash
cd backend && python -m app.security.signing_keys --write-env ../.env
python scripts/make_worker_certs.py      # certificates for the GPU worker link
```

### Built-in defaults (change only if needed, in `backend/app/config.py`)

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `LLM_PRIMARY_MODEL` / `LLM_BACKUP_MODEL` | `qwen3:4b-instruct-2507-q4_K_M` / `qwen3:1.7b` | Main and backup language models |
| `EMBED_MODEL` / `VISION_MODEL` | `bge-m3` / `gemma3:4b` | Similar-case search / photo check |
| `OPA_TIMEOUT_SECONDS` | `0.2` | If the rule engine is slower, the request fails safe |
| `SUBMIT_LIMIT_PER_IP` / `SUBMIT_LIMIT_PER_MOBILE` | `60` per 10 min / `5` per hour | Spam protection |
| `DUPLICATE_STRONG` / `DUPLICATE_UNCLEAR` / `DUPLICATE_WINDOW_HOURS` | `0.82` / `0.75` / `72` | Duplicate detection |
| `RECURRENCE_COUNT` / `RECURRENCE_DAYS` | `3` / `30` | Recurring-problem detection |
| `ACCESS_TOKEN_MINUTES` / `CITIZEN_SESSION_DAYS` | `15` / `30` | Login session lengths |
| `STAFF_2FA_REQUIRED` | `false` | Turn on TOTP 2-factor login for staff |

## 2. GPU voice worker (`ai-worker/.env`, optional)

| Variable | Required | What it is |
| :--- | :---: | :--- |
| `WORKER_SERVER_URL` | yes | Secure WebSocket address of the server, e.g. `wss://localhost:8443/...` |
| `WORKER_TOKEN` | yes | Same value as `WORKER_TOKEN` on the server |
| `WORKER_CLIENT_CERT` / `WORKER_CLIENT_KEY` / `WORKER_SERVER_CA` | optional | mTLS certificates (default: `ai-worker/certs/`) |
| `WORKER_ID` | optional | Name shown on the health page |
| `WORKER_MODELS` | optional | Models this worker serves (default `qwen3:4b-instruct-2507-q4_K_M,bge-m3`) |
| `WORKER_STT` | optional | `0` turns off speech-to-text on this worker |
| `WORKER_ROLE` | optional | `gpu` (default) or `cpu` |

## 3. Features that need external credentials or hardware

| Feature | Without it |
| :--- | :--- |
| Real e-mail (SMTP account) | Mails go to the local Mailpit test inbox |
| Voice (GPU worker with NVIDIA GPU) | Typing works fully; the app says voice is not available |
| Fast AI answers (GPU) | Smaller CPU models answer more slowly; if none answer, the case goes to a human |
| Langfuse tracing keys | Tracing is simply off |
| Department systems | Work orders go to a **mock** test inbox (`/webhooks/{department_id}/inbox`), never to a real office |
