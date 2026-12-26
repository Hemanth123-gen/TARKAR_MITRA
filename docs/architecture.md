# Architecture

Takrar Mitra is a grievance system for Nanded district. Citizens type or speak a complaint in Marathi, Hindi or
English. AI agents help understand it, the policy engine (OPA) decides what may happen, and plain code makes
the change.

**Core rule: AI understands and talks. OPA decides. Plain code acts.**

- The AI (Ollama models) only writes a draft for the citizen to check, and gives advice: category guess,
  confidence, similar past cases, duplicate hints, delay risk. It has no tool that can close or reject a case.
- OPA (`policies/rego`) decides routing, status changes, who may see what, and what a notification may contain.
  If OPA does not answer, the safe outcome is used (see [opa_policies.md](opa_policies.md)).
- The "Government Core" (`backend/app/core/`) makes every change in one database transaction: the ticket, the
  status history, a hash-chained audit row and an outbox event.

## Components

All services are in `infra/docker/docker-compose.yml`. Images are pinned and multi-arch (amd64 + arm64).

| Service | What it does | Network |
|---|---|---|
| `caddy` | HTTPS for the site, status page and Langfuse; mTLS port 8443 for AI workers | `edge` (ports 80, 443, 8443) |
| `web` | Next.js app: citizen chat + voice, officer dashboard, admin, Trust & Scale Centre | `edge` (Caddy only) |
| `api` | FastAPI backend (`backend/app`), agents, worker hub, voice gateway, background loops | `edge`, `internal` |
| `migrate` | One-shot: Alembic migrations, LangGraph checkpoint tables, load official CSVs, write OPA data, apply DB roles | `internal` |
| `postgres` | PostgreSQL 16 with pgvector (tickets, audit log, queues, vectors) | `internal` only |
| `opa` | Open Policy Agent; reloads policies and generated data on change (`--watch`) | `internal` only |
| `n8n` (+ `n8n-import`) | Turns grievance events into signed department work orders | `internal`; editor on 127.0.0.1 only |
| `mailpit` | Mock SMS / e-mail inbox (nothing real is sent) | behind Caddy `/ops/` login |
| `uptime-kuma` | Health monitoring and the public status page | dashboard on 127.0.0.1 only |
| `voice-models` | One-shot: downloads the Piper reply voices | `models` (outbound only) |
| `ollama`, `ollama-pull` | Server profile only: CPU backup LLM (`qwen3:1.7b`) and embeddings (`bge-m3`) | `internal`, `models` |
| `cpu-worker` | Server profile only: CPU speech-to-text worker, joins the worker hub like the laptop | `internal`, `models` |

Self-hosted Langfuse (AI traces) is added on the server by `infra/docker/docker-compose.langfuse.yml`
(`langfuse-web`, `langfuse-worker`, ClickHouse, MinIO, Redis). The `internal` and `langfuse` networks are
Docker `internal: true` networks: no internet and no host ports.

## How requests flow

```
Browser ──HTTPS 443──> Caddy ──/api/*──────────> api:8000 ──> Postgres, OPA (internal network)
                         │  └──everything else──> web:3000
                         ├──status.<site>───────> uptime-kuma:3001 (status page paths only)
                         └──langfuse.<site>─────> langfuse-web:3000 (login required)
Laptop GPU worker ─wss 8443 + client cert─> Caddy ──> api /api/v1/worker/connect (worker hub)
Server cpu-worker ─wss 8443 + client cert─> Caddy ──> same worker hub
api ──outbox──> n8n ──signed work order──> api /api/v1/webhooks/{department_id} (mock department system)
api ──SMTP──> Mailpit (mock SMS / e-mail)
```

Caddy rules (`infra/caddy/Caddyfile`):
- `/api/v1/worker/connect` on port 443 answers 404; workers may only use port 8443.
- On port 443 Caddy removes any incoming `X-Worker-Cert` header, so nobody can pretend to be a verified worker.
- `/ops/*` (Mailpit) and `/staging/*` (staging API) need an IP allow-list match and a basic-auth login.
- The status host passes only the status page, its API and assets; the Kuma dashboard and login return 404.

## The AI worker link (worker hub)

`backend/app/services/worker_hub.py` keeps a list of connected workers. Workers connect **out** to the server,
so the laptop opens no ports.

| Step | Detail |
|---|---|
| 1. mTLS | Caddy port 8443 requires a client certificate signed by the team's private CA (`scripts/make_worker_certs.py`) and passes its fingerprint in `X-Worker-Cert` |
| 2. Token | The API checks `WORKER_TOKEN` (constant-time compare). Empty token = worker link off |
| 3. Hello | Worker sends `hello` with capabilities (`chat`, `embed`, `stt`), models, role (`gpu` or `cpu-backup`) |
| 4. Jobs | Hub sends `job`, worker answers `result`; health messages every 5 s; silent for 30 s = dropped |
| 5. Audit | Every connect and disconnect is written to the audit log |

Jobs go to the least busy laptop GPU worker first; the CPU backup worker is used only after it.

**Inference order** (`backend/app/services/inference_gateway.py`):
1. laptop GPU worker over the hub, 2. primary Ollama URL (laptop development only; empty on the server),
3. CPU backup Ollama on the server, 4. nothing answered: the caller falls back safely. A draft then gets
confidence 0 and the citizen chooses the category; OPA sends such cases to human review.

`GET /api/v1/health/ai` reports which path is live: `gpu`, `cpu-backup` or `human-review-only`.

## Voice gateway

The voice line is a WebSocket on the API: `/api/v1/voice/session?lang=mr|hi|en` (`backend/app/voice/`).
Voice activity detection and turn detection run on the server; speech-to-text runs on the laptop worker or the
server CPU worker over the mTLS link. The next question is chosen by plain code and played from pre-recorded
audio, so the reply voice never waits for the LLM. Details: [voice_pipeline.md](voice_pipeline.md).

## Background work inside the API

Started in `backend/app/main.py` (lifespan) and `backend/app/scheduler/jobs.py`:

| Loop / job | Interval | Purpose |
|---|---|---|
| Outbox worker | every 1 s | Deliver citizen messages (Mailpit) and webhook events (n8n); 3 tries |
| Job runner | 4 loops | Postgres job queue (`SKIP LOCKED`): agent workflow runs, duplicate LLM checks |
| `audit_checkpoint` | 5 min | Ed25519-signed checkpoint of the audit chain head |
| `sla_check` | 10 min | SLA warnings and escalations |
| `sync_flags` | 30 s | Copy feature flags from Postgres into OPA |
| `reap_jobs` | 30 s | Re-queue jobs whose worker vanished |
| `embed_missing` | 1 min | Add missing vectors after an AI outage |
| `warm_backup` | 5 min | Keep CPU backup models loaded |
| `voice_retention` | 1 h | Delete voice recordings older than 30 days |
| `cleanup` | 1 h | Remove old rate-limit counters |

Scheduled jobs take a Postgres advisory lock, so with several API copies only one runs each job.

## Observability

- **Audit log** (Postgres, source of truth): every agent step, decision and human action. See
  [database_design.md](database_design.md).
- **Langfuse** (self-hosted on the server): one trace per complaint, inputs and outputs masked
  (`backend/app/observability/pii_masking.py`). Tracing is off while the Langfuse keys are empty.
- **Uptime Kuma**: see [uptime-kuma.md](uptime-kuma.md).

## Related documents

[agent_workflows.md](agent_workflows.md) · [api_documentation.md](api_documentation.md) ·
[security.md](security.md) · [deployment.md](deployment.md) · [operations.md](operations.md)
