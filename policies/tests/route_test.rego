package takrar.route_test

import data.takrar.fixtures
import data.takrar.route

test_routine_high_confidence_is_ai_route if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.91} with data.categories as fixtures.categories
	r.decision == "AI_ROUTE"
	r.reasons == []
	r.department_id == "D001"
	r.sla_days == 5
}

test_sensitive_goes_to_human_with_both_flags if {
	r := route.result with input as {"category_id": "C010", "confidence": 0.99} with data.categories as fixtures.categories
	r.decision == "HUMAN_REVIEW"
	"R-SENSITIVE" in r.reasons
	"R-IDENTITY-HIDING" in r.reasons
}

test_auto_not_allowed if {
	r := route.result with input as {"category_id": "C099", "confidence": 0.95} with data.categories as fixtures.categories
	r.reasons == ["R-AUTO-NOT-ALLOWED"]
}

test_low_confidence_just_below_threshold if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.799} with data.categories as fixtures.categories
	r.decision == "HUMAN_REVIEW"
	r.reasons == ["R-LOW-CONFIDENCE"]
}

test_threshold_exactly_080_is_allowed if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.80} with data.categories as fixtures.categories
	r.decision == "AI_ROUTE"
}

test_missing_confidence_fails_closed if {
	r := route.result with input as {"category_id": "C001"} with data.categories as fixtures.categories
	r.decision == "HUMAN_REVIEW"
	"R-LOW-CONFIDENCE" in r.reasons
}

test_text_confidence_fails_closed if {
	r := route.result with input as {"category_id": "C001", "confidence": "0.95"} with data.categories as fixtures.categories
	r.decision == "HUMAN_REVIEW"
}

test_danger_words if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95, "danger_words": ["shock"]} with data.categories as fixtures.categories
	r.reasons == ["R-DANGER-WORDS"]
}

test_unknown_category if {
	r := route.result with input as {"category_id": "C777", "confidence": 0.95} with data.categories as fixtures.categories
	r.decision == "HUMAN_REVIEW"
	"R-UNKNOWN-CATEGORY" in r.reasons
	r.department_id == null
}

test_no_category_data_loaded_fails_closed if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95} with data.categories as {}
	r.decision == "HUMAN_REVIEW"
}

test_policy_version_present if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.9} with data.categories as fixtures.categories
	r.policy_version != ""
}
