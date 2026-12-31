# takrar.route: AI_ROUTE or HUMAN_REVIEW for a citizen-confirmed complaint, with every reason.
# The AI only supplies inputs (category guess, confidence, danger words). This policy decides.
package takrar.route

import data.takrar.common

confidence_threshold := 0.80

# Empty object when the category is unknown, so the result is always defined (fail-closed).
cat := object.get(common.categories, input.category_id, {})

known_category if common.categories[input.category_id]

# Extension 01: a local rule for the exact (category, taluka) replaces department and deadline, and may add review.
# require_review=false never removes a master protection (those reasons above stay).
rule := object.get(common.local_rules, sprintf("%v|%v", [input.category_id, object.get(input, "taluka", "")]), {})

reasons contains "R-LOCAL-REVIEW" if rule.require_review == true

reasons contains "R-UNKNOWN-CATEGORY" if not known_category

reasons contains "R-SENSITIVE" if cat.sensitive == true

reasons contains "R-IDENTITY-HIDING" if cat.identity_hiding == true

reasons contains "R-AUTO-NOT-ALLOWED" if cat.auto_resolution_allowed != true

has_numeric_confidence if is_number(input.confidence)

# Missing or non-numeric confidence = low confidence (fail-closed).
reasons contains "R-LOW-CONFIDENCE" if not has_numeric_confidence

reasons contains "R-LOW-CONFIDENCE" if {
	is_number(input.confidence)
	input.confidence < confidence_threshold
}

reasons contains "R-DANGER-WORDS" if count(object.get(input, "danger_words", [])) > 0

default decision := "HUMAN_REVIEW"

# AI_ROUTE needs positive proof (known category + numeric confidence), not just "no reasons found".
decision := "AI_ROUTE" if {
	count(reasons) == 0
	known_category
	has_numeric_confidence
}

result := {
	"decision": decision,
	"reasons": sort([r | some r in reasons]),
	"department_id": object.get(rule, "department_id", object.get(cat, "responsible_department_id", null)),
	"sla_days": object.get(rule, "sla_days", object.get(cat, "sla_days", null)),
	"local_rule": rule != {},
	"policy_version": common.policy_version,
	"data_version": common.data_version,
}
