# Shared values for every Takrar Mitra policy package.
package takrar.common

# Stored in every AI_SYSTEM audit row, so each decision can be traced to the exact rules used.
policy_version := "2026-12-25.1"

roles := {"AI_SYSTEM", "OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN", "CITIZEN"}

statuses := {"SUBMITTED", "ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CLOSED", "REOPENED"}

# Extension 01 (live policy): when an update is activated the API sends the whole active snapshot as
# data.live_policy (version, categories, local rules). It replaces the file data while the system runs; with no
# update (or right after an OPA restart, until the 30-second sync) the generated file data is used.
default live := {}

live := data.live_policy

categories := object.get(live, "categories", data.categories)

local_rules := object.get(live, "rules", {})

data_version := object.get(live, "version", "V1")

# data.categories is generated from the official Category Master CSV, never typed by hand.
# A ticket is protected if the master marks its category sensitive OR identity-hiding,
# or if the ticket itself carries the flag (whichever is stricter wins).
known_category(ticket) if categories[ticket.category_id]

is_sensitive(ticket) if categories[ticket.category_id].sensitive == true

# Fail-safe: a ticket whose category is not in the master is protected like a sensitive one.
is_sensitive(ticket) if not known_category(ticket)

is_sensitive(ticket) if ticket.sensitive == true

is_identity_hiding(ticket) if categories[ticket.category_id].identity_hiding == true

is_identity_hiding(ticket) if ticket.identity_hiding == true
