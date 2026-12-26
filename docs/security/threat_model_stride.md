# Takrar Mitra - STRIDE threat model (one page)

Scope: the deployed system (Caddy, FastAPI + agents, OPA, Postgres + pgvector, n8n, Mailpit, Uptime Kuma,
CPU backup Ollama) and the laptop GPU worker. Each line names the control and where it lives in the repo.

| STRIDE | Threat (example) | What blocks it | Where |
|---|---|---|---|
| **S**poofing | Someone logs in as an officer | Argon2id passwords, TOTP 2-factor, 5 wrong tries -> 15-min lock, login rate limits | `backend/app/security/auth.py`, `passwords.py`, `totp.py`, `rate_limit.py` |
| Spoofing | A fake laptop joins as the AI worker | mutual TLS on port 8443 (client certificate from our private CA, P-384) + WORKER_TOKEN; Caddy strips the trust header on the public port | `infra/caddy/Caddyfile`, `backend/app/api/v1/worker.py`, `scripts/make_worker_certs.py` |
| Spoofing | Fake work orders / events | HMAC-SHA256 signature over timestamp + body, 5-minute window, at both n8n and our department endpoint | `backend/app/security/webhook_signing.py`, `n8n/workflows/grievance_events.json`, `api/v1/webhooks.py` |
| **T**ampering | An insider edits the audit trail | Append-only triggers + the API's DB user has only SELECT/INSERT on audit tables + SHA-256 hash chain + Ed25519-signed checkpoints every 5 min; live demo detects one edited row | `core/audit_chain.py`, `database/roles.py`, `scripts/demo_tamper.sh` |
| Tampering | Changing a ticket's status illegally | Every transition asks OPA; version check (no lost updates); sensitive cases have 3 locks (OPA rule, code check, HTTP 403) | `core/state_machine.py`, `policies/rego/transition.rego` |
| Tampering | Prompt injection in complaint text | Text is data, never instructions; the LLM has no tool that routes, closes or rejects; output must match the 30-ID schema; OPA decides | `agents/intake/prompts.py`, `schemas.py` |
| **R**epudiation | "I never closed that case" | Every human and AI action is an audit row (actor, rule IDs, policy version, model, confidence, trace ID) | `core/audit_chain.py`, `observability/audit_logger.py` |
| **I**nformation disclosure | Citizen phone numbers leak | Field encryption (Fernet, key rotation), keyed-hash lookups, masking on screen, before the LLM and in traces; minimal webhook payloads | `security/encryption.py`, `observability/pii_masking.py`, `integrations/n8n_client.py` |
| Information disclosure | Officer sees another department's / sensitive tickets | OPA access policy per role + department; sensitive officer only; admin sees no content; same 404 for "not allowed" and "not found" | `policies/rego/access.rego`, `api/v1/grievances.py` |
| Information disclosure | Guessing tracking links / OTPs | 128-bit random links; OTP 6 digits / 5 min / 5 tries; per-IP and per-mobile rate limits | `security/tracking_links.py`, `security/otp.py` |
| Information disclosure | Stolen backup | AES-256 encrypted backups; key made on the team laptop, never in Git | `infra/deploy/backup.sh` |
| **D**enial of service | Complaint flood from one IP / number | Rate limits (60 per IP / 10 min, 5 per mobile / hour); priority job queue (sensitive first) so the API answers at once | `api/v1/grievances.py`, `core/job_queue.py`, `services/job_runner.py` |
| Denial of service | GPU laptop or OPA goes down | GPU -> CPU backup -> human review; OPA down -> HUMAN_REVIEW and every AI change refused (fail-closed); failure test button proves it | `services/inference_gateway.py`, `agents/policy/service.py`, `api/v1/trust.py` |
| **E**levation of privilege | Attacker gets code execution in a container | Non-root, read-only file systems, all Linux capabilities dropped, no-new-privileges; Postgres/OPA/n8n on a private network; DB user cannot change the schema | `infra/docker/docker-compose.yml`, `backend/Dockerfile` |
| Elevation of privilege | Feature flag used to switch off a safety rule | Flags are read only by `takrar.features`; route/transition/access/notify never read them (OPA test proves it) | `policies/rego/features.rego`, `policies/tests/` |

Data residency: AI traces go to our own self-hosted Langfuse on the Mumbai server (masked data only), so no
complaint data leaves India. Known gaps (said openly): one server (no second region yet);
third-party images carry upstream CVEs (see the Trust & Scale Centre scan page); not a formal certification.
