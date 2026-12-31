"""Creates spans and trace metadata around workflow steps. A no-op when Langfuse is off.

Rule: traces show the decision trail (agent, inputs summary, rule IDs, confidence, case IDs),
never raw model reasoning and never personal data.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from app.config import get_settings
from app.observability import langfuse as lf


class _NoSpan:
    trace_id = None

    def update(self, **_: Any) -> None:
        pass


@contextmanager
def span(name: str, *, as_type: str = "span", input: Any = None, metadata: dict | None = None,
         session_id: str | None = None, trace_id: str | None = None):
    c = lf.client()
    if c is None:
        yield _NoSpan()
        return
    from langfuse import propagate_attributes

    ctx = {"trace_id": trace_id} if trace_id else None
    with c.start_as_current_observation(name=name, as_type=as_type, input=input, metadata=metadata,
                                        trace_context=ctx) as obs:
        if session_id:
            with propagate_attributes(session_id=session_id, trace_name="grievance"):
                yield obs
        else:
            yield obs


def close_trace(trace_id: str | None, *, session_id: str, public: bool) -> None:
    """Final span of a grievance trace. Joins the trace to the ticket's session (session = ticket ID) and,
    for DEMO tickets only, publishes it so judges can open the link without logging in.
    Real citizen tickets are never made public."""
    c = lf.client()
    if c is None or not trace_id:
        return
    from langfuse import propagate_attributes

    with c.start_as_current_observation(name="trace_complete", as_type="span", trace_context={"trace_id": trace_id},
                                        metadata={"public": public}), \
            propagate_attributes(session_id=session_id, trace_name="grievance"):
        if public:
            c.set_current_trace_as_public()


def trace_url(trace_id: str | None) -> str | None:
    """Link to the trace in Langfuse (None when tracing is off or Langfuse is unreachable)."""
    c = lf.client()
    if c is None or not trace_id:
        return None
    try:
        url = c.get_trace_url(trace_id=trace_id)
    except Exception:  # noqa: BLE001 - a missing link must never break the officer view
        return None
    s = get_settings()
    internal, public = s.langfuse_base_url.rstrip("/"), s.langfuse_public_url.rstrip("/")
    if url and public and url.startswith(internal):
        url = public + url[len(internal):]  # never hand out the private Docker address
    return url


def current_trace_id() -> str | None:
    c = lf.client()
    return c.get_current_trace_id() if c is not None else None


def new_trace_id() -> str | None:
    c = lf.client()
    return c.create_trace_id() if c is not None else None
