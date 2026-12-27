# API documentation

Base path: **`/api/v1`** (all routers are registered in `backend/app/api/router.py`).
Interactive docs: `https://<site>/api/docs` (OpenAPI JSON at `/api/openapi.json`).

## Who may call

| Caller | How they prove it |
|---|---|
| Public | Nothing (rate-limited where noted) |
| Citizen | `Authorization: Bearer <citizen token>` from mobile OTP (30 min), or the secret tracking token |
| Staff | `Authorization: Bearer <access token>` (15 min, EdDSA JWT) after password + TOTP |
| Role names | `OFFICER`, `SENSITIVE_OFFICER`, `SUPERVISOR`, `ADMIN` (from `require_roles` in each router) |

A role check only lets the request in. For tickets, OPA (`takrar.access`, `takrar.transition`) then decides
per ticket. A ticket the caller may not see answers **404**, the same as a missing ticket.

Short names used below: **Staff** = OFFICER, SENSITIVE_OFFICER, SUPERVISOR, ADMIN.
**Officers** = OFFICER, SENSITIVE_OFFICER, SUPERVISOR. **Leads** = SUPERVISOR, ADMIN.

## Health (`health.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/health/live` | Public | API process is running |
| GET | `/health/ready` | Public | Database and OPA reachable (503 if not) |
| GET | `/health/ai` | Public | Live AI path: `gpu_worker`, `cpu_backup`, `mode` (no details) |

## Auth (`auth.py`, `citizen_email.py`)
| Method | Path | Who | What |
|---|---|---|---|
| POST | `/auth/login` | Public | Password step; returns `next_step` (`totp` or `enroll`) and a short step token. Limits: 20 / 10 min per IP, 10 / 10 min per username |
| POST | `/auth/login/totp` | Step token | 2-step code; returns access token, sets `tm_refresh` cookie (HttpOnly, Secure, SameSite=Strict) |
| POST | `/auth/totp/setup` | Step token | First login: returns the authenticator link (shown as QR) |
| POST | `/auth/totp/confirm` | Step token | Confirms the first code; returns tokens |
| POST | `/auth/refresh` | Refresh cookie | Rotates the refresh token; reuse of an old one ends all sessions of that family |
| POST | `/auth/logout` | Refresh cookie | Revokes the refresh token |
| GET | `/auth/me` | Staff | Own id, role, department |
| POST | `/auth/citizen/otp/request` | Public | Sends a 6-digit code if the mobile has complaints; same answer either way. Limits: 10 / 15 min per IP, 3 / 15 min per mobile |
| POST | `/auth/citizen/otp/verify` | Public | Returns a 30-minute citizen token |
| POST | `/auth/citizen/email` | Citizen | Add e-mail (stored encrypted, unverified); sends a code. Feature flag `citizen_email_verification` (default OFF, else 404) |
| POST | `/auth/citizen/email/verify` | Citizen | Confirm the e-mail code (same flag) |

## Reference data (`categories.py`, `departments.py`, `search.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/categories` | Public | Official Category Master (30 categories) |
| GET | `/categories/protected` | Public | Sensitive and identity-hiding category IDs |
| GET | `/categories/{category_id}` | Public | One category |
| GET | `/departments` | Public | Departments (demo e-mail and mock webhook ID are not returned) |
| GET | `/departments/{department_id}` | Public | One department |
| GET | `/search/history` | Officers, supervisors | Keyword + filter search over the 800 synthetic history cases |

## Grievances (`grievances.py`, `status.py`, `assignments.py`, `disputes.py`)
| Method | Path | Who | What |
|---|---|---|---|
| POST | `/grievances/draft` | Public | Intake agent turns the citizen's words into a draft. Nothing is saved as a ticket. Limit: `SUBMIT_LIMIT_PER_IP` per 10 min |
| POST | `/grievances/draft/{draft_id}/confirm` | Public | Citizen confirms or corrects the draft (consent required). Creates the ticket, plus linked tickets for other departments (`keep_other_issues`). Limits: per IP, and 5 / hour per mobile |
| POST | `/grievances` | Public (walk-in: staff login) | Submit an already-confirmed complaint (form; walk-in is entered by office staff). Optional `Idempotency-Key` header. Agents run from the job queue |
| GET | `/grievances` | Staff | Officer queue, sorted by deadline; filter `status`; OPA view level per ticket |
| GET | `/grievances/mine` | Citizen | Own complaints, status only |
| GET | `/grievances/{grievance_id}` | Staff | Ticket view at the OPA view level (`FULL`, `MASKED_IDENTITY`, `TICKET_ONLY`); Langfuse link when allowed |
| PATCH | `/grievances/{grievance_id}/status` | Staff | Status change through the state machine (OPA `takrar.transition`, optional `expected_version`, optional `Idempotency-Key`). Denied = 403 with rule IDs; version clash = 409 |
| GET | `/grievances/{grievance_id}/timeline` | Staff | Status history with actor type, reason and rule IDs |
| PATCH | `/grievances/{grievance_id}/assignment` | Officers | Assign to an active officer of the ticket's department (sensitive cases: the sensitive-case officer only) |
| POST | `/grievances/{grievance_id}/feedback` | Citizen or tracking token | "Is it fixed?" Yes = CLOSED; No = REOPENED + escalation. Limit 20 / 10 min per IP |
| POST | `/grievances/{grievance_id}/dispute` | Citizen or tracking token | Reopens and raises the escalation level (max 3) |
| GET | `/status/track/{token}` | Public (secret link) | Status only, no personal data. Limit `TRACK_LIMIT_PER_IP` per 10 min |
| POST | `/status/track/pin` | Public | Walk-in backup: ticket number + 6-digit PIN. 5 tries per ticket per 15 min |

## Officer work (`alerts.py`, `duplicates.py`, `incidents.py`, `staff.py`, `webhooks.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/alerts` | Officers | SLA alerts: officers see their department, the sensitive-case officer only sensitive alerts, supervisors all |
| POST | `/alerts/{alert_id}/ack` | Officers | Acknowledge an alert (audited) |
| GET | `/duplicates/{grievance_id}` | Staff | Duplicate candidates and incident groups for a ticket |
| GET | `/incidents/{group_id}` | Officers | Incident group; members the caller may not see are counted, not shown |
| POST | `/incidents/{group_id}/decision` | Officers | Confirm or reject the AI's suggested members. Caller must be allowed to see every member. Tickets are never merged |
| GET | `/staff` | Officers, supervisors | Officers who can be assigned a ticket (own department; supervisors see all) |
| POST | `/webhooks/{department_id}` | n8n (HMAC signature) | Mock department system receives a work order. Needs `X-Takrar-Signature` (5-minute window); same `event_id` stored once |
| GET | `/webhooks/{department_id}/inbox` | OFFICER (own dept), SUPERVISOR | Work orders received by that department |

## Dashboards and live updates (`insights.py`, `events.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/insights/bottlenecks` | SUPERVISOR | Where tickets are stuck: departments (worst first, each with one `main_cause`), stages with average wait, talukas, repeated problems, late share of past cases. Sensitive tickets appear only as one overall number |
| GET | `/insights/hotspots` | Staff | Map points per taluka (`lat`, `lng`, open, late, top problems). OFFICER: own department; ADMIN: cells under 3 hidden; no sensitive tickets. Positions are taluka towns, not addresses |
| GET | `/events` | Staff | Live updates (Server-Sent Events) for tickets and alerts the role may see. Ends with `expired` when the login token ends |
| GET | `/events/track` | `X-Tracking-Token` header, or citizen login | Live updates for one complaint, or for all own complaints |

Live events: `ready`, `ticket {grievance_id, status}`, `alert {grievance_id, alert_id, kind, level}`, `resync` (reload
the list), `expired` (get a new token, connect again). They carry IDs only; the screen then calls the normal API.
Tokens go in headers, never in the URL, so read the stream with `fetch()` (the browser's `EventSource` cannot send
headers). After `ready`, load the list once; then update it on each event.

`main_cause` values: `NO_OFFICER`, `WAITING_FOR_OFFICER`, `WAITING_FOR_REVIEW`, `NOT_STARTED`, `WORK_IS_SLOW`, `MIXED`,
or null when nothing is late or near its deadline.

## Administration and audit (`features.py`, `audit.py`, `worker.py`, `demo.py`, `public.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/features` | Leads | Feature flags |
| PUT | `/features/{key}` | ADMIN | Switch a flag on/off (audited, pushed to OPA) |
| GET | `/audit` | Leads | Audit rows (actor, time, agent/model, confidence, action, record, rules, summary, hash prefix) |
| GET | `/worker/status` | Leads | Connected AI workers and CPU backup status |
| WS | `/worker/connect` | AI worker (mTLS port 8443 + `WORKER_TOKEN`) | Worker hub link |
| GET | `/demo/clock` | Leads, `DEMO_MODE` only | Real and business time |
| PUT | `/demo/clock` | Leads, `DEMO_MODE` only | Move the business clock forward (audited) |
| POST | `/demo/sla-check` | Leads, `DEMO_MODE` only | Run the SLA check now |
| GET | `/public/hotspots` | Public | Open complaints per taluka; sensitive categories and cells under 3 hidden. Flag `public_hotspot_map` (default OFF) |

## Trust & Scale Centre (`trust.py`)
| Method | Path | Who | What |
|---|---|---|---|
| GET | `/trust/audit/verify` | Staff | Recompute the hash chain and check every signed checkpoint |
| POST | `/trust/audit/checkpoint` | Leads | Create a checkpoint now |
| GET | `/trust/asvs` | Staff | OWASP ASVS 5.0 L2 checklist (`backend/app/trust_data/asvs_l2.json`) |
| GET | `/trust/scans` | Staff | Latest security scan summary (`trust_data/scans.json`) |
| GET | `/trust/load-test` | Staff | Latest stored load test |
| POST | `/trust/load-test` | Leads | Store a load-test result (audited) |
| POST | `/trust/failure-test` | Leads | Simulates GPU off, all models off, OPA down for this request only; reports whether each stayed safe |

## Voice (`voice.py`)
| Method | Path | Who | What |
|---|---|---|---|
| WS | `/voice/session?lang=mr\|hi\|en` | Public (own site's Origin only, rate-limited per IP) | Voice conversation, see [voice_pipeline.md](voice_pipeline.md) |
| GET | `/voice/audio/{lang}/{key}.wav` | Public | Fixed pre-recorded prompt clips only |

## Common errors

| Code | Meaning |
|---|---|
| 401 | Sign-in missing, expired or wrong token type |
| 403 | Role cannot do this, or OPA denied (body lists rule IDs) |
| 404 | Not found, or not allowed to see it |
| 409 | Ticket changed since you loaded it (`expected_version`), or draft already confirmed |
| 422 | Invalid input (e.g. mobile number, unknown category) |
| 429 | Rate limit; see `Retry-After` |
