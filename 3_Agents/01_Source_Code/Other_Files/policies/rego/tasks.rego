# takrar.tasks (Extension 03): who may create, work on, transfer or reassign a linked task under a grievance.
#   create    add tasks to a grievance: the supervisor, or the officer who owns the case
#   work      start / finish / add a note: the officer of the task's department, or the supervisor
#   transfer  send the task to another department: same people as work
#   assign    give a task a new department after a hand-off loop was stopped: supervisor / senior officer only
# A task stopped by a hand-off loop cannot be worked on or transferred until a senior officer assigns it.
package takrar.tasks

import data.takrar.common

role := input.actor.role

sensitive if common.is_sensitive(input.ticket)

lead if role == "SUPERVISOR"

owns_case if {
	role == "OFFICER"
	not sensitive
	input.actor.department_id == input.ticket.department_id
}

owns_case if {
	role == "SENSITIVE_OFFICER"
	sensitive
}

holds_task if {
	role == "OFFICER"
	not sensitive
	input.actor.department_id == input.task.department_id
}

holds_task if {
	role == "SENSITIVE_OFFICER"
	sensitive
}

stopped if input.task.stopped == true

permitted if {
	input.action == "create"
	lead
}

permitted if {
	input.action == "create"
	owns_case
}

permitted if {
	input.action in {"work", "transfer"}
	lead
}

permitted if {
	input.action in {"work", "transfer"}
	holds_task
}

permitted if {
	input.action == "assign"
	lead
}

deny contains "K-NOT-YOUR-TASK" if not permitted

deny contains "K-LOOP-STOPPED" if {
	input.action in {"work", "transfer"}
	stopped
}

default allow := false

allow if {
	permitted
	count(deny) == 0
}

result := {
	"allow": allow,
	"reasons": sort([r | some r in deny]),
	"policy_version": common.policy_version,
}
