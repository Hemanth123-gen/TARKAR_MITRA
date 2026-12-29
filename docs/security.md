# Security

This page sums up the controls and where they live in the code. Related documents:
[STRIDE threat model](security/threat_model_stride.md) · [Incident response](security/incident_response.md) ·
[Privacy notice](privacy_notice.md) · [OPA policies](opa_policies.md) · [Database design](database_design.md)

## 1. Sign-in and roles

**Staff** (`backend/app/security/auth.py`, `tokens.py`, `passwords.py`, `totp.py`)
- Password hashed with **Argon2id**. Two sign-in pages: `/officer` (officers, sensitive officer, supervisor) and
  `/admin` (admin only); the server refuses the wrong role on each page.
- **TOTP 2-step code: switchable** (`STAFF_2FA_REQUIRED`, currently off by the team's choice for the demo). When on,
  the first login sets up an authenticator app and a used code cannot be reused.
- 5 wrong passwords or codes → account locked 15 minutes. Login rate limits per IP and per username.
- Access token: 15 minutes, **EdDSA (Ed25519) JWT**; only EdDSA is accepted (blocks `alg=none` tricks); issuer,
  audience, expiry and token type are checked.
- Refresh token: absolute 7-day limit from login, random, stored as a SHA-256 hash, sent only as an
  `HttpOnly; Secure; SameSite=Strict` cookie limited to `/api/v1/auth`. It rotates on each use, but a new token keeps
  the expiry of the one it replaces (the cookie lives only for the time left), so using the app does not extend
  the session: 7 days after the password + 2-step login, the officer must sign in again. Reusing an old token ends
  every session in that family.

**Citizens** need an account to file a complaint online (typed or voice); the server refuses the draft and the
filing without a citizen login, and always uses the account's own mobile number. An e-mail address is required on
every complaint. Walk-ins are entered by office staff (staff login).
- Account at `/citizen` (sign-up shown first): sign up with username + mobile + e-mail + password (typed twice, 8+ characters,
  **Argon2id** hash). Log in with username + password + mobile: all three must match; the answer never says which
  one was wrong; 5 wrong tries → locked 15 minutes. Then a 30-minute token + a 30-day rotating `HttpOnly` cookie.
  Complaints filed earlier with the same mobile join the account.
- Tracking link: 128-bit random token, stored only as a hash, shows status only; valid 365 days, cut to 30 days
  after the citizen closes the case.
- Walk-in (entered by office staff, staff login required) without a mobile: 6-digit PIN, stored as an Argon2id hash; 5 tries per ticket per 15 minutes.

**Roles**: OFFICER, SENSITIVE_OFFICER, SUPERVISOR, ADMIN (staff) plus AI_SYSTEM and CITIZEN inside policies.
A database check constraint stops a staff account from ever having the AI_SYSTEM or CITIZEN role.

## 2. OPA decides; the AI cannot

- Routing, status changes, what each role may see, and notification content are decided by OPA
  ([opa_policies.md](opa_policies.md)). OPA down or slower than 200 ms → safe answer (fail-closed).
- Admins see no complaint content; only the sensitive-case officer sees sensitive complaints; supervisors see only
  ticket number and deadline for them. "Not allowed" answers 404, like "not found".
- Sensitive cases have three locks against AI closure: OPA rule, independent code check, HTTP 403.
- The AI has no reject or close tool; complaint text is treated as data, the LLM output must match a fixed schema
  (30 category IDs), and the **G-NO-LIABILITY** filter removes blame, rejection or promises from AI text.

## 3. Audit log you can check

- Every human and AI action writes an audit row (actor, time, agent/model, confidence, action, record, rule IDs,
  policy version, summary, trace ID).
- Rows are **append-only** (database triggers) and the API's database user has only SELECT + INSERT on audit
  tables (`backend/app/database/roles.py`).
- **SHA-256 hash chain** plus **Ed25519-signed checkpoints** every 5 minutes (`backend/app/core/audit_chain.py`).
- Anyone signed in as staff can run the check (`GET /api/v1/trust/audit/verify`). `scripts/demo_tamper.sh` shows a
  database owner editing one row, the check naming the exact row, and the restore.

## 4. Encryption and personal data

| Data | Protection |
|---|---|
| Citizen name, mobile, e-mail | Field encryption (`backend/app/security/encryption.py`): Fernet = AES-128-CBC + HMAC-SHA256, `MultiFernet` for key rotation |
| Finding a citizen by mobile | Keyed HMAC-SHA256 hash (`LOOKUP_HASH_KEY`), not the number |
| Voice recordings + transcripts | Encrypted the same way (`voice_recordings`), linked to the ticket on confirm, **deleted after 30 days** by the hourly `voice_retention` job (audited) |
| Staff TOTP secrets | Encrypted |
| OTPs, tracking links, PINs inside queued messages | Encrypted until sent, then removed from the outbox row |
| Backups | AES-256 (`gpg --symmetric`), key kept on the team laptop and the server only |

Complaint text itself is stored as written, so officers can act on it; it is protected by OPA access rules and
masking (below).

## 5. Identity masking

`backend/app/services/identity_masking.py` replaces mobile numbers, Aadhaar-like numbers, e-mails and PAN-like
codes with placeholders, and can mask known names.

| Where | What happens |
|---|---|
| Before the LLM | Complaint text is masked (intake and duplicate checks) |
| Langfuse traces | `observability/pii_masking.py` masks text and drops keys such as name, mobile, email, pin, token |
| Officer screen, `MASKED_IDENTITY` | Name reduced to initials, mobile "hidden", the name masked inside the text |
| Officer screen, `FULL` | Mobile shown as `XXXXXX` + last 4 digits |
| Citizen tracking | Status only; sensitive tickets hide the sub-category |
| Webhooks to departments | Ticket ID, category, department, priority, deadline only; no text, no citizen data; sensitive tickets hide the taluka |

## 6. Web security

- **Content-Security-Policy with a fresh nonce per request** in `frontend/src/proxy.ts`: `script-src 'self'
  'nonce-…'` (no `unsafe-inline` for scripts), `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`,
  `form-action 'self'`. Styles allow `unsafe-inline`.
- API answers: `Content-Security-Policy: default-src 'none'`, `Cache-Control: no-store`, `nosniff`,
  `X-Frame-Options: DENY` (`backend/app/security/headers.py`); CORS limited to `CORS_ORIGINS`.
- Caddy adds HSTS (1 year), `nosniff`, `DENY` framing, a referrer policy, and
  `Permissions-Policy: camera=(), geolocation=(), microphone=(self)`.
- The voice WebSocket accepts only our own site's Origin, caps frame size, turns and session length.

## 7. Rate limits (`backend/app/security/rate_limit.py`, stored in Postgres so all API copies agree)

| Action | Limit |
|---|---|
| Drafts, submissions, voice sessions | `SUBMIT_LIMIT_PER_IP` (default 60) per 10 min per IP |
| Submissions per mobile | 5 per hour |
| Tracking-link lookups | `TRACK_LIMIT_PER_IP` (default 60) per 10 min per IP |
| PIN lookups | 20 per 15 min per IP, 5 per 15 min per ticket |
| Staff login | 20 per 10 min per IP, 10 per 10 min per username; TOTP step 20 per 10 min per IP |
| Citizen login | 20 per 10 min per IP, 10 per 10 min per username; sign-up 10 per 15 min per IP |
| Feedback / dispute | 20 per 10 min per IP |

"IP" is the visitor's real address: Caddy overwrites `X-Forwarded-For` with it (a forged header from the internet is
ignored) and the API, which has no published port, trusts only that header (`--forwarded-allow-ips`). Proved by
`tests/scenarios/test_live_access_fixes.py`.

## 8. AI worker link and webhooks

- Workers connect out to Caddy port **8443 with mutual TLS** (client certificate from the team's private CA,
  P-384) **and** a `WORKER_TOKEN`. Caddy strips the trust header on port 443 and blocks the worker path there.
  Every connect and disconnect is audited. See [deployment.md](deployment.md) for the certificates.
- Webhooks to and from n8n are signed: `X-Takrar-Signature` = HMAC-SHA256 over `timestamp.body`, 5-minute window,
  checked by n8n and by our department endpoint; the same event is stored once.

## 9. Servers and containers

- SSH key-only, no root login, fail2ban, firewall 22/80/443/8443 only, automatic security updates
  (`infra/deploy/server_setup.sh`).
- Containers: read-only file systems where possible, `no-new-privileges`, all Linux capabilities dropped (Caddy
  keeps only `NET_BIND_SERVICE`), non-root users in our own images.
- Postgres, OPA, ClickHouse, MinIO and Redis sit on private Docker networks. The n8n editor, Mailpit port and
  Kuma dashboard listen on 127.0.0.1 only (SSH tunnel); `/ops/*` needs an IP allow-list and a login.

## 10. Secrets

- `.env`, `.env.*` (except `.env.example`), `*.key`, `*.pem`, `secrets/`, worker certificates and `.backup_key`
  are git-ignored. CI also runs **gitleaks** over the whole history.
- Production secrets are generated on the laptop into `~/.takrar/` (outside the repo) and copied to the server's
  `.env` (mode 600). Scripts do not print secrets. Demo staff passwords are saved only on the laptop.
- Key rotation: `FIELD_ENCRYPTION_KEYS` takes several keys (first encrypts, all decrypt).

## 11. Data residency (India)

- The production server is in Mumbai. Postgres, OPA, n8n, Ollama and the CPU worker run on it.
- AI traces go to **self-hosted Langfuse on the same server**, masked, so complaint data does not leave India.
- Speech-to-text runs only on our own workers (laptop GPU or server CPU) over the mTLS link.
- Citizen e-mails (receipt + tracking link, status updates; no complaint details for sensitive cases, checked by
  OPA) go through the configured mail server over STARTTLS with a login (the Takrar Gmail account). Without mail
  settings they go to the local Mailpit test inbox.

## 12. CI security checks (`.github/workflows/ci.yml`)

| Check | Tool |
|---|---|
| Lint incl. security rules | ruff (with bandit rules) |
| Unit tests, OPA tests (100% coverage), live scenario tests on the real stack | pytest, `opa test` |
| Dependency vulnerabilities | pip-audit (`--strict`) for backend and AI worker |
| Secrets in Git history | gitleaks |
| Static analysis | Semgrep (`p/python`, `p/secrets`) |
| Image vulnerabilities | Trivy (HIGH/CRITICAL with a fix fails the build) |
| SBOM | Syft (SPDX) |
| Signed image | Cosign keyless signing of the API image on pushes to `main` / tags |

`deploy.sh` refuses to deploy a commit whose CI run is not green. The latest scan summary is shown in the Trust &
Scale Centre (`backend/app/trust_data/scans.json`, from `scripts/run_security_scans.py`).
