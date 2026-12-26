package takrar.features_test

import data.takrar.features
import data.takrar.fixtures
import data.takrar.transition

test_flag_on_runs if features.allow with input as {"feature": "gis_map"}
	with data.features as {"gis_map": {"enabled": true}}

test_flag_off_blocked if not features.allow with input as {"feature": "gis_map"}
	with data.features as {"gis_map": {"enabled": false}}

test_unknown_feature_blocked if not features.allow with input as {"feature": "new_thing"}
	with data.features as {}

# F-NEVER-OVERRIDES-SAFETY: switching every flag on changes no safety decision.
test_flags_never_override_safety if {
	ticket := {"status": "RESOLVED", "category_id": "C010", "department_id": "D007", "citizen_confirmed_resolution": true}
	r := transition.result with input as {"actor": {"role": "AI_SYSTEM"}, "ticket": ticket, "to_status": "CLOSED"}
		with data.categories as fixtures.categories
		with data.features as {"allow_ai_close": {"enabled": true}, "skip_policy": {"enabled": true}}
	not r.allow
	"T-AI-NEVER-CLOSE-SENSITIVE" in r.reasons
}

test_result_shape_on if {
	r := features.result with input as {"feature": "gis_map"} with data.features as {"gis_map": {"enabled": true}}
	r.allow
	r.reasons == ["F-FLAG-ON"]
}

test_result_shape_off if {
	r := features.result with input as {"feature": "gis_map"} with data.features as {}
	not r.allow
	r.reasons == []
}
