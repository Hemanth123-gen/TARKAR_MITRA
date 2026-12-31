"""Extension 04 live test: field verification and anti-spoofing with our own sample photos.

- a plausible repair: before (pothole) and after (patched) of the same spot, time after the complaint, GPS in taluka
- a reused photo: another case's after photo sent again -> suspicious -> human review; resolving waits for a person
- bad uploads are refused; stored / shown photos carry no EXIF or GPS

Run:  LIVE=1 backend/.venv/Scripts/python -m pytest tests/scenarios/test_live_evidence.py -q
"""
import base64
import io
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from tests.scenarios.test_live_core import client, h, login, new_complaint, psql
from tests.support.sample_photos import DEGLOOR, jpeg, road

pytestmark = pytest.mark.skipif(__import__("os").environ.get("LIVE") != "1", reason="live: set LIVE=1")
IST = timezone(timedelta(hours=5, minutes=30))


def camera_time(minutes_from_now: float = 0) -> str:
    return (datetime.now(IST) + timedelta(minutes=minutes_from_now)).strftime("%Y:%m:%d %H:%M:%S")


def case() -> str:
    c = new_complaint(category_id="C004", taluka="Degloor",
                      complaint_text=f"Water supply has been irregular for two weeks near {uuid.uuid4().hex[:6]} lane.")
    gid = c["grievance_id"]
    end = time.time() + 20
    while psql(f"SELECT status FROM grievances WHERE grievance_id='{gid}'") != "ASSIGNED" and time.time() < end:
        time.sleep(0.5)
    assert client.patch(f"/grievances/{gid}/status", json={"to_status": "IN_PROGRESS", "reason": "Work started"},
                        headers=h(login("officer.water"))).status_code == 200
    return gid


def send(gid: str, kind: str, data: bytes, user: str = "officer.water"):
    return client.post(f"/evidence/cases/{gid}", json={"kind": kind, "image_base64": base64.b64encode(data).decode()},
                       headers=h(login(user)), timeout=150)


def test_plausible_repair_then_a_reused_photo_goes_to_a_person():
    seed = uuid.uuid4().int % 10**6
    gid = case()
    r = send(gid, "BEFORE", jpeg(road(seed), camera_time(-30), DEGLOOR))
    assert r.status_code == 201, r.text
    after_bytes = jpeg(road(seed, repaired=True), camera_time(), (DEGLOOR[0] + 0.0004, DEGLOOR[1]))
    r = send(gid, "AFTER", after_bytes)
    assert r.status_code == 201, r.text
    check = r.json()["check"]
    assert check["suspicious"] == [], check
    assert any("after the complaint" in m for m in check["matched"])
    assert any("Same place as the before photo" in m for m in check["matched"])
    # with the vision model running it may be PLAUSIBLE; without it the AI part is "uncertain" -> a person looks
    assert check["verdict"] == "PLAUSIBLE" or all("AI" in u for u in check["uncertain"])
    # the stored / shown copy has no EXIF or GPS
    photo_id = r.json()["photo"]["id"]
    img = client.get(f"/evidence/photos/{photo_id}/image", headers=h(login("officer.water")))
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert not Image.open(io.BytesIO(img.content)).getexif()
    assert client.get(f"/evidence/photos/{photo_id}/image", headers=h(login("officer.pwd"))).status_code == 404

    # a second case: the officer sends the FIRST case's after photo again (re-saved smaller)
    gid2 = case()
    send(gid2, "BEFORE", jpeg(road(seed + 1), camera_time(-20), DEGLOOR))
    resaved = io.BytesIO()
    Image.open(io.BytesIO(after_bytes)).resize((800, 600)).save(resaved, "JPEG", quality=80)
    r = send(gid2, "AFTER", resaved.getvalue())
    assert r.status_code == 201, r.text
    doubt = r.json()["check"]
    assert doubt["verdict"] == "NEEDS_REVIEW" and doubt["review_status"] == "PENDING"
    assert any("already used" in s and gid in s for s in doubt["suspicious"]), doubt
    assert any("no time stamp" in u for u in doubt["uncertain"])  # the copy has no EXIF: uncertain, not cheating
    # the case cannot be marked resolved until a person decides
    water = h(login("officer.water"))
    r = client.patch(f"/grievances/{gid2}/status", json={"to_status": "RESOLVED", "reason": "Fixed"}, headers=water)
    assert r.status_code == 409 and "E-EVIDENCE" in r.json()["detail"]["rules"]
    queue = client.get("/evidence/review", headers=h(login("supervisor"))).json()
    assert any(c["id"] == doubt["id"] for c in queue)
    assert client.post(f"/evidence/checks/{doubt['id']}/review", json={"decision": "REJECTED"},
                       headers=water).status_code == 403  # officers cannot review
    r = client.post(f"/evidence/checks/{doubt['id']}/review",
                    json={"decision": "REJECTED", "note": "Photo belongs to another complaint"},
                    headers=h(login("supervisor")))
    assert r.status_code == 200 and r.json()["review_status"] == "REJECTED"
    r = client.patch(f"/grievances/{gid2}/status", json={"to_status": "RESOLVED", "reason": "Fixed"}, headers=water)
    assert r.status_code == 409  # still blocked: a new after photo is needed
    assert psql(f"SELECT count(*) FROM audit_log WHERE record_id='{gid2}' AND action='EVIDENCE_REJECTED'") == "1"


def test_bad_uploads_are_refused():
    gid = case()
    assert send(gid, "AFTER", b"%PDF-1.4 " + b"x" * 500).status_code == 422
    tiny = io.BytesIO()
    Image.new("RGB", (20, 20)).save(tiny, "PNG")
    assert send(gid, "AFTER", tiny.getvalue()).status_code == 422
    r = client.post(f"/evidence/cases/{gid}", json={"kind": "AFTER", "image_base64": "A" * (9 * 1024 * 1024)},
                    headers=h(login("officer.water")))
    assert r.status_code == 422
    assert client.post(f"/evidence/cases/{gid}", json={"kind": "DURING", "image_base64": "A" * 200},
                       headers=h(login("officer.water"))).status_code == 422
