"""Production smoke test: 3-problem complaints (one per language) -> main ticket + linked tickets per department.

Citizen-side only (no staff login), clearly marked test data. Measures draft / confirm / tracking latency.
    backend/.venv/Scripts/python tests/prod/smoke_linked_complaints.py https://takrarmitra.duckdns.org [rounds]
"""
import json
import secrets
import sys
import time

import httpx

BASE = sys.argv[1].rstrip("/") + "/api/v1"
ROUNDS = int(sys.argv[2]) if len(sys.argv) > 2 else 1
COMPLAINTS = {
    "en": "In Loha town near the bus stand there is a big pothole on the main road for two weeks, the street light on "
          "the same road has not worked for ten days, and garbage has not been collected there for one week.",
    "hi": "हदगाव में बस स्टैंड के पास मुख्य सड़क पर दो हफ्ते से बड़ा गड्ढा है, उसी सड़क की स्ट्रीट लाइट दस दिन से बंद है, "
          "और वहाँ एक हफ्ते से कचरा नहीं उठाया गया है।",
    "mr": "किनवट शहरात बस स्थानकाजवळ मुख्य रस्त्यावर दोन आठवड्यांपासून मोठा खड्डा आहे, त्याच रस्त्यावरील पथदिवा दहा "
          "दिवसांपासून बंद आहे, आणि तिथे एका आठवड्यापासून कचरा उचलला गेलेला नाही.",
}
c = httpx.Client(timeout=180, verify="localhost" not in BASE)  # the local copy uses Caddy's internal CA
results = []
for rnd in range(ROUNDS):
    for lang, text in COMPLAINTS.items():
        row = {"round": rnd + 1, "lang": lang}
        t = time.perf_counter()
        r = c.post(f"{BASE}/grievances/draft", json={"text": text, "language": lang})
        row["draft_ms"] = round((time.perf_counter() - t) * 1000)
        if r.status_code != 200:
            row["error"] = f"draft {r.status_code} {r.text[:120]}"
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            continue
        d = r.json()
        row.update(ai=d.get("ai_available"), category=d.get("category_id"),
                   others=[o["category_id"] for o in d.get("other_issues", [])])
        body = {"name": "Smoke Test (not a real citizen)", "mobile": f"9{secrets.randbelow(10**9):09d}",
                "consent": True, "email": "citizen.test@example.com"}
        if d.get("needs_category_choice"):
            body["category_id"] = d["category_id"]
        t = time.perf_counter()
        r = c.post(f"{BASE}/grievances/draft/{d['draft_id']}/confirm", json=body)
        row["confirm_ms"] = round((time.perf_counter() - t) * 1000)
        if r.status_code != 201:
            row["error"] = f"confirm {r.status_code} {r.text[:120]}"
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            continue
        out = r.json()
        row.update(ticket=out["grievance_id"], parts=[p["grievance_id"] for p in out["linked_parts"]],
                   part_depts=[p["department"] for p in out["linked_parts"]])
        token = out["tracking_link"].rsplit("/", 1)[1]
        t = time.perf_counter()
        v = c.get(f"{BASE}/status/track/{token}").json()
        row["track_ms"] = round((time.perf_counter() - t) * 1000)
        row["progress"] = v.get("overall_progress")
        row["linked_ok"] = {x["grievance_id"] for x in v.get("linked_tickets", [])} == set(row["parts"])
        results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
ok = [r for r in results if "error" not in r and r["parts"] and r["linked_ok"]]
print(f"SUMMARY: {len(ok)}/{len(results)} complaints split into linked tickets with a correct tracking page")
