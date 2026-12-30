# Agent workflows

The agents are wired together as a **LangGraph** state graph (`backend/app/graph/`). Each agent gives advice.
OPA makes the decisions, and the Government Core (`backend/app/core/state_machine.py`) makes every status change.

```
START ─┬─(new text/voice)──> intake ──> wait_confirm (pause for the citizen)
       │                                     │ citizen confirms
       └─(already confirmed)─────────────────┴──> gate1 ──┬──> memory ────┐
                                                          └──> duplicate ─┴──> prediction ──> gate2 ──> action ──> END
```

- Graph state holds IDs, text and AI advice. It never holds the citizen's name or mobile.
- Progress is saved in Postgres (LangGraph checkpointer), so a draft can wait for the citizen and resume later.
- Every agent step goes through `agents/base.run_step`: one audit row plus one masked Langfuse span.

## Entry points

| Entry | Code | Path through the graph |
|---|---|---|
| Chat or voice draft | `POST /grievances/draft` → `confirmation_service.start_draft` | `intake` → pause at `wait_confirm` |
| Citizen confirms | `POST /grievances/draft/{id}/confirm` → `confirm_draft` | saves ticket, resumes at `gate1` |
| Confirmed form / walk-in | `POST /grievances` → `submit_queued` | ticket + `run_workflow` job in one transaction; job runner starts at `gate1` |
| Linked part tickets | created inside `confirm_draft` | each gets its own `run_workflow` job |

## 1. Intake agent (`agents/intake/`)

Runs before anything is saved. It turns the citizen's words into a draft labelled "AI-generated, please check".

1. Text is embedded (bge-m3) and the **Memory agent** finds similar past cases (gives a fallback category).
2. Text is **masked** (mobile, Aadhaar, e-mail, PAN) before the LLM sees it.
3. The LLM must answer JSON matching a schema: one of the 30 official category IDs, a known taluka (or UNKNOWN), locality,
   since when, severity, urgency, people affected, sentiment, danger words, missing fields, other issues.
4. Checks after the model:
   - category outside the 30 IDs, invalid JSON or no model → **fallback draft**: the similar-case category,
     confidence 0, and the citizen must choose the category before confirming;
   - **danger words** = deterministic scan of the citizen's text (`scan_danger_words`, 10 groups in en/hi/mr),
     plus model words only if the citizen really wrote them;
   - **G-NO-LIABILITY** output filter (`guardrails.py`): a summary that rejects, blames, admits liability or
     promises an outcome is replaced by a neutral sentence built from the fields.
5. Draft confidence = average of the parts that exist: LLM confidence, RAG agreement, keyword fit.

The voice line produces the same draft after its short question loop ([voice_pipeline.md](voice_pipeline.md)).

## 2. One complaint, several departments → linked tickets

The LLM may list **other issues** in the same complaint (for example road + streetlight + water).
`_clean_other_issues` keeps an issue only if it has an official category, belongs to a **different department**
from the main problem and from the other kept issues, and has a non-empty summary (also liability-filtered).
At most **2** are kept (`MAX_OTHER_ISSUES`), so one complaint gives at most 3 tickets.

On confirm, the citizen chooses which other issues to keep (`keep_other_issues`). Then:
- the **main ticket** is created; with extra issues, its vector is built from its own summary;
- each kept issue becomes a **part ticket** with `parent_grievance_id` = main ticket, its own category,
  department, SLA, summary and vector, and its own full agent run (queued job);
- if the citizen changed the main category to the same department as a part, that part is skipped;
- one failed part never stops the main ticket or the other part.

The citizen's tracking page lists every linked ticket and "N of M parts resolved". Officers see
`parent_grievance_id` and `linked_ticket_ids`.

## 3. Policy gate 1 (`agents/policy/agent.py`)

Right after confirmation, OPA `takrar.route` is asked. If the reasons include `R-SENSITIVE`,
`R-IDENTITY-HIDING`, `R-UNKNOWN-CATEGORY` or `OPA-UNAVAILABLE`, the ticket is moved to **HUMAN_REVIEW at once**,
before any other step can fail. Otherwise the flow continues. Either way the next agents still run, so the officer
gets full context.

## 4. Memory agent and Duplicate agent (in parallel)

**Memory** (`agents/memory/`): hybrid search over the 800 history cases (pgvector cosine + Postgres keyword search).
- RAG agreement: share of relevant vector matches with the same category; relevant = similarity ≥ 0.60 and
  within 0.05 of the best match. No relevant match = "no evidence", not "disagree".
- Keyword fit: 1 or 0 when at least 3 keyword matches agree on a category, else no signal (so Marathi/Hindi
  text is not penalised against English history).
- Saves similar cases and the combined confidence on the ticket.

**Duplicate** (`agents/duplicate/`): open tickets from the last **72 hours**, same taluka when known, top 5 by
meaning.

| Similarity | Result |
|---|---|
| ≥ 0.82 | Ticket added to a **suggested** incident group with the best match |
| 0.75 – 0.82 | "Unclear": a `duplicate_llm_check` job asks the LLM (both texts masked); "same incident" with confidence ≥ 0.70 → suggested group |
| below 0.75 | Ignored |

Tickets are **never merged**. An officer confirms or rejects suggestions (`POST /incidents/{id}/decision`); each
member needs its own decision. On confirm, priority may only go **up**: people affected = number of different
citizens who reported it.

## 5. Prediction agent (`agents/prediction/`)

- **Delay risk**: share of history cases that missed their SLA, for category × taluka if at least 5 cases,
  else the category, else all cases. The sample size is always shown. Risk ≥ 0.6 = "predicted late".
- **Recurrence**: 3 or more tickets with the same category and taluka (and locality when known) in 30 days.

## 6. Policy gate 2 and the Action agent

**Gate 2** skips tickets already in HUMAN_REVIEW. Otherwise it asks `takrar.route` with the final confidence:
`AI_ROUTE` → status ROUTED, anything else → HUMAN_REVIEW. `AI_ROUTE` needs a known category, a numeric confidence
≥ 0.80, and no reasons (not sensitive, not identity-hiding, auto-resolution allowed, no danger words).

**Action** (`agents/action/`): if the ticket is ROUTED, it assigns it to the department's duty officer
(first active OFFICER of that department) → ASSIGNED. OPA checks the move. The agent has **no reject and no
close tool**. If no duty officer exists, the ticket stays in the department queue.

## 7. Priority (`services/priority_service.py`)

`score = 100 × (0.40 severity + 0.25 urgency + 0.25 people + 0.10 vulnerability)`; people affected uses a capped
log scale. CRITICAL ≥ 75, HIGH ≥ 55, MEDIUM ≥ 30, else LOW. Any danger word raises the level to at least HIGH.
Without an AI estimate, the category's default priority is used.

## 8. SLA checks and escalation (`services/sla_service.py`)

Runs every 10 minutes under an advisory lock, on business time (the demo clock can move it forward).

| Kind | When |
|---|---|
| SLA_WARNING | 75% of the SLA time used, or delay risk ≥ 0.70 once half the time is used |
| SLA_BREACH | Deadline passed: the case moves up one level (see below) |

Escalation levels (Extension 07, `backend/app/escalation/service.py`): 0 = duty officer → 1 = supervisor → 2 = senior
officer → a missed deadline at level 2 = **human intervention** (`needs_human`; nothing is closed). Each level gets
its own new deadline from the category's escalation hours; the original date and deadline are kept.
Escalation is a level on the ticket, not a status. Each breach writes an audit row and a `grievance.escalated`
event. One alert per ticket + kind + level, so re-runs never repeat alerts. Sensitive tickets alert only the
sensitive-case officer, with no complaint details.

A **citizen dispute** or "not fixed" answer reopens the **same** ticket and moves it up one level (to the supervisor
first), with the same levels as above.
Only the citizen can confirm a fix: CLOSED needs `citizen_confirmed_resolution` (OPA `T-CLOSE-NEEDS-CITIZEN-YES`).

## 9. Queues and delivery

| Queue | Behaviour |
|---|---|
| `job_queue` | Priority 0 = sensitive, 1 = critical, 3 = high, 5 = medium, 7 = low. 3 tries with backoff, then status HUMAN (never dropped). Timed-out jobs are re-queued |
| `outbox_events` | Status changes emit `grievance.routed`, `.human_review`, `.assigned`, `.resolved`, `.closed`, `.reopened`, `.escalated`. n8n turns them into signed work orders; citizen messages go to Mailpit after an OPA `takrar.notify` check. 3 tries |

Webhook bodies are minimal: ticket ID, category, department, priority, status, deadline, escalation level;
no complaint text and no citizen data; sensitive tickets also hide the taluka.

## Safety when things fail

| Failure | Result |
|---|---|
| Laptop GPU worker off | CPU backup models on the server answer |
| Every model off | Fallback draft (confidence 0) → citizen picks category → HUMAN_REVIEW |
| OPA down or slow (> 200 ms) | Route = HUMAN_REVIEW, transitions refused, access = none, notifications not sent (retried) |

The Trust & Scale Centre "Failure test" button checks these three cases for a single request.
