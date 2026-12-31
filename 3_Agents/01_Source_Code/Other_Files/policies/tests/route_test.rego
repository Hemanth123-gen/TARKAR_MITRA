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

# ---- Extension 01: live policy snapshot (data.live_policy) and local rules ----
live_policy := {
	"version": "V2",
	"categories": {
		"C001": {"responsible_department_id": "D021", "sla_days": 4, "sensitive": false, "identity_hiding": false,
			"auto_resolution_allowed": true, "default_priority": "HIGH"},
		"C031": {"responsible_department_id": "D022", "sla_days": 2, "sensitive": false, "identity_hiding": false,
			"auto_resolution_allowed": true, "default_priority": "MEDIUM"},
	},
	"rules": {"C001|Hadgaon": {"department_id": "D001", "sla_days": 3, "require_review": true},
		"C001|Bhokar": {"department_id": "D001", "sla_days": 3, "require_review": false}},
}

test_live_policy_moves_pothole_to_road_inspection if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95, "taluka": "Nanded"}
		with data.categories as fixtures.categories with data.live_policy as live_policy
	r.decision == "AI_ROUTE"
	r.department_id == "D021"
	r.sla_days == 4
	r.local_rule == false
	r.data_version == "V2"
}

test_local_rule_replaces_department_and_adds_review if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95, "taluka": "Hadgaon"}
		with data.categories as fixtures.categories with data.live_policy as live_policy
	r.decision == "HUMAN_REVIEW"
	r.reasons == ["R-LOCAL-REVIEW"]
	r.department_id == "D001"
	r.sla_days == 3
	r.local_rule == true
}

test_local_rule_without_review_keeps_ai_route if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95, "taluka": "Bhokar"}
		with data.categories as fixtures.categories with data.live_policy as live_policy
	r.decision == "AI_ROUTE"
	r.department_id == "D001"
}

test_new_category_of_live_policy_is_known if {
	r := route.result with input as {"category_id": "C031", "confidence": 0.95}
		with data.categories as fixtures.categories with data.live_policy as live_policy
	r.decision == "AI_ROUTE"
	r.department_id == "D022"
}

test_without_live_policy_file_data_and_v1 if {
	r := route.result with input as {"category_id": "C001", "confidence": 0.95, "taluka": "Hadgaon"}
		with data.categories as fixtures.categories
	r.department_id == "D001"
	r.data_version == "V1"
	r.local_rule == false
}
