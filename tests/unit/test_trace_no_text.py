"""Change 1: the citizen's complaint words never reach Langfuse (names and addresses are not caught by masking)."""
import inspect

from app.graph import nodes
from app.observability.pii_masking import mask


def test_intake_span_sends_only_the_length():
    src = inspect.getsource(nodes.intake)
    assert '"text_length": len(text)' in src
    assert '"text": text})' not in src


def test_mask_drops_text_fields_even_if_sent_by_mistake():
    out = mask({"draft_id": "D1", "text": "Sunita Pawar, house 12 Shivaji Nagar", "complaint_text": "Ravi, lane 4",
                "nested": {"text": "secret"}, "text_length": 36})
    assert out["text"] == out["complaint_text"] == out["nested"]["text"] == "[REMOVED]"
    assert out["text_length"] == 36 and out["draft_id"] == "D1"
