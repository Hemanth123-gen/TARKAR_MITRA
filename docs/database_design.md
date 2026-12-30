# Database design

PostgreSQL 16 with the **pgvector** extension (image `pgvector/pgvector`). Models live in
`backend/app/database/models/` and migrations in `backend/app/database/migrations/versions/` (Alembic,
config `backend/alembic.ini`). Migrations are additive: new tables and nullable columns only.

The one-shot `migrate` service runs, in order:
`alembic upgrade head` → LangGraph checkpoint tables (`python -m app.graph.checkpoints --setup`) →
load and verify the official CSVs (`app.mock.csv_loader`) → write OPA data files (`app.agents.policy.policy_data`)
→ apply the least-privilege DB user (`app.database.roles`).

## Migrations

| Revision | Adds |
|---|---|
| 0001 | pgvector extension; `departments`, `categories`, `grievance_history`, `dataset_loads` |
| 0002 | Core tables, check constraints, append-only triggers, `grievance_number_seq` |
| 0003 | `incident_groups`, `incident_group_members`; vector (1024) + keyword (`tsvector`) columns and indexes; agent result columns on `grievances` |
| 0004 | Status per incident group member |
| 0005 | `alerts`, `feature_flags`, `department_inbox` |
| 0006 | `grievances.parent_grievance_id` (linked tickets) + foreign key |
| 0007 | `voice_recordings` |
| 0008 | Two triggers that send `pg_notify('takrar_events')` (IDs only) for live screen updates |

## Reference tables (official dataset, loaded unchanged)

Column names match the organisers' CSVs in `database/seeds/` (checked against `CHECKSUMS.sha256`).

| Table | Key | Notes |
|---|---|---|
| `departments` | `department_id` | Demo contact e-mail and mock webhook ID are stored but never contacted |
| `categories` | `category_id` | 30 rows; `responsible_department_id` → departments; `sla_days`, `sensitive`, `identity_hiding`, `default_priority`, `auto_resolution_allowed` |
| `grievance_history` | `grievance_id` | 800 synthetic past cases; read-only evidence for similar cases, duplicates and delay risk; `embedding vector(1024)` (bge-m3, HNSW cosine index) and `search_tsv` (GIN) |
| `dataset_loads` | `id` | Which file (SHA-256) was loaded, row count, time |

## Core tables

| Table | Purpose | Key relationships |
|---|---|---|
| `citizens` | Name, mobile and e-mail **encrypted**; `mobile_lookup` = keyed HMAC hash (unique) | — |
| `staff_users` | Officers and admins: Argon2id password hash, encrypted TOTP secret, lockout fields | `department_id` → departments |
| `grievances` | New complaints (`GRV-00801` onward), status, priority, SLA due time, escalation level, version (optimistic lock), agent advice | `citizen_id` → citizens, `category_id` → categories, `department_id` → departments, `assigned_to` → staff_users, `parent_grievance_id` → grievances |
| `grievance_status_history` | Every status change (append-only) | `grievance_id` → grievances |
| `tracking_links` | SHA-256 hash of the citizen's secret link, expiry, revoked time | `grievance_id` → grievances |
| `otp_challenges` | Hashed one-time codes, attempts, expiry. **Not used now** (citizens log in with username, mobile and password); kept from migration 0002 | by `mobile_lookup` |
| `refresh_tokens` | Hashed staff refresh tokens; `family_id` for reuse detection | `staff_id` → staff_users |
| `audit_log` | Hash-chained audit trail (append-only) | `record_type` + `record_id` |
| `audit_checkpoints` | Ed25519 signatures over the chain head (append-only) | `last_audit_id` |
| `outbox_events` | Events waiting for delivery (PENDING / SENT / FAILED) | `aggregate_id` = ticket |
| `idempotency_keys` | Stored responses for retried requests and one-time draft confirmation | — |
| `job_queue` | Background AI jobs; priority 0 = most urgent | — |
| `rate_limit_counters` | Fixed-window counters shared by all API copies | — |
| `app_settings` | Small key/value settings (demo clock offset, latest load test) | — |
| `incident_groups` | AI-suggested / officer-confirmed groups of tickets about one incident | `category_id` → categories |
| `incident_group_members` | Ticket in a group, similarity, own decision status | `group_id` → incident_groups, `grievance_id` → grievances |
| `alerts` | SLA_WARNING / SLA_BREACH, once per ticket + kind + level (`uq_alert_once`) | `grievance_id` → grievances |
| `feature_flags` | On/off switches (source of truth; copied into OPA) | — |
| `department_inbox` | Work orders received by the mock department endpoint; `event_id` unique | — |
| `voice_recordings` | Encrypted audio + transcript per spoken turn; deleted after 30 days | `grievance_id` → grievances |

Most tables carry `district_id` (default `NANDED-DEMO`) so one install could serve several districts.
LangGraph also keeps its own checkpoint tables (created by the library) to pause a draft until the citizen
confirms it.

## Rules the database enforces itself

| Constraint | Rule |
|---|---|
| `ck_grievance_status` | Status is one of SUBMITTED, ROUTED, HUMAN_REVIEW, ASSIGNED, IN_PROGRESS, RESOLVED, CLOSED, REOPENED |
| `ck_grievance_channel` | TEXT, VOICE or WALK_IN |
| `ck_grievance_priority` | LOW, MEDIUM, HIGH, CRITICAL |
| `ck_grievance_id_format` | `GRV-` followed by 5 or more digits |
| `ck_staff_role` | OFFICER, SENSITIVE_OFFICER, SUPERVISOR, ADMIN (never AI_SYSTEM or CITIZEN) |
| `ck_incident_status`, `ck_member_status` | SUGGESTED, CONFIRMED, REJECTED |
| `ck_alert_kind`, `ck_alert_audience` | SLA_WARNING / SLA_BREACH; DEPARTMENT / SENSITIVE_OFFICER |
| `ck_outbox_status`, `ck_job_status` | Allowed queue states |
| `ck_categories_sla_positive` | `sla_days > 0` |

## Database users (`backend/app/database/roles.py`)

| User | Used by | Rights |
|---|---|---|
| Owner (`POSTGRES_USER`) | `migrate` job, backups | Creates and changes the schema |
| `takrar_app` (`APP_DB_USER`) | The API | SELECT / INSERT / UPDATE / DELETE on ordinary tables; **only SELECT + INSERT** on `audit_log`, `audit_checkpoints`, `grievance_status_history`; no TRUNCATE; cannot create, alter or drop anything; not a superuser, so it cannot switch triggers off |
| `langfuse` | Self-hosted Langfuse (server) | Own `langfuse` database only; the grievance database revokes CONNECT from PUBLIC |

The script is safe to run again; it re-applies grants and default privileges so tables from later migrations
get the same rights.

## Audit hash chain (`backend/app/core/audit_chain.py`)

Three layers protect the audit trail:

1. **Append-only triggers** (migration 0002): `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log`,
   `audit_checkpoints` and `grievance_status_history` raise an error.
2. **Hash chain**: each row stores `prev_hash` and `row_hash = SHA-256(prev_hash | canonical JSON)` over 13
   fields (time, actor, agent, model, confidence, action, record, rule IDs, policy version, summary, trace ID).
   The first row links to 64 zeros. A Postgres advisory lock keeps one writer at a time, so the chain stays linear.
3. **Signed checkpoints**: every 5 minutes the chain head (last id, hash, row count) is signed with the
   Ed25519 key (`TOKEN_SIGNING_KEY`). This catches deletion of the newest rows, which a chain alone cannot.

`verify()` recomputes every row and checks every checkpoint signature. It reports the first bad record and why:
"a row before this one was changed or deleted", "this row was changed after it was written", or
"rows covered by a signed checkpoint are missing or changed". It is exposed as
`GET /api/v1/trust/audit/verify`, and `scripts/demo_tamper.sh` shows it catching one edited row.

Each audit row holds the 8 fields the brief asks for: actor, time, model/agent, confidence, action, affected
record, policy rule, short summary. Summaries never contain personal data.

## Transactions

`backend/app/core/unit_of_work.py` puts the change, its status-history row, its audit row and its outbox event
in one transaction: all of them are saved, or none. `backend/app/core/state_machine.py` locks the ticket row
(`SELECT ... FOR UPDATE`) and checks `version` before asking OPA.

## Backups

Nightly encrypted `pg_dump` of the grievance database, with a restore test into a throwaway container. See
[deployment.md](deployment.md).
