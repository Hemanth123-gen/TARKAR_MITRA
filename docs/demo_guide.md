# Demo guide

A repeatable script for showing Takrar Mitra (about 15 minutes). Every step uses the live site.

| What | Address |
|---|---|
| Public site | https://takrarmitra.duckdns.org |
| Public status page | https://status.takrarmitra.duckdns.org |
| API docs | https://takrarmitra.duckdns.org/api/docs |

**Accounts:** use the demo staff accounts (credentials held by the team). Staff sign in with a password; the
authenticator code is asked only when `STAFF_2FA_REQUIRED=true` (off by default for the demo). Demo roles: duty
officers for each department, a sensitive-case officer, a supervisor, a senior officer and an admin. Citizens sign
up and log in (username, mobile number and password).

**Demo data:** synthetic only. Seeded demo tickets use fake `99999-xxxxx` numbers; the 800 history cases are the
organisers' synthetic dataset. Messages go to the mock inbox (Mailpit), never to real phones.

## Before you start (5 minutes earlier)

- [ ] Status page is all green.
- [ ] The laptop worker is listed as connected in `GET /api/v1/worker/status` (supervisor sign-in), if it is
      part of the demo.
- [ ] Demo clock at 0 (Admin → Feature flags → Demo clock).
- [ ] One test draft made, so the models are warm.
- [ ] Full checklist: [operations.md](operations.md) section 6.

## 1. Status page (1 min)

Open https://status.takrarmitra.duckdns.org. Point out:
- one public HTTPS check plus checks for API + database, OPA, n8n, CPU backup AI, Langfuse and the GPU worker;
- this page is read-only; the Kuma dashboard and login are not reachable from the internet.

## 2. File a complaint by chat (2 min)

1. Open the site → **File a complaint** (`/chat`). Choose Marathi, Hindi or English.
2. Type, for example: *"Vazirabad madhe streetlight 10 divsanpasun band aahe, ratri andhar asto."*
3. The draft appears, labelled "AI-generated, please check": category, place, since when, summary.
   Say: **the AI only drafts; the citizen checks and confirms.**
4. Enter a name and a test mobile number, accept the privacy notice, confirm.
5. The confirmation page shows the ticket number (`GRV-…`) and a tracking link. Open the link: status only,
   no personal data.

## 3. File a complaint by voice (2 min)

1. On `/chat`, press the mic button and speak (Marathi works best for the story).
2. Show the instant "ठीक आहे" acknowledgement, then short questions for what is missing (place, since when).
   The questions are pre-recorded and chosen by plain code, so they never wait for the AI.
3. After the last question the same draft appears on screen; confirm it as in step 2.
4. If no speech worker is online, the app asks the citizen to type instead. That is the safe fallback.

## 4. One complaint, three departments → linked tickets (2 min)

1. New complaint on `/chat`, for example:
   *"Our road in Vazirabad has big potholes, the drain is blocked and overflowing onto the road, and there has
   been no water supply for three days."*
2. The draft shows the main problem plus up to two **other problems for other departments**, each with its
   department. Leave them ticked and confirm.
3. The confirmation page lists the main ticket and the **linked tickets**, one per department, each with its own
   tracking link.
4. Open any tracking link: it lists all linked tickets and "N of 3 parts resolved".

The AI decides which problems it finds; the exact split can vary. Each part gets its own department, deadline,
duplicate check and policy gates.

## 5. Officer view (3 min)

Sign in at `/login` with a **duty officer** account (for example Water Supply).
1. **Dashboard / Complaints**: only this department's tickets, sorted by deadline.
2. Open a ticket: summary, similar past cases, confidence parts (LLM, RAG agreement, keyword fit), delay risk,
   the OPA route decision with rule IDs, the timeline, and the **linked tickets** box for the step-4 complaint.
3. Move a ticket ASSIGNED → IN_PROGRESS → RESOLVED. There is no close button for officers: only the citizen
   can confirm the fix (OPA rule `T-CLOSE-NEEDS-CITIZEN-YES` would refuse it anyway). Open that ticket's
   tracking link as the citizen: **Yes, fixed** closes it; **Not fixed** reopens it and raises the escalation level.
4. **Duplicates**: confirm or reject an AI-suggested incident group; tickets are never merged.

Then sign in as the **sensitive-case officer**: the **Sensitive queue** shows the seeded exposed-wire ticket
(category C010, sensitive). A normal officer cannot open it.

## 6. Supervisor view (2 min)

Sign in as the **supervisor**.
1. All departments are visible; sensitive tickets show only ticket number and deadline (`TICKET_ONLY`).
2. **SLA alerts**: on Admin → Feature flags → Demo clock, move the clock forward (for example 72 hours), then
   run the SLA check. Warnings and escalations appear. A missed deadline moves the case up: supervisor → senior
   officer → human intervention (the case is flagged for a person; nothing is closed).
3. Set the demo clock back to 0 afterwards.

The **admin** account manages flags and reads the policy page (`/admin/policies`) but sees no complaint content
(`A-ADMIN-NO-CONTENT`).

## 7. Trust & Scale Centre (3 min)

Open `/trust-centre` (signed in as supervisor). Five buttons:

| Button | What to say |
|---|---|
| 1. Verify audit log | Recomputes the whole hash chain and checks the Ed25519-signed checkpoints |
| 2. ASVS 5.0 L2 checklist | Chapter-by-chapter status with proof files |
| 3. Security scan reports | Latest pip-audit, gitleaks, Semgrep, Trivy summary |
| 4. Load test results | Latest stored Locust run |
| 5. Failure test | GPU off → CPU backup answers; all models off → HUMAN_REVIEW; OPA down → fail closed. Affects only this request |

## 8. Tamper demo (2 min)

On the server, from the app folder (`/opt/takrar`):

```bash
bash scripts/demo_tamper.sh            # or: bash scripts/demo_tamper.sh <audit_row_id>
```

It prints five steps: verify (all untouched) → a database owner edits one audit row → verify names the exact
tampered row → the original text is restored → verify again. The API's own database user cannot do this edit
at all; the script plays an insider with owner access. Then press button 1 in the Trust Centre to show the same
check from the web.

## 9. If something goes wrong

| Problem | What to do |
|---|---|
| Laptop worker drops | Keep going: the CPU backup on the server answers (slower). It reconnects by itself |
| No AI at all | Drafts ask the citizen to pick the category; tickets go to officer review. That is the designed fallback |
| Voice fails | Type the complaint; the same draft flow follows |
| Site down | Use the recorded backup video; check the status page and [operations.md](operations.md) |

## Message to close on

AI understands and talks; OPA decides; plain code acts. Every step is in a tamper-evident audit log, and the data
stays in India.
