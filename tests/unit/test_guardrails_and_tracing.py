"""Liability output filter (G-NO-LIABILITY) and tracing helpers when Langfuse is off."""
from app.agents.intake import guardrails
from app.observability import tracing


def test_liability_language_is_caught():
    bad = [
        "The complaint is invalid and will be rejected.",
        "This is not the department's responsibility.",
        "It is the citizen's own fault for parking there.",
        "Road will definitely be fixed by tomorrow.",
        "The council is liable and must pay compensation.",
        "No action will be taken on this request.",
    ]
    for text in bad:
        assert guardrails.find_liability(text), text


def test_normal_summaries_pass():
    good = [
        "Large pothole on Station Road near the bus stand in Degloor; two bikes fell.",
        "No water supply for three days in Ward 5, Mukhed.",
        "Exposed live wire near the school gate in Naigaon.",
        "Streetlight not working; area is dark at night.",
    ]
    for text in good:
        assert guardrails.find_liability(text) == [], text


def test_neutral_summary_uses_only_structured_fields():
    s = guardrails.neutral_summary("Roads: Potholes", "C001", "Station Road", "Degloor")
    assert s == "Citizen reports a problem about Roads: Potholes at Station Road, Degloor."
    assert guardrails.find_liability(s) == []


def test_tracing_helpers_are_safe_when_langfuse_off():
    tracing.close_trace(None, session_id="GRV-00001", public=True)  # no error
    assert tracing.trace_url(None) is None


def test_self_hosted_trace_links_use_the_public_address(monkeypatch):
    """The API reaches Langfuse at a private Docker address; people must get https://langfuse.<site>."""
    from types import SimpleNamespace

    from app.observability import tracing

    fake = SimpleNamespace(get_trace_url=lambda trace_id: f"http://langfuse-web:3000/project/takrar-mitra/traces/{trace_id}")
    monkeypatch.setattr(tracing.lf, "client", lambda: fake)
    monkeypatch.setattr(tracing, "get_settings", lambda: SimpleNamespace(
        langfuse_base_url="http://langfuse-web:3000", langfuse_public_url="https://langfuse.example.org"))
    assert tracing.trace_url("abc") == "https://langfuse.example.org/project/takrar-mitra/traces/abc"
    # Langfuse Cloud (no public URL set): the link is passed through unchanged
    monkeypatch.setattr(tracing, "get_settings", lambda: SimpleNamespace(
        langfuse_base_url="http://langfuse-web:3000", langfuse_public_url=""))
    assert tracing.trace_url("abc").startswith("http://langfuse-web:3000/")
