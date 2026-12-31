# takrar.transition: may this actor move this ticket to this status? Deny wins; every denial has a rule ID.
package takrar.transition

import data.takrar.common

moves := {
	"SUBMITTED": {"ROUTED", "HUMAN_REVIEW"},
	"ROUTED": {"ASSIGNED", "HUMAN_REVIEW"},
	"HUMAN_REVIEW": {"ROUTED", "ASSIGNED"},
	"ASSIGNED": {"IN_PROGRESS", "HUMAN_REVIEW"},
	"IN_PROGRESS": {"RESOLVED", "HUMAN_REVIEW"},
	"RESOLVED": {"CLOSED", "REOPENED"},
	"CLOSED": {"REOPENED"},
	"REOPENED": {"ASSIGNED", "HUMAN_REVIEW"},
}

# What the AI may do on its own. It can never resolve, and never reject (no reject status exists).
ai_moves := {
	["SUBMITTED", "ROUTED"], ["SUBMITTED", "HUMAN_REVIEW"],
	["ROUTED", "ASSIGNED"], ["ROUTED", "HUMAN_REVIEW"],
	["ASSIGNED", "HUMAN_REVIEW"], ["IN_PROGRESS", "HUMAN_REVIEW"],
	["REOPENED", "ASSIGNED"], ["REOPENED", "HUMAN_REVIEW"],
	["RESOLVED", "CLOSED"],
}

citizen_moves := {["RESOLVED", "CLOSED"], ["RESOLVED", "REOPENED"], ["CLOSED", "REOPENED"]}

role := input.actor.role

from := input.ticket.status

to := input.to_status

known_actor if role in common.roles

valid_move if to in moves[from]

ai_move_ok if [from, to] in ai_moves

citizen_move_ok if [from, to] in citizen_moves

own_department if input.actor.department_id == input.ticket.department_id

deny contains "T-UNKNOWN-ACTOR" if not known_actor

deny contains "T-NO-REJECT" if to == "REJECTED"

deny contains "T-INVALID-MOVE" if not valid_move

deny contains "T-AI-NEVER-CLOSE-SENSITIVE" if {
	role == "AI_SYSTEM"
	to in {"RESOLVED", "CLOSED"}
	common.is_sensitive(input.ticket)
}

deny contains "T-AI-MOVE-NOT-ALLOWED" if {
	role == "AI_SYSTEM"
	not ai_move_ok
}

deny contains "T-CLOSE-NEEDS-CITIZEN-YES" if {
	to == "CLOSED"
	object.get(input.ticket, "citizen_confirmed_resolution", false) != true
}

deny contains "T-DISPUTE-REOPENS" if {
	role == "CITIZEN"
	not citizen_move_ok
}

deny contains "T-SENSITIVE-OFFICER-ONLY" if {
	common.is_sensitive(input.ticket)
	role in {"OFFICER", "SUPERVISOR", "ADMIN"}
}

deny contains "T-OWN-DEPARTMENT-ONLY" if {
	role == "OFFICER"
	not own_department
}

deny contains "T-ADMIN-NO-CASEWORK" if role == "ADMIN"

default allow := false

# Allow needs positive proof: a known actor, a valid move, and no denial.
allow if {
	count(deny) == 0
	known_actor
	valid_move
}

result := {
	"allow": allow,
	"reasons": sort([r | some r in deny]),
	"policy_version": common.policy_version,
}
