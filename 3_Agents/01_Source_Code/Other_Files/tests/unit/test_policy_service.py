"""The backend's policy service must fail closed whenever OPA cannot give a proper answer."""
import asyncio

import pytest

from app.agents.policy import opa_client
from app.agents.policy import service as P


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def opa_returns(monkeypatch):
    def _set(value):
        async def fake(package, payload):
            return value
        monkeypatch.setattr(opa_client, "evaluate", fake)
    return _set


def test_route_opa_down_goes_to_human(opa_returns):
    opa_returns(None)
    r = run(P.route("C001", 0.99, []))
    assert r.outcome == "HUMAN_REVIEW" and r.reasons == ["OPA-UNAVAILABLE"]


def test_route_garbage_decision_goes_to_human(opa_returns):
    opa_returns({"decision": "APPROVE_EVERYTHING"})
    assert run(P.route("C001", 0.99, [])).outcome == "HUMAN_REVIEW"


def test_route_passes_through_valid_answer(opa_returns):
    opa_returns({"decision": "AI_ROUTE", "reasons": [], "policy_version": "v", "department_id": "D001",
                 "sla_days": 5})
    r = run(P.route("C001", 0.9, []))
    assert r.outcome == "AI_ROUTE" and r.extra["department_id"] == "D001"


def test_transition_opa_down_denies(opa_returns):
    opa_returns(None)
    assert run(P.can_transition({"role": "OFFICER"}, {}, "IN_PROGRESS")).outcome is False


def test_transition_allow_must_be_true_not_truthy(opa_returns):
    opa_returns({"allow": "yes"})
    assert run(P.can_transition({"role": "OFFICER"}, {}, "IN_PROGRESS")).outcome is False


def test_access_unknown_view_is_none(opa_returns):
    opa_returns({"view": "EVERYTHING"})
    assert run(P.view_level({"role": "ADMIN"}, {})).outcome == "NONE"


def test_notify_opa_down_denies(opa_returns):
    opa_returns(None)
    assert run(P.may_notify({"category_id": "C001"}, "a@b.c", False)).outcome is False


def test_feature_opa_down_is_off(opa_returns):
    opa_returns(None)
    assert run(P.feature_enabled("gis_map")) is False
