package takrar.access_test

import data.takrar.access
import data.takrar.fixtures

see(actor, ticket) := r if {
	r := access.result with input as {"actor": actor, "ticket": ticket}
		with data.categories as fixtures.categories
}

routine := {"category_id": "C001", "department_id": "D001"}

sensitive := {"category_id": "C010", "department_id": "D007"}

hidden := {"category_id": "C098", "department_id": "D002"}

test_officer_own_dept_full if see({"role": "OFFICER", "department_id": "D001"}, routine).view == "FULL"

test_officer_other_dept_none if see({"role": "OFFICER", "department_id": "D002"}, routine).view == "NONE"

test_officer_never_sees_sensitive if {
	r := see({"role": "OFFICER", "department_id": "D007"}, sensitive)
	r.view == "NONE"
	"A-SENSITIVE-OFFICER-ONLY" in r.reasons
}

test_sensitive_officer_full if see({"role": "SENSITIVE_OFFICER"}, sensitive).view == "FULL"

test_supervisor_ticket_only_for_sensitive if {
	r := see({"role": "SUPERVISOR"}, sensitive)
	r.view == "TICKET_ONLY"
	"A-SUPERVISOR-TICKET-ONLY" in r.reasons
}

test_identity_hiding_masks_for_officer if see({"role": "OFFICER", "department_id": "D002"}, hidden).view == "MASKED_IDENTITY"

test_admin_no_content if {
	r := see({"role": "ADMIN"}, routine)
	r.view == "TICKET_ONLY"
	"A-ADMIN-NO-CONTENT" in r.reasons
}

test_ai_sees_masked_only if see({"role": "AI_SYSTEM"}, routine).view == "MASKED_IDENTITY"

test_citizen_own_ticket_only if see({"role": "CITIZEN", "owns_ticket": true}, routine).view == "TICKET_ONLY"

test_citizen_other_ticket_none if see({"role": "CITIZEN", "owns_ticket": false}, routine).view == "NONE"

test_unknown_role_none if see({"role": "HACKER"}, routine).view == "NONE"

test_missing_actor_sees_nothing if {
	r := access.result with input as {"ticket": routine} with data.categories as fixtures.categories
	r.view == "NONE"
}

test_unknown_category_hidden_from_officer if see({"role": "OFFICER", "department_id": "D001"}, {"category_id": "C777", "department_id": "D001"}).view == "NONE"

test_supervisor_full_for_routine if see({"role": "SUPERVISOR"}, routine).view == "FULL"

test_supervisor_masked_for_identity_hiding if see({"role": "SUPERVISOR"}, hidden).view == "MASKED_IDENTITY"

test_ticket_level_identity_flag_masks if {
	t := {"category_id": "C001", "department_id": "D001", "identity_hiding": true}
	see({"role": "OFFICER", "department_id": "D001"}, t).view == "MASKED_IDENTITY"
}
