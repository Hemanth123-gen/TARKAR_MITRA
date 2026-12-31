"""Change 6: each trace step shows a structured result with IDs and numbers, never complaint text or places."""
from app.agents.base import safe_output


def test_memory_and_duplicate_show_ids_only():
    out = safe_output({"similar_cases": [{"case_id": "GRV-00646", "snippet": "Water near Biloli", "taluka": "Biloli"}],
                       "rag_agreement": 1.0, "keyword_fit": None, "rag_prior": "C004",
                       "candidates": [{"grievance_id": "GRV-02845", "similarity": 0.91, "complaint_text": "x"}],
                       "group_id": "INC-1"})
    assert out == {"rag_agreement": 1.0, "keyword_fit": None, "rag_prior": "C004", "group_id": "INC-1",
                   "similar_case_ids": ["GRV-00646"],
                   "duplicate_candidates": [{"id": "GRV-02845", "similarity": 0.91}]}


def test_draft_keeps_only_codes():
    out = safe_output({"draft": {"category_id": "C004", "severity": 3, "urgency": 2, "missing": ["place"],
                                 "summary_en": "Water cut at Ravi's house", "locality": "Lane 4"}, "fallback": False})
    assert out == {"draft": {"category_id": "C004", "severity": 3, "urgency": 2, "missing": ["place"]},
                   "fallback": False}
    assert "Ravi" not in str(out) and "Lane" not in str(out)


def test_policy_shows_decision_and_rules():
    assert safe_output({"outcome": "HUMAN_REVIEW", "reasons": ["R-SENSITIVE"], "department_id": None,
                        "policy_version": "V1"}) == {"outcome": "HUMAN_REVIEW", "reasons": ["R-SENSITIVE"],
                                                     "department_id": None, "policy_version": "V1"}
