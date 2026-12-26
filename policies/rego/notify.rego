# takrar.notify: what a notification may contain and where it may go.
package takrar.notify

import data.takrar.common

deny contains "N-SENSITIVE-NO-DETAILS" if {
	common.is_sensitive(input.ticket)
	input.includes_details == true
}

# Never contact the dataset's placeholder addresses or webhook IDs (dataset guide rule).
deny contains "N-NO-DATASET-CONTACTS" if endswith(lower(input.recipient), ".invalid")

deny contains "N-NO-DATASET-CONTACTS" if input.recipient in data.dataset_contacts

deny contains "N-NO-DATASET-CONTACTS" if startswith(input.recipient, "MOCK-WEBHOOK-")

valid_recipient if {
	is_string(input.recipient)
	input.recipient != ""
}

deny contains "N-NO-RECIPIENT" if not valid_recipient

default allow := false

allow if {
	count(deny) == 0
	valid_recipient
}

result := {
	"allow": allow,
	"reasons": sort([r | some r in deny]),
	"policy_version": common.policy_version,
}
