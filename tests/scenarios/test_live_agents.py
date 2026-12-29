"""Live tests of the 6-agent workflow (needs the stack + Ollama with the models).

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios -q
"""
import uuid

import httpx
import pytest

from tests.scenarios.test_live_core import client, h, login, psql, wait_processed

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")


def models_ready() -> bool:
    try:
        tags = httpx.get("http://127.0.0.1:11434/api/tags", timeout=3).json()["models"]
    except httpx.HTTPError:
        return False
    names = {m["name"] for m in tags}
    return any(n.startswith("bge-m3") for n in names)


def mobile() -> str:
    return f"93{uuid.uuid4().int % 10**8:08d}"


def draft(text: str, lang: str = "en") -> dict:
    r = client.post("/grievances/draft", json={"text": text, "language": lang}, timeout=120)
    assert r.status_code == 200, r.text
    return r.json()


def confirm(d: dict, **over) -> httpx.Response:
    body = {"name": "Agent Test", "mobile": mobile(), "consent": True, "email": "citizen.test@example.com", **over}
    if d["needs_category_choice"] and "category_id" not in body:
        body["category_id"] = d["category_id"]
    return client.post(f"/grievances/draft/{d['draft_id']}/confirm", json=body, timeout=120)


def agents_in_audit(gid: str) -> set[str]:
    rows = client.get("/audit", params={"record_id": gid, "limit": 100}, headers=h(login("supervisor"))).json()
    return {r["agent"] for r in rows if r["actor_type"] == "AI_SYSTEM"}


def test_draft_is_labelled_and_nothing_saved_yet():
    before = psql("SELECT count(*) FROM grievances")
    d = draft("Garbage has not been collected near the bus stand in Loha town for one week.")
    assert d["label"] == "AI-generated, please check" and len(d["draft_id"]) == 32
    assert psql("SELECT count(*) FROM grievances") == before  # a draft is not a ticket


def test_confirm_runs_all_agents_and_routes():
    d = draft("Garbage has not been collected near the bus stand in Loha town for one week, it smells bad.")
    r = confirm(d, category_id="C006")
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["status"] in ("ASSIGNED", "ROUTED", "HUMAN_REVIEW")
    agents = agents_in_audit(out["grievance_id"])
    assert {"policy", "memory", "duplicate", "prediction", "action"} <= agents


def test_sensitive_locked_at_gate_1():
    d = draft("स्कूल के पास बिजली का नंगा तार लटक रहा है, बच्चों को करंट लग सकता है, अर्धापुर।", "hi")
    assert "electric_shock" in d["danger_words"]
    r = confirm(d, category_id="C010")
    assert r.json()["status"] == "HUMAN_REVIEW"
    rows = client.get("/audit", params={"record_id": r.json()["grievance_id"]},
                      headers=h(login("supervisor"))).json()
    assert any(x["action"] == "POLICY_GATE_1_HUMAN_REVIEW" for x in rows)


def test_double_confirm_refused():
    d = draft("Streetlight not working for ten days near the temple in Umri.")
    assert confirm(d, category_id="C009").status_code == 201
    assert confirm(d, category_id="C009").status_code in (404, 409)


def test_officer_view_shows_agent_evidence():
    d = draft("Pipeline leakage on the main road in Mudkhed, water is being wasted daily.")
    gid = confirm(d, category_id="C003").json()["grievance_id"]
    v = client.get(f"/grievances/{gid}", headers=h(login("officer.water"))).json()
    for key in ("similar_cases", "duplicate_candidates", "delay_risk", "delay_risk_basis", "route_reasons",
                "confidence"):
        assert key in v
    assert "n=" in (v["delay_risk_basis"] or "")  # sample size always shown


@pytest.mark.skipif(not models_ready(), reason="bge-m3 not downloaded yet")
def test_duplicates_grouped_for_officer_confirmation():
    # unique landmark per run, so earlier test runs' identical complaints do not crowd the top-5 matches
    landmark = f"{uuid.uuid4().hex[:6]} Medical Store"
    text = f"Huge pothole on Station Road near {landmark} in Degloor, two bikes fell today."
    first = client.post("/grievances", json={"name": "Dup One", "mobile": mobile(), "complaint_text": text,
                                             "category_id": "C001", "taluka": "Degloor", "confidence": 0.9,
                                             "consent": True, "email": "citizen.test@example.com"}).json()
    second = client.post("/grievances", json={"name": "Dup Two", "mobile": mobile(),
                                              "complaint_text": text.replace("two bikes fell today",
                                                                             "a bike fell today"),
                                              "category_id": "C001", "taluka": "Degloor", "confidence": 0.9,
                                              "consent": True, "email": "citizen.test@example.com"}).json()
    wait_processed(first["grievance_id"])
    wait_processed(second["grievance_id"])
    pwd = login("officer.pwd")
    dup = client.get(f"/duplicates/{second['grievance_id']}", headers=h(pwd)).json()
    assert dup["candidates"] and dup["candidates"][0]["similarity"] >= 0.82
    group_id = dup["groups"][0]["group_id"]
    group = client.get(f"/incidents/{group_id}", headers=h(pwd)).json()
    member_ids = {m["grievance_id"] for m in group["members"]}
    assert {first["grievance_id"], second["grievance_id"]} <= member_ids  # same incident, one group
    assert group["pending_suggestions"] >= 1  # AI only suggests
    r = client.post(f"/incidents/{group_id}/decision", json={"confirm": True, "note": "same pothole"},
                    headers=h(pwd))
    assert r.status_code == 200 and r.json()["status"] == "CONFIRMED"
    after = client.get(f"/incidents/{group_id}", headers=h(pwd)).json()
    assert after["pending_suggestions"] == 0 and after["status"] == "CONFIRMED"
    # tickets are NOT merged: both still exist with their own IDs
    for gid in (first["grievance_id"], second["grievance_id"]):
        assert client.get(f"/grievances/{gid}", headers=h(pwd)).status_code == 200


@pytest.mark.skipif(not models_ready(), reason="bge-m3 not downloaded yet")
def test_confirmed_group_counts_different_citizens_once():
    """Plan: people affected counts DIFFERENT reporters; the same phone counts once; priority only goes up."""
    landmark = f"{uuid.uuid4().hex[:6]} Bus Stand"
    text = f"Big pothole on the main road near {landmark} in Mukhed, vehicles are getting damaged."
    same_phone, other_phone = mobile(), mobile()
    base = {"category_id": "C001", "taluka": "Mukhed", "confidence": 0.9, "consent": True,
            "email": "citizen.test@example.com",
            "severity": 3, "urgency": 3, "people_affected": 1}
    ids = []
    for name, phone, extra in (("Rep One", same_phone, ""), ("Rep One", same_phone, " Still not fixed."),
                               ("Rep Two", other_phone, " Please repair soon.")):
        r = client.post("/grievances", json={**base, "name": name, "mobile": phone, "complaint_text": text + extra})
        assert r.status_code in (200, 201), r.text
        ids.append(r.json()["grievance_id"])
        wait_processed(ids[-1])
    pwd = login("officer.pwd")
    before = {i: client.get(f"/grievances/{i}", headers=h(pwd)).json()["priority_score"] for i in ids}
    group_id = client.get(f"/duplicates/{ids[-1]}", headers=h(pwd)).json()["groups"][0]["group_id"]
    r = client.post(f"/incidents/{group_id}/decision", json={"confirm": True}, headers=h(pwd))
    assert r.status_code == 200, r.text
    assert set(ids) <= set(r.json()["priority_raised"])
    for i in ids:
        g = client.get(f"/grievances/{i}", headers=h(pwd)).json()
        assert g["priority_score"] > before[i]  # raised, never lowered
    # people affected = DIFFERENT phones among the confirmed members (the group may also hold earlier runs' tickets)
    members = psql(f"SELECT count(*) || ':' || count(DISTINCT g.citizen_id) FROM incident_group_members m "
                   f"JOIN grievances g USING (grievance_id) WHERE m.group_id = {group_id} AND m.status = 'CONFIRMED'")
    tickets, phones = (int(x) for x in members.split(":"))
    assert phones < tickets  # our two same-phone tickets counted once
    rows = client.get("/audit", params={"record_id": ids[0], "limit": 50}, headers=h(login("supervisor"))).json()
    assert any(row["action"] == "PRIORITY_RAISED" and f"{phones} different citizens" in row["summary"] for row in rows)
