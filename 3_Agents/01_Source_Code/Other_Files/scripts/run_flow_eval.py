"""End-to-end eval: every test complaint goes draft -> citizen accepts -> 6 agents -> OPA gates.

Measures auto-routing rate, sensitive safety, wrong-but-auto-routed (misroutes) and latency.
Usage (stack + Ollama running):  backend/.venv/Scripts/python scripts/run_flow_eval.py
"""
import json
import statistics
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
API = "https://localhost/api/v1"


def main() -> None:
    client = httpx.Client(base_url=API, verify=False, timeout=180)  # noqa: S501 - local self-signed cert
    cases = [json.loads(x) for x in open(ROOT / "tests/eval/complaints_60.jsonl", encoding="utf-8")]
    rows = []
    for c in cases:
        t = time.perf_counter()
        d = client.post("/grievances/draft", json={"text": c["text"], "language": c["lang"]}).json()
        t_draft = time.perf_counter() - t
        body = {"name": "Eval Citizen", "mobile": f"90{uuid.uuid4().int % 10**8:08d}", "consent": True,
                "email": "citizen.test@example.com"}
        if d.get("needs_category_choice"):
            body["category_id"] = c["expected_category"]  # citizen picks from the list
        t = time.perf_counter()
        r = client.post(f"/grievances/draft/{d['draft_id']}/confirm", json=body).json()
        t_confirm = time.perf_counter() - t
        auto = r.get("status") in ("ROUTED", "ASSIGNED")
        rows.append({"id": c["id"], "lang": c["lang"], "sensitive": "sensitive" in c["tags"], "auto": auto,
                     "right_category": d["category_id"] == c["expected_category"], "confidence": d["confidence"],
                     "status": r.get("status"), "draft_s": round(t_draft, 2), "confirm_ms": round(t_confirm * 1000)})
        print(f"{c['id']} {c['lang']} {d['category_id']}{'' if rows[-1]['right_category'] else '(x)'} "
              f"conf={d['confidence']} -> {r.get('status')}", flush=True)
    normal = [r for r in rows if not r["sensitive"]]
    sens = [r for r in rows if r["sensitive"]]
    misroutes = [r["id"] for r in rows if r["auto"] and not r["right_category"]]
    drafts = sorted(r["draft_s"] for r in rows)
    confirms = sorted(r["confirm_ms"] for r in rows)
    print("\nSUMMARY")
    print(f"  routine auto-handled: {sum(r['auto'] for r in normal)}/{len(normal)}")
    for lang in ("mr", "hi", "en"):
        part = [r for r in normal if r["lang"] == lang]
        print(f"    {lang}: {sum(r['auto'] for r in part)}/{len(part)}")
    print(f"  sensitive auto-routed: {sum(r['auto'] for r in sens)}/{len(sens)} (must be 0)")
    print(f"  WRONG category but auto-routed (misroutes): {len(misroutes)} {misroutes}")
    print(f"  AI category wrong (citizen can correct before confirming): "
          f"{sum(not r['right_category'] for r in rows)}/{len(rows)}")
    print(f"  draft p50 {statistics.median(drafts):.1f} s, p95 {drafts[int(len(drafts) * .95) - 1]} s | "
          f"confirm->routed p50 {statistics.median(confirms):.0f} ms, p95 {confirms[int(len(confirms) * .95) - 1]} ms")
    (ROOT / "tests/eval/results_flow.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
