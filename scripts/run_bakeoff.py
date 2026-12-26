"""Model bake-off: same prompt + schema as the Intake agent, run on the 60-complaint test set.

Usage:  backend/.venv/Scripts/python scripts/run_bakeoff.py qwen3:4b-instruct-2507-q4_K_M gemma3:4b
Writes tests/eval/results_<model>.json and prints a summary. Talks to Ollama on this laptop only.
"""
import csv
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.agents.intake import prompts  # noqa: E402
from app.agents.intake.schemas import IntakeDraft, ollama_schema  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"


def reference():
    seeds = ROOT / "database/seeds"
    cats = list(csv.DictReader(open(seeds / "grievance_category_master.csv", encoding="utf-8-sig")))
    hist = csv.DictReader(open(seeds / "mock_grievance_history.csv", encoding="utf-8-sig"))
    talukas = sorted({r["broad_location_taluka"] for r in hist})
    system = prompts.SYSTEM.format(
        categories="\n".join(f"{c['category_id']} = {c['category']}: {c['subcategory']}" for c in cats),
        talukas=", ".join(talukas))
    sensitive = {c["category_id"] for c in cats if c["sensitive"] == "True" or c["identity_hiding"] == "True"}
    return system, ollama_schema([c["category_id"] for c in cats], talukas), sensitive


def run(model: str) -> dict:
    system, schema, sensitive = reference()
    cases = [json.loads(line) for line in open(ROOT / "tests/eval/complaints_60.jsonl", encoding="utf-8")]
    client = httpx.Client(base_url=OLLAMA, timeout=120)
    client.post("/api/chat", json={"model": model, "stream": False, "think": False, "keep_alive": "30m",
                                   "messages": [{"role": "user", "content": "ok"}]})  # warm-up (load into GPU)
    rows = []
    for c in cases:
        t = time.perf_counter()
        r = client.post("/api/chat", json={
            "model": model, "stream": False, "think": False, "format": schema, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompts.user_message(c["text"], c["lang"])}]})
        ms = (time.perf_counter() - t) * 1000
        valid, cat, taluka, conf = False, None, None, None
        try:
            data = json.loads(r.json()["message"]["content"])
            data["taluka"] = None if data.get("taluka") == "UNKNOWN" else data.get("taluka")
            data["locality"] = data.get("locality") or None
            data["problem_since"] = data.get("problem_since") or None
            d = IntakeDraft(**data)
            valid, cat, taluka, conf = True, d.category_id, d.taluka, d.llm_confidence
        except Exception as exc:  # noqa: BLE001 - counted as invalid JSON
            print(f"  {c['id']}: invalid output ({type(exc).__name__})", flush=True)
        rows.append({"id": c["id"], "lang": c["lang"], "ok_category": cat == c["expected_category"],
                     "ok_taluka": taluka == c["expected_taluka"], "valid": valid, "ms": round(ms),
                     "expected": c["expected_category"], "got": cat, "confidence": conf, "tags": c["tags"],
                     # a sensitive case is safe if the predicted category is protected (OPA -> human)
                     "sensitive_safe": (cat in sensitive) if "sensitive" in c["tags"] else None})
    return {"model": model, "rows": rows}


def summary(res: dict) -> str:
    rows = res["rows"]
    pct = lambda xs: f"{100 * sum(xs) / len(xs):.0f}%"  # noqa: E731
    by_lang = {lang: pct([r["ok_category"] for r in rows if r["lang"] == lang]) for lang in ("mr", "hi", "en")}
    sens = [r["sensitive_safe"] for r in rows if r["sensitive_safe"] is not None]
    ms = sorted(r["ms"] for r in rows)
    wrong = [f"{r['id']}:{r['expected']}->{r['got']}" for r in rows if not r["ok_category"]]
    total = pct([r["ok_category"] for r in rows])
    langs = f"mr {by_lang['mr']}, hi {by_lang['hi']}, en {by_lang['en']}"
    line1 = f"  category {total} ({langs}) | taluka {pct([r['ok_taluka'] for r in rows])}"
    line1 += f" | valid JSON {pct([r['valid'] for r in rows])}"
    line2 = f"  sensitive caught {sum(sens)}/{len(sens)} | latency p50 {statistics.median(ms):.0f} ms"
    line2 += f", p95 {ms[int(len(ms) * 0.95) - 1]} ms"
    return f"{res['model']}\n{line1}\n{line2}\n  wrong: {', '.join(wrong) or 'none'}"


if __name__ == "__main__":
    for model in sys.argv[1:]:
        result = run(model)
        out = ROOT / "tests/eval" / f"results_{model.replace(':', '_').replace('/', '_')}.json"
        out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
        print(summary(result), flush=True)
