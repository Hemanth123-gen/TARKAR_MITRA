package takrar.tasks_test

import data.takrar.fixtures
import data.takrar.tasks

officer(dept) := {"role": "OFFICER", "department_id": dept}

sup := {"role": "SUPERVISOR", "department_id": null}

routine := {"category_id": "C001", "department_id": "D001"}

private := {"category_id": "C010", "department_id": "D007"}

check(actor, action, ticket, task) := r if {
	r := tasks.result with input as {"actor": actor, "action": action, "ticket": ticket, "task": task}
		with data.categories as fixtures.categories
}

free(dept) := {"department_id": dept, "stopped": false}

test_case_owner_creates_tasks if check(officer("D001"), "create", routine, {}).allow

test_supervisor_creates_tasks if check(sup, "create", routine, {}).allow

test_other_department_cannot_create if {
	r := check(officer("D002"), "create", routine, {})
	not r.allow
	r.reasons == ["K-NOT-YOUR-TASK"]
}

test_task_department_works_on_its_task if check(officer("D010"), "work", routine, free("D010")).allow

test_case_owner_cannot_work_another_departments_task if not check(officer("D001"), "work", routine, free("D010")).allow

test_task_department_transfers if check(officer("D010"), "transfer", routine, free("D010")).allow

test_supervisor_works_any_task if check(sup, "work", routine, free("D010")).allow

test_stopped_task_is_frozen if {
	r := check(officer("D010"), "transfer", routine, {"department_id": "D010", "stopped": true})
	not r.allow
	r.reasons == ["K-LOOP-STOPPED"]
}

test_stopped_task_frozen_for_supervisor_work if not check(sup, "work", routine, {"department_id": "D010", "stopped": true}).allow

test_only_lead_assigns_after_loop if {
	check(sup, "assign", routine, {"department_id": "D010", "stopped": true}).allow
	not check(officer("D010"), "assign", routine, {"department_id": "D010", "stopped": true}).allow
}

test_sensitive_case_only_sensitive_officer if {
	check({"role": "SENSITIVE_OFFICER", "department_id": null}, "create", private, {}).allow
	check({"role": "SENSITIVE_OFFICER", "department_id": null}, "work", private, free("D007")).allow
	not check(officer("D007"), "create", private, {}).allow
	not check(officer("D007"), "work", private, free("D007")).allow
}

test_admin_does_no_casework if not check({"role": "ADMIN", "department_id": null}, "create", routine, {}).allow
