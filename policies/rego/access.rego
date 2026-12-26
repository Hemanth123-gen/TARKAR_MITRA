# takrar.access: how much of a ticket an actor may see.
#   FULL            everything, including the complainant's identity
#   MASKED_IDENTITY complaint content, but name/phone hidden
#   TICKET_ONLY     ticket number, status, category, department, deadline
#   NONE            nothing
package takrar.access

import data.takrar.common

role := input.actor.role

t := input.ticket

sensitive if common.is_sensitive(t)

hides_identity if common.is_identity_hiding(t)

own_department if input.actor.department_id == t.department_id

default view := "NONE"

# A-SENSITIVE-OFFICER-ONLY: only the sensitive-case officer sees a sensitive complaint's content.
view := "FULL" if {
	role == "SENSITIVE_OFFICER"
	sensitive
}

view := "FULL" if {
	role == "OFFICER"
	not sensitive
	not hides_identity
	own_department
}

view := "MASKED_IDENTITY" if {
	role == "OFFICER"
	not sensitive
	hides_identity
	own_department
}

view := "FULL" if {
	role == "SUPERVISOR"
	not sensitive
	not hides_identity
}

view := "MASKED_IDENTITY" if {
	role == "SUPERVISOR"
	not sensitive
	hides_identity
}

# A-SUPERVISOR-TICKET-ONLY: supervisors see only ticket + deadline for sensitive cases.
view := "TICKET_ONLY" if {
	role == "SUPERVISOR"
	sensitive
}

# A-ADMIN-NO-CONTENT: admins configure the system; they never read complaints.
view := "TICKET_ONLY" if role == "ADMIN"

# The AI reads content only with identity masked.
view := "MASKED_IDENTITY" if role == "AI_SYSTEM"

# Citizens see only their own ticket's status (proved by tracking link or mobile OTP).
view := "TICKET_ONLY" if {
	role == "CITIZEN"
	input.actor.owns_ticket == true
}

reasons contains "A-SENSITIVE-OFFICER-ONLY" if {
	sensitive
	role != "SENSITIVE_OFFICER"
}

reasons contains "A-SUPERVISOR-TICKET-ONLY" if {
	sensitive
	role == "SUPERVISOR"
}

reasons contains "A-ADMIN-NO-CONTENT" if role == "ADMIN"

reasons contains "A-IDENTITY-HIDDEN" if view == "MASKED_IDENTITY"

reasons contains "A-NOT-YOUR-TICKET" if view == "NONE"

result := {
	"view": view,
	"reasons": sort([r | some r in reasons]),
	"policy_version": common.policy_version,
}
