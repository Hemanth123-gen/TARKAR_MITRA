# OPA policies

All decisions that matter are made by **Open Policy Agent** (OPA 1.23.3), not by the AI and not by scattered
`if` statements. Policies are in `policies/rego/`, tests in `policies/tests/`.

- The API calls OPA over HTTP: `POST /v1/data/takrar/<package>/result` (`backend/app/agents/policy/opa_client.py`).
- Every result carries `policy_version` (now `2026-12-25.1`, in `common.rego`). It is stored on the ticket and in
  every audit row, so each decision can be traced to the exact rules used.
- Every reason is a short rule ID (for example `R-SENSITIVE`), shown in the audit log, the ticket timeline and
  403 answers.

## Data the policies read

| OPA data | Source | Written by |
|---|---|---|
| `data.categories` | Official Category Master (department, SLA days, sensitive, identity-hiding, auto-resolution allowed, default priority) | `python -m app.agents.policy.policy_data --out /opa-data` (migrate job); never typed by hand |
| `data.dataset_contacts` | Demo e-mails and mock webhook IDs from the department table (must never be contacted) | same script |
| `data.features` | Feature flags from Postgres | API: on every change and every 30 s (`sync_flags`) |

OPA runs with `--watch`, so new policies or data files load without a restart.

## Packages and rule IDs

### `takrar.common` (`common.rego`)
Shared values: `policy_version`, the 6 roles, the 8 statuses.
- `is_sensitive(ticket)`: the category is sensitive, **or the category is unknown** (fail-safe), or the ticket is flagged.
- `is_identity_hiding(ticket)`: the category or the ticket hides identity. The stricter answer wins.

### `takrar.route` (`route.rego`): AI_ROUTE or HUMAN_REVIEW
Input: `category_id`, `confidence`, `danger_words`. Output: `decision`, `reasons`, `department_id`, `sla_days`.

| Rule ID | Fires when |
|---|---|
| `R-UNKNOWN-CATEGORY` | Category not in the master |
| `R-SENSITIVE` | Category is sensitive |
| `R-IDENTITY-HIDING` | Category hides identity |
| `R-AUTO-NOT-ALLOWED` | Category does not allow automatic handling |
| `R-LOW-CONFIDENCE` | Confidence missing, not a number, or below **0.80** |
| `R-DANGER-WORDS` | Any danger word found |

Default is `HUMAN_REVIEW`. `AI_ROUTE` needs positive proof: no reasons, a known category and a numeric confidence.

### `takrar.transition` (`transition.rego`): may this actor make this status change?
Input: `actor` (role, department), `ticket`, `to_status`. Output: `allow`, `reasons`.
Allowed moves: SUBMITTED → ROUTED/HUMAN_REVIEW; ROUTED → ASSIGNED/HUMAN_REVIEW; HUMAN_REVIEW → ROUTED/ASSIGNED;
ASSIGNED → IN_PROGRESS/HUMAN_REVIEW; IN_PROGRESS → RESOLVED/HUMAN_REVIEW; RESOLVED → CLOSED/REOPENED;
CLOSED → REOPENED; REOPENED → ASSIGNED/HUMAN_REVIEW.

| Rule ID | Denies when |
|---|---|
| `T-UNKNOWN-ACTOR` | Role is not one of the 6 known roles |
| `T-NO-REJECT` | Target is `REJECTED` (no reject status exists) |
| `T-INVALID-MOVE` | Move is not in the table above |
| `T-AI-NEVER-CLOSE-SENSITIVE` | AI tries to resolve or close a sensitive ticket |
| `T-AI-MOVE-NOT-ALLOWED` | AI tries a move outside its own list (it can never resolve) |
| `T-CLOSE-NEEDS-CITIZEN-YES` | Closing without the citizen confirming the fix |
| `T-DISPUTE-REOPENS` | Citizen tries a move other than RESOLVED → CLOSED/REOPENED or CLOSED → REOPENED |
| `T-SENSITIVE-OFFICER-ONLY` | OFFICER, SUPERVISOR or ADMIN acts on a sensitive ticket |
| `T-OWN-DEPARTMENT-ONLY` | OFFICER acts on another department's ticket |
| `T-ADMIN-NO-CASEWORK` | ADMIN changes any ticket |

Deny wins. `allow` needs a known actor, a valid move and no denial. Sensitive tickets have three locks: this
policy, an independent code check in `state_machine.py` (`CORE-AI-NEVER-CLOSE-SENSITIVE`) and the HTTP 403.
The Core also refuses anyone but the citizen setting "fixed" (`CORE-ONLY-CITIZEN-CONFIRMS`).

### `takrar.access` (`access.rego`): how much of a ticket may this actor see?

| Role | Normal ticket | Identity-hiding ticket | Sensitive ticket |
|---|---|---|---|
| OFFICER (own department) | FULL | MASKED_IDENTITY | NONE |
| OFFICER (other department) | NONE | NONE | NONE |
| SENSITIVE_OFFICER | NONE | NONE | FULL |
| SUPERVISOR | FULL | MASKED_IDENTITY | TICKET_ONLY |
| ADMIN | TICKET_ONLY | TICKET_ONLY | TICKET_ONLY |
| AI_SYSTEM | MASKED_IDENTITY | MASKED_IDENTITY | MASKED_IDENTITY |
| CITIZEN (owns the ticket) | TICKET_ONLY | TICKET_ONLY | TICKET_ONLY |

Reasons: `A-SENSITIVE-OFFICER-ONLY`, `A-SUPERVISOR-TICKET-ONLY`, `A-ADMIN-NO-CONTENT`, `A-IDENTITY-HIDDEN`,
`A-NOT-YOUR-TICKET`. Default view is `NONE`. TICKET_ONLY = ticket number, status, category, department,
deadline. The API also narrows the SQL query by role first (`grievance_service._prefilter`), then asks OPA per ticket.

### `takrar.notify` (`notify.rego`): may this message be sent?

| Rule ID | Denies when |
|---|---|
| `N-SENSITIVE-NO-DETAILS` | Message for a sensitive ticket includes complaint details |
| `N-NO-DATASET-CONTACTS` | Recipient ends in `.invalid`, is a dataset contact, or starts with `MOCK-WEBHOOK-` |
| `N-NO-RECIPIENT` | Recipient missing or empty |

### `takrar.features` (`features.rego`): may a feature run?
`F-FLAG-ON`: only if the flag exists and is on; unknown feature = off. Flags are never read by `route`,
`transition`, `access` or `notify`, so a flag can never weaken a safety rule (F-NEVER-OVERRIDES-SAFETY, proved
by `test_flags_never_override_safety`). Current flags (`services/feature_flags.py`):
`citizen_email_verification`, `public_hotspot_map`. Both ship OFF.

## Fail-closed behaviour

`opa_client.evaluate` returns `None` on any timeout, HTTP error, bad JSON or missing result. The timeout is
**200 ms** (`OPA_TIMEOUT_SECONDS` default 0.2). `backend/app/agents/policy/service.py` then returns the safe
answer with reason `OPA-UNAVAILABLE`:

| Question | Safe answer when OPA cannot answer |
|---|---|
| route | HUMAN_REVIEW (and gate 1 locks the ticket there) |
| transition | denied |
| access | NONE (ticket hidden) |
| notify | denied (the outbox retries the message) |
| feature | off (endpoint answers 404) |

`/api/v1/health/ready` reports OPA, and the Trust & Scale Centre failure test simulates OPA down for one request
to prove this.

## Tests

| File | Tests |
|---|---|
| `access_test.rego` | 16 |
| `transition_test.rego` | 27 |
| `route_test.rego` | 11 |
| `notify_test.rego` | 8 |
| `features_test.rego` | 6 |
| `fixtures.rego` | small copy of Category Master rows used by the tests |

Run locally:

```bash
opa test policies/rego policies/tests -v
opa test policies/rego policies/tests --coverage --format=json   # coverage report
```

CI (`.github/workflows/ci.yml`, job `opa-policies`) runs the tests with OPA 1.23.3 and **fails below 100%
coverage**. The Python side of fail-closed (OPA returns nothing → safe answer) is unit-tested in
`tests/unit/test_policy_service.py`.
