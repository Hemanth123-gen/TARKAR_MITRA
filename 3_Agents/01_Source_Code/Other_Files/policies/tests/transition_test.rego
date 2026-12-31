package takrar.transition_test

import data.takrar.fixtures
import data.takrar.transition

ai := {"role": "AI_SYSTEM"}

officer_d001 := {"role": "OFFICER", "department_id": "D001"}

decide(actor, ticket, to) := r if {
	r := transition.result with input as {"actor": actor, "ticket": ticket, "to_status": to}
		with data.categories as fixtures.categories
}

routine(status) := {"status": status, "category_id": "C001", "department_id": "D001"}

sensitive(status) := {"status": status, "category_id": "C010", "department_id": "D007"}

test_ai_routes_routine if decide(ai, routine("SUBMITTED"), "ROUTED").allow

test_ai_never_closes_sensitive_even_with_citizen_yes if {
	t := object.union(sensitive("RESOLVED"), {"citizen_confirmed_resolution": true})
	r := decide(ai, t, "CLOSED")
	not r.allow
	"T-AI-NEVER-CLOSE-SENSITIVE" in r.reasons
}

test_ticket_flag_alone_makes_it_sensitive if {
	t := object.union(routine("RESOLVED"), {"sensitive": true, "citizen_confirmed_resolution": true})
	r := decide(ai, t, "CLOSED")
	"T-AI-NEVER-CLOSE-SENSITIVE" in r.reasons
}

test_ai_cannot_resolve if {
	r := decide(ai, routine("IN_PROGRESS"), "RESOLVED")
	not r.allow
	"T-AI-MOVE-NOT-ALLOWED" in r.reasons
}

test_nobody_can_reject if {
	r := decide(officer_d001, routine("SUBMITTED"), "REJECTED")
	not r.allow
	"T-NO-REJECT" in r.reasons
}

test_close_needs_citizen_yes if {
	r := decide(officer_d001, routine("RESOLVED"), "CLOSED")
	not r.allow
	r.reasons == ["T-CLOSE-NEEDS-CITIZEN-YES"]
}

test_ai_closes_routine_after_citizen_yes if {
	t := object.union(routine("RESOLVED"), {"citizen_confirmed_resolution": true})
	decide(ai, t, "CLOSED").allow
}

test_citizen_dispute_reopens if decide({"role": "CITIZEN"}, routine("RESOLVED"), "REOPENED").allow

test_citizen_dispute_after_close if decide({"role": "CITIZEN"}, routine("CLOSED"), "REOPENED").allow

test_citizen_cannot_assign if {
	r := decide({"role": "CITIZEN"}, routine("ROUTED"), "ASSIGNED")
	"T-DISPUTE-REOPENS" in r.reasons
}

test_invalid_jump if {
	r := decide(officer_d001, routine("SUBMITTED"), "RESOLVED")
	"T-INVALID-MOVE" in r.reasons
}

test_officer_other_department_denied if {
	r := decide({"role": "OFFICER", "department_id": "D002"}, routine("ASSIGNED"), "IN_PROGRESS")
	r.reasons == ["T-OWN-DEPARTMENT-ONLY"]
}

test_officer_own_department_allowed if decide(officer_d001, routine("ASSIGNED"), "IN_PROGRESS").allow

test_normal_officer_cannot_touch_sensitive if {
	r := decide({"role": "OFFICER", "department_id": "D007"}, sensitive("ASSIGNED"), "IN_PROGRESS")
	"T-SENSITIVE-OFFICER-ONLY" in r.reasons
}

test_supervisor_cannot_touch_sensitive if {
	r := decide({"role": "SUPERVISOR"}, sensitive("ASSIGNED"), "IN_PROGRESS")
	"T-SENSITIVE-OFFICER-ONLY" in r.reasons
}

test_sensitive_officer_works_sensitive if decide({"role": "SENSITIVE_OFFICER"}, sensitive("ASSIGNED"), "IN_PROGRESS").allow

test_admin_no_casework if {
	r := decide({"role": "ADMIN"}, routine("ASSIGNED"), "IN_PROGRESS")
	"T-ADMIN-NO-CASEWORK" in r.reasons
}

test_unknown_actor_denied if {
	r := decide({"role": "HACKER"}, routine("ASSIGNED"), "IN_PROGRESS")
	"T-UNKNOWN-ACTOR" in r.reasons
}

test_ai_can_always_send_to_human_review if decide(ai, sensitive("ASSIGNED"), "HUMAN_REVIEW").allow

# ---- fail-closed: missing or broken input never allows anything ----
test_missing_actor_denied if {
	r := transition.result with input as {"ticket": {"status": "ASSIGNED", "category_id": "C001", "department_id": "D001"}, "to_status": "IN_PROGRESS"}
		with data.categories as fixtures.categories
	not r.allow
	"T-UNKNOWN-ACTOR" in r.reasons
}

test_missing_to_status_denied if {
	r := transition.result with input as {"actor": {"role": "SUPERVISOR"}, "ticket": {"status": "ASSIGNED", "category_id": "C001"}}
		with data.categories as fixtures.categories
	not r.allow
}

test_missing_ticket_status_denied if {
	r := transition.result with input as {"actor": {"role": "SUPERVISOR"}, "ticket": {"category_id": "C001"}, "to_status": "IN_PROGRESS"}
		with data.categories as fixtures.categories
	not r.allow
}

test_officer_without_department_denied if {
	r := decide({"role": "OFFICER"}, routine("ASSIGNED"), "IN_PROGRESS")
	"T-OWN-DEPARTMENT-ONLY" in r.reasons
}

test_unknown_category_treated_as_sensitive if {
	t := {"status": "RESOLVED", "category_id": "C777", "department_id": "D001", "citizen_confirmed_resolution": true}
	r := decide(ai, t, "CLOSED")
	"T-AI-NEVER-CLOSE-SENSITIVE" in r.reasons
}

test_empty_input_denied if {
	r := transition.result with input as {} with data.categories as fixtures.categories
	not r.allow
}

test_every_status_in_move_table_is_known if {
	every from, targets in transition.moves {
		from in data.takrar.common.statuses
		every t in targets {
			t in data.takrar.common.statuses
		}
	}
}

test_roles_list if "SENSITIVE_OFFICER" in data.takrar.common.roles
