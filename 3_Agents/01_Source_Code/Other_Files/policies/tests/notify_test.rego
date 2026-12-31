package takrar.notify_test

import data.takrar.fixtures
import data.takrar.notify

check(ticket, recipient, details) := r if {
	r := notify.result with input as {"ticket": ticket, "recipient": recipient, "includes_details": details}
		with data.categories as fixtures.categories
		with data.dataset_contacts as ["demo-pwd@example.invalid", "MOCK-WEBHOOK-D001"]
}

test_routine_receipt_allowed if check({"category_id": "C001"}, "citizen@mailpit.local", true).allow

test_sensitive_without_details_allowed if check({"category_id": "C010"}, "citizen@mailpit.local", false).allow

test_sensitive_details_blocked if {
	r := check({"category_id": "C010"}, "citizen@mailpit.local", true)
	r.reasons == ["N-SENSITIVE-NO-DETAILS"]
}

test_dataset_email_blocked if {
	r := check({"category_id": "C001"}, "demo-pwd@example.invalid", false)
	"N-NO-DATASET-CONTACTS" in r.reasons
}

test_any_invalid_domain_blocked if not check({"category_id": "C001"}, "X@Other.INVALID", false).allow

test_mock_webhook_id_blocked if not check({"category_id": "C001"}, "MOCK-WEBHOOK-D009", false).allow

test_missing_recipient_blocked if {
	r := notify.result with input as {"ticket": {"category_id": "C001"}, "includes_details": false}
		with data.categories as fixtures.categories
	not r.allow
	"N-NO-RECIPIENT" in r.reasons
}

test_unknown_category_details_blocked if not check({"category_id": "C777"}, "citizen@mailpit.local", true).allow
